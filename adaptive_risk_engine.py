"""
GRINGGO ORDERFLOW — ENGINE 10: ADAPTIVE RISK MANAGEMENT (v146.0)

Institutional risk governance & dynamic position-sizing engine:
  - Default Risk per Trade: 0.5% of account equity
  - Maximum Daily Trades: 3
  - Maximum Daily Loss: 1.5% (automatic hard lockout until next UTC trading day)
  - Maximum Consecutive Losses: 2 (automatic cooldown lockout)
  - Minimum Risk-to-Reward: 1:2.0
  - Dynamic SL calculation strictly from ATR + Structural Invalidation (NEVER fixed SL across regimes!)
  - Live Auto-Execution strictly LOCKED (disabled) until Engine 11 validation & forward-test gate pass!
"""
import json
import os
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional


class AdaptiveRiskEngine:
    def __init__(self, state_file: Optional[str] = None):
        self._state_file = state_file or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "adaptive_risk_state.json"
        )
        self.rules: Dict[str, Any] = {
            "risk_per_trade_pct": 0.50,
            "max_daily_trades": 3,
            "max_daily_loss_pct": 1.50,
            "max_consecutive_losses": 2,
            "min_rr": 2.00,
            "default_equity_usd": 10000.0,
            "pip_value_per_lot_usd": 10.0,  # XAUUSD standard 1.00 lot = $10 per $0.10 (1 pip), $100 per $1.00
            "live_auto_execution_locked": True,  # Phase 9 / Engine 10 hard safety lock
        }
        self._daily_state: Dict[str, Any] = {
            "utc_day": self._today_utc(),
            "trades_today": 0,
            "daily_pnl_pct": 0.0,
            "consecutive_losses": 0,
            "wins_today": 0,
            "losses_today": 0,
        }
        self._load_state()

    @staticmethod
    def _today_utc(now_ts: Optional[float] = None) -> str:
        return datetime.fromtimestamp(float(now_ts or time.time()), tz=timezone.utc).strftime("%Y-%m-%d")

    def _load_state(self):
        try:
            if os.path.exists(self._state_file):
                with open(self._state_file, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict) and d.get("utc_day") == self._today_utc():
                        self._daily_state.update(d)
        except Exception:
            pass

    def _save_state(self):
        try:
            with open(self._state_file, "w", encoding="utf-8") as f:
                json.dump(self._daily_state, f, indent=2)
        except Exception:
            pass

    def _rollover_if_new_day(self, now_ts: Optional[float] = None):
        today = self._today_utc(now_ts)
        if self._daily_state.get("utc_day") != today:
            self._daily_state = {
                "utc_day": today,
                "trades_today": 0,
                "daily_pnl_pct": 0.0,
                "consecutive_losses": 0,
                "wins_today": 0,
                "losses_today": 0,
            }
            self._save_state()

    def record_trade_outcome(self, pnl_r: float, risk_pct_used: float = 0.50, now_ts: Optional[float] = None):
        """Records a closed trade's R-multiple outcome to update daily drawdown & streak limits."""
        self._rollover_if_new_day(now_ts)
        self._daily_state["trades_today"] = int(self._daily_state.get("trades_today", 0)) + 1
        pnl_pct = round(float(pnl_r) * float(risk_pct_used), 3)
        self._daily_state["daily_pnl_pct"] = round(float(self._daily_state.get("daily_pnl_pct", 0.0)) + pnl_pct, 3)
        if pnl_r >= 0:
            self._daily_state["wins_today"] = int(self._daily_state.get("wins_today", 0)) + 1
            self._daily_state["consecutive_losses"] = 0
        else:
            self._daily_state["losses_today"] = int(self._daily_state.get("losses_today", 0)) + 1
            self._daily_state["consecutive_losses"] = int(self._daily_state.get("consecutive_losses", 0)) + 1
        self._save_state()

    def calculate_adaptive_sl_and_lots(
        self,
        direction: str,
        entry: float,
        structural_invalidation: float,
        atr: float,
        regime_code: str = "TRENDING_BULLISH",
        equity_usd: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Calculates adaptive ATR + structural invalidation SL (NEVER fixed SL across all regimes!)
        and exact XAUUSD position size for 0.5% account risk.
        """
        eq = float(equity_usd or self.rules["default_equity_usd"])
        risk_pct = float(self.rules["risk_per_trade_pct"])
        # Reduce risk size in elevated volatility regimes automatically
        if regime_code == "HIGH_VOLATILITY":
            risk_pct = round(risk_pct * 0.65, 2)

        atr_eff = max(0.50, float(atr or 1.20))
        # Regime-adaptive ATR floor/ceiling (never fixed SL!)
        if regime_code == "HIGH_VOLATILITY":
            min_mult, max_mult = 1.40, 2.80
        elif regime_code == "SIDEWAYS":
            min_mult, max_mult = 1.10, 2.10
        else:
            min_mult, max_mult = 1.20, 2.40

        if direction == "BUY":
            sl_atr = entry - atr_eff * (min_mult + 0.25)
            sl_struct = (structural_invalidation - atr_eff * 0.30) if (structural_invalidation > 100.0 and structural_invalidation < entry) else sl_atr
            raw_dist = entry - min(sl_atr, sl_struct)
            sl_dist = max(atr_eff * min_mult, min(atr_eff * max_mult, raw_dist))
            sl_price = round(entry - sl_dist, 2)
        else:
            sl_atr = entry + atr_eff * (min_mult + 0.25)
            sl_struct = (structural_invalidation + atr_eff * 0.30) if (structural_invalidation > 100.0 and structural_invalidation > entry) else sl_atr
            raw_dist = max(sl_atr, sl_struct) - entry
            sl_dist = max(atr_eff * min_mult, min(atr_eff * max_mult, raw_dist))
            sl_price = round(entry + sl_dist, 2)

        sl_pips = round(sl_dist * 10.0, 1)
        risk_usd = round(eq * (risk_pct / 100.0), 2)
        # XAUUSD: 1.00 lot = 100 oz -> $100 per $1.00 move ($10 per pip)
        raw_lots = risk_usd / max(1.0, sl_dist * 100.0)
        lots = max(0.01, round(raw_lots, 2))
        return {
            "sl_price": sl_price,
            "sl_distance_usd": round(sl_dist, 2),
            "sl_pips": sl_pips,
            "risk_pct": risk_pct,
            "risk_usd": risk_usd,
            "recommended_lots": lots,
            "equity_usd": eq,
            "sl_mode": f"ADAPTIVE ATR({min_mult}x-{max_mult}x) + STRUCTURAL",
        }

    def evaluate_risk_gate(
        self,
        rr: float = 0.0,
        entry: float = 0.0,
        sl: float = 0.0,
        atr: float = 1.20,
        regime_code: str = "SIDEWAYS",
        equity_usd: Optional[float] = None,
        dev_autotrade_locked: bool = True,
        now_ts: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Evaluates all Engine 10 adaptive risk limits and returns permission + recommended sizing."""
        self._rollover_if_new_day(now_ts)
        st = self._daily_state
        r = self.rules
        blocks: List[str] = []

        if int(st["trades_today"]) >= int(r["max_daily_trades"]):
            blocks.append(f"HAD HARIAN DICAPAI: {st['trades_today']}/{r['max_daily_trades']} trade hari ini")
        if float(st["daily_pnl_pct"]) <= -float(r["max_daily_loss_pct"]):
            blocks.append(f"HAD KERUGIAN HARIAN DICAPAI: {st['daily_pnl_pct']:.2f}% (had -{r['max_daily_loss_pct']:.2f}%)")
        if int(st["consecutive_losses"]) >= int(r["max_consecutive_losses"]):
            blocks.append(f"HAD KERUGIAN BERTURUT-TURUT: {st['consecutive_losses']}/{r['max_consecutive_losses']} loss — cooldown aktif")
        if rr > 0 and rr < float(r["min_rr"]):
            blocks.append(f"R:R DI BAWAH MINIMUM: 1:{rr:.2f} < 1:{r['min_rr']:.1f}")

        sl_dist = abs(entry - sl) if (entry > 100.0 and sl > 100.0) else max(1.20, float(atr or 1.20) * 1.4)
        eq = float(equity_usd or r["default_equity_usd"])
        eff_risk_pct = round(float(r["risk_per_trade_pct"]) * (0.65 if regime_code == "HIGH_VOLATILITY" else 1.0), 2)
        risk_usd = round(eq * (eff_risk_pct / 100.0), 2)
        rec_lots = max(0.01, round(risk_usd / max(1.0, sl_dist * 100.0), 2))

        can_trade = len(blocks) == 0
        return {
            "engine": "ENGINE 10 — ADAPTIVE RISK MANAGEMENT",
            "status": "PERMITTED" if can_trade else "LOCKED",
            "can_trade": can_trade,
            "live_auto_execution_disabled": bool(dev_autotrade_locked or r["live_auto_execution_locked"]),
            "risk_per_trade_pct": eff_risk_pct,
            "recommended_lots": rec_lots,
            "risk_usd": risk_usd,
            "equity_usd": eq,
            "trades_today": int(st["trades_today"]),
            "max_daily_trades": int(r["max_daily_trades"]),
            "daily_pnl_pct": round(float(st["daily_pnl_pct"]), 2),
            "max_daily_loss_pct": float(r["max_daily_loss_pct"]),
            "consecutive_losses": int(st["consecutive_losses"]),
            "max_consecutive_losses": int(r["max_consecutive_losses"]),
            "min_rr": float(r["min_rr"]),
            "sl_method": "ATR + Structural Invalidation (Dynamic)",
            "blocks": blocks,
            "utc_day": st["utc_day"],
            "updated_utc_ms": int(float(now_ts or time.time()) * 1000),
        }
