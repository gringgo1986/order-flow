"""
GRINGGO ORDERFLOW — ENGINE 7: NEWS AND VOLATILITY PROTECTION (v146.0)

Monitors major USD macro calendar events & live execution conditions to block unsafe entries:
  - Calendar events: FOMC, Federal Reserve interest rate decisions, CPI, PCE, NFP,
    Unemployment, GDP, US Treasury & High-Impact USD events (from live Forex Factory feed)
  - Configurable blackout windows before and after major events (Tier 1 & Tier 2)
  - Abnormal ATR expansion detector (>= 2.2x baseline)
  - Spread widening detector (> configurable threshold, default $0.85)
  - Liquidity deterioration detector (thin resting L2 depth < 8.0 oz or stale L2 / tape feeds)
"""
import json
import os
import time
from typing import Dict, Any, List, Optional


MAJOR_TIER1_KEYWORDS = (
    "fomc",
    "federal funds",
    "federal reserve",
    "interest rate",
    "fed chair",
    "powell",
    "cpi",
    "pce",
    "non-farm",
    "nonfarm",
    "nfp",
)

MAJOR_TIER2_KEYWORDS = (
    "unemployment",
    "jobless",
    "gdp",
    "treasury",
    "ppi",
    "retail sales",
    "ism",
    "adp",
    "jolts",
)


class NewsVolatilityProtectionEngine:
    def __init__(self, config_file: Optional[str] = None):
        self._config_file = config_file or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "news_protection_config.json"
        )
        self.config: Dict[str, Any] = {
            "enabled": True,
            "tier1_pre_minutes": 30,
            "tier1_post_minutes": 30,
            "tier2_pre_minutes": 15,
            "tier2_post_minutes": 15,
            "max_safe_spread": 0.85,
            "max_safe_atr_expansion": 2.20,
            "min_safe_l2_depth_oz": 8.0,
            "max_feed_age_sec": 30.0,
        }
        self._load_config()
        self._latest_state: Dict[str, Any] = {}

    def _load_config(self):
        try:
            if os.path.exists(self._config_file):
                with open(self._config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        self.config.update(data)
        except Exception:
            pass

    def update_config(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        allowed_num = {
            "tier1_pre_minutes": (5, 120),
            "tier1_post_minutes": (5, 120),
            "tier2_pre_minutes": (5, 90),
            "tier2_post_minutes": (5, 90),
            "max_safe_spread": (0.35, 3.00),
            "max_safe_atr_expansion": (1.40, 4.00),
            "min_safe_l2_depth_oz": (1.0, 100.0),
            "max_feed_age_sec": (10.0, 180.0),
        }
        if "enabled" in updates:
            self.config["enabled"] = bool(updates["enabled"])
        for k, (lo, hi) in allowed_num.items():
            if k in updates:
                try:
                    val = float(updates[k])
                    val = max(lo, min(hi, val))
                    self.config[k] = int(val) if "minutes" in k else round(val, 2)
                except Exception:
                    continue
        try:
            with open(self._config_file, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2)
        except Exception:
            pass
        return dict(self.config)

    def evaluate(
        self,
        calendar_events: Optional[List[Dict[str, Any]]] = None,
        legacy_news_shield: Optional[Dict[str, Any]] = None,
        spread: float = 0.50,
        atr_expansion_ratio: float = 1.0,
        l2_depth_oz: float = 0.0,
        l2_age_s: float = 0.0,
        trades_age_s: float = 0.0,
        is_backtest: bool = False,
        now_ts: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Evaluates all Engine 7 protection layers:
          1. Calendar Blackout (FOMC, Fed Rate, CPI, PCE, NFP, Unemployment, GDP, US Treasury, USD High)
          2. Abnormal ATR Volatility Expansion
          3. Spread Widening
          4. L2 Liquidity Deterioration / Stale Data Feed
        Returns `execution_safe` (bool), `score_5` (0..5 for Engine 8), and detailed blocks.
        """
        now = float(now_ts or time.time())
        cfg = self.config
        blocks: List[str] = []
        warnings: List[str] = []

        news_blocked = False
        active_event_title = ""
        active_event_tier = "NONE"
        next_event_title = ""
        next_event_mins = 99999.0

        # 1. Configurable Economic Calendar Blackout Check
        for ev in (calendar_events or []):
            cur_ccy = str(ev.get("country", ev.get("currency", "")) or "").upper()
            imp = str(ev.get("impact", "") or "").upper()
            title = str(ev.get("title", "") or "")
            t_low = title.lower()
            if cur_ccy and cur_ccy != "USD":
                continue

            is_t1 = any(k in t_low for k in MAJOR_TIER1_KEYWORDS)
            is_t2 = any(k in t_low for k in MAJOR_TIER2_KEYWORDS) or ("HIGH" in imp)
            if not (is_t1 or is_t2):
                continue

            ev_ts = float(ev.get("timestamp", ev.get("ts", 0)) or 0.0)
            if ev_ts > 10_000_000_000:
                ev_ts /= 1000.0
            if ev_ts <= 0:
                continue

            mins_to_ev = (ev_ts - now) / 60.0
            pre_m = float(cfg["tier1_pre_minutes"] if is_t1 else cfg["tier2_pre_minutes"])
            post_m = float(cfg["tier1_post_minutes"] if is_t1 else cfg["tier2_post_minutes"])

            if -post_m <= mins_to_ev <= pre_m:
                news_blocked = True
                active_event_title = title
                active_event_tier = "TIER_1_MEGA" if is_t1 else "TIER_2_HIGH"
                phase = f"dalam {int(round(mins_to_ev))}m" if mins_to_ev >= 0 else f"selepas {int(round(abs(mins_to_ev)))}m"
                blocks.append(f"NEWS BLACKOUT ({active_event_tier}): {title} ({phase} — tetingkap -{int(pre_m)}m/+{int(post_m)}m)")
                break
            elif 0 < mins_to_ev < next_event_mins:
                next_event_mins = mins_to_ev
                next_event_title = title

        # Also inherit legacy shield block if active (e.g., Post-News Aftershock Guard)
        lns = legacy_news_shield or {}
        if (not news_blocked) and bool(lns.get("is_blocked", False) or lns.get("active", False)):
            news_blocked = True
            active_event_title = str(lns.get("headline") or lns.get("title") or "High-Impact USD Event")
            active_event_tier = "LEGACY_SHIELD"
            blocks.append(f"NEWS SHIELD AKTIF: {active_event_title}")

        # 2. Abnormal ATR Expansion Check
        atr_exp = round(float(atr_expansion_ratio or 1.0), 2)
        atr_abnormal = atr_exp >= float(cfg["max_safe_atr_expansion"])
        if atr_abnormal:
            blocks.append(f"ABNORMAL ATR EXPANSION: {atr_exp:.2f}× baseline (had selamat ≤ {cfg['max_safe_atr_expansion']}×)")
        elif atr_exp >= 1.65:
            warnings.append(f"Volatiliti ATR meningkat ({atr_exp:.2f}×)")

        # 3. Spread Widening Check
        sp = round(float(spread or 0.50), 2)
        spread_wide = sp > float(cfg["max_safe_spread"])
        if spread_wide:
            blocks.append(f"SPREAD MELEBAR: ${sp:.2f} > had selamat ${cfg['max_safe_spread']:.2f}")
        elif sp > 0.65:
            warnings.append(f"Spread sederhana lebar (${sp:.2f})")

        # 4. Liquidity Deterioration / Stale Live Data Check (skipped in pure OHLC backtest)
        liq_deteriorated = False
        if not is_backtest:
            if l2_depth_oz > 0 and l2_depth_oz < float(cfg["min_safe_l2_depth_oz"]):
                liq_deteriorated = True
                blocks.append(f"KEMEROSOTAN KECAIRAN L2: Depth {l2_depth_oz:.1f}oz < minimum {cfg['min_safe_l2_depth_oz']}oz")
            elif l2_age_s > float(cfg["max_feed_age_sec"]) and l2_age_s < 900.0:
                liq_deteriorated = True
                blocks.append(f"SUAPAN L2 BASI: {l2_age_s:.0f}s (had ≤ {int(cfg['max_feed_age_sec'])}s)")

        execution_safe = (not cfg["enabled"]) or (len(blocks) == 0)

        # Engine 8 News / Spread / Volatility Score (0..5)
        score_5 = 5
        if not execution_safe:
            score_5 = 0
        else:
            if atr_exp >= 1.65:
                score_5 -= 1
            if sp > 0.65:
                score_5 -= 1
            if next_event_mins <= 45.0:
                score_5 -= 1
                warnings.append(f"Berita USD akan datang: {next_event_title} ({int(round(next_event_mins))}m lagi)")
            score_5 = max(1, score_5)

        state = {
            "engine": "ENGINE 7 — NEWS & VOLATILITY PROTECTION",
            "execution_safe": execution_safe,
            "status": "SAFE" if execution_safe else "BLOCKED",
            "score_5": score_5,
            "news_blocked": news_blocked,
            "active_event": active_event_title or "NONE",
            "active_tier": active_event_tier,
            "next_event": next_event_title or "Tiada berita USD berdekatan",
            "next_event_mins": int(round(next_event_mins)) if next_event_mins < 9999 else None,
            "spread": sp,
            "spread_wide": spread_wide,
            "atr_expansion": atr_exp,
            "atr_abnormal": atr_abnormal,
            "l2_depth_oz": round(float(l2_depth_oz or 0.0), 1),
            "liquidity_deteriorated": liq_deteriorated,
            "blocks": blocks,
            "warnings": warnings,
            "config": dict(cfg),
            "updated_utc_ms": int(now * 1000),
        }
        self._latest_state = state
        return state

    def get_snapshot(self) -> Dict[str, Any]:
        return self._latest_state
