"""
GRINGGO ORDERFLOW — ENGINE 1: MARKET REGIME DETECTION & STRATEGY ROUTER (v141.0)

Classifies the current XAUUSD market strictly on closed higher-timeframe bars + live orderflow
(ZERO repainting, ZERO look-ahead bias) into 7 priority-ordered institutional regimes:
  1. NEWS EVENT
  2. LOW LIQUIDITY
  3. HIGH VOLATILITY
  4. BREAKOUT
  5. TRENDING BULLISH
  6. TRENDING BEARISH
  7. SIDEWAYS / RANGING

Inputs used:
  - EMA 50 & EMA 200 (H1)
  - ADX(14) +DI / -DI & ADX slope (H1 & M15)
  - ATR(14) & Volatility Expansion Ratio (ATR14 / SMA50 ATR)
  - VWAP relation
  - Market structure (confirmed fractal BOS / CHOCH)
  - Price displacement & range breakout
  - Volume conditions (relative bar volume + live real aggTrades & L2 depth)

Each trading strategy activates ONLY in suitable market regimes via `is_strategy_allowed_for_regime()`.
"""
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple


# ─── Non-Repainting Technical Indicators ────────────────────────────────────

def _ema_series(vals: List[float], period: int) -> List[float]:
    if not vals:
        return []
    k = 2.0 / (period + 1.0)
    out = [float(vals[0])]
    for v in vals[1:]:
        out.append(float(v) * k + out[-1] * (1.0 - k))
    return out


def _tr_series(bars: List[Dict[str, Any]]) -> List[float]:
    if len(bars) < 2:
        return []
    out: List[float] = []
    for i in range(1, len(bars)):
        h = float(bars[i].get("high", 0.0) or 0.0)
        l = float(bars[i].get("low", 0.0) or 0.0)
        pc = float(bars[i - 1].get("close", 0.0) or 0.0)
        if h > 0 and l > 0 and pc > 0:
            out.append(max(h - l, abs(h - pc), abs(l - pc)))
    return out


def calc_adx(bars: List[Dict[str, Any]], period: int = 14) -> Dict[str, float]:
    """Wilder's ADX(14), +DI, -DI, and ADX slope strictly on closed bars."""
    n = len(bars)
    if n < period * 2 + 2:
        return {"adx": 0.0, "plus_di": 0.0, "minus_di": 0.0, "adx_prev": 0.0, "adx_rising": False}

    trs: List[float] = []
    plus_dm: List[float] = []
    minus_dm: List[float] = []
    for i in range(1, n):
        h = float(bars[i]["high"])
        l = float(bars[i]["low"])
        ph = float(bars[i - 1]["high"])
        pl = float(bars[i - 1]["low"])
        pc = float(bars[i - 1]["close"])
        tr = max(h - l, abs(h - pc), abs(l - pc))
        up = h - ph
        dn = pl - l
        pdm = up if (up > dn and up > 0) else 0.0
        mdm = dn if (dn > up and dn > 0) else 0.0
        trs.append(tr)
        plus_dm.append(pdm)
        minus_dm.append(mdm)

    # Wilder smoothing
    atr_s = sum(trs[:period])
    pdm_s = sum(plus_dm[:period])
    mdm_s = sum(minus_dm[:period])
    dx_list: List[float] = []
    last_pdi = 0.0
    last_mdi = 0.0

    for i in range(period, len(trs)):
        atr_s = atr_s - (atr_s / period) + trs[i]
        pdm_s = pdm_s - (pdm_s / period) + plus_dm[i]
        mdm_s = mdm_s - (mdm_s / period) + minus_dm[i]
        if atr_s > 1e-9:
            pdi = 100.0 * (pdm_s / atr_s)
            mdi = 100.0 * (mdm_s / atr_s)
        else:
            pdi, mdi = 0.0, 0.0
        denom = pdi + mdi
        dx = 100.0 * abs(pdi - mdi) / denom if denom > 1e-9 else 0.0
        dx_list.append(dx)
        last_pdi, last_mdi = pdi, mdi

    if len(dx_list) < period + 1:
        val = round(sum(dx_list) / max(1, len(dx_list)), 1)
        return {"adx": val, "plus_di": round(last_pdi, 1), "minus_di": round(last_mdi, 1), "adx_prev": val, "adx_rising": False}

    adx = sum(dx_list[:period]) / period
    adx_prev = adx
    for dx in dx_list[period:]:
        adx_prev = adx
        adx = ((adx * (period - 1)) + dx) / period

    return {
        "adx": round(adx, 1),
        "plus_di": round(last_pdi, 1),
        "minus_di": round(last_mdi, 1),
        "adx_prev": round(adx_prev, 1),
        "adx_rising": bool(adx > adx_prev + 0.35),
    }


def calc_volatility_expansion(bars: List[Dict[str, Any]], fast_p: int = 14, slow_p: int = 50) -> Dict[str, float]:
    """Computes ATR(14) and Volatility Expansion Ratio = ATR(14) / SMA(TR, 50)."""
    trs = _tr_series(bars)
    if len(trs) < 10:
        return {"atr14": 0.0, "atr_baseline": 0.0, "expansion_ratio": 1.0}
    fast_w = trs[-fast_p:]
    slow_w = trs[-min(len(trs), slow_p):]
    atr14 = sum(fast_w) / len(fast_w)
    base = sum(slow_w) / len(slow_w)
    ratio = (atr14 / base) if base > 1e-6 else 1.0
    return {
        "atr14": round(atr14, 2),
        "atr_baseline": round(base, 2),
        "expansion_ratio": round(ratio, 2),
    }


def _calc_vwap(bars: List[Dict[str, Any]], lookback: int = 24) -> float:
    if not bars:
        return 0.0
    sub = bars[-lookback:]
    pv = 0.0
    vv = 0.0
    for b in sub:
        tp = (float(b["high"]) + float(b["low"]) + float(b["close"])) / 3.0
        v = max(1.0, float(b.get("volume", 1.0) or 1.0))
        pv += tp * v
        vv += v
    return round(pv / vv, 2) if vv > 0 else 0.0


def _detect_h1_structure(h1_bars: List[Dict[str, Any]]) -> str:
    """Confirmed non-repainting 2-bar fractal BOS/CHOCH on closed H1 candles."""
    sub = h1_bars[-60:]
    n = len(sub)
    if n < 10:
        return "NEUTRAL"
    sh: List[float] = []
    sl: List[float] = []
    for i in range(2, n - 2):
        hi = float(sub[i]["high"])
        lo = float(sub[i]["low"])
        if hi > float(sub[i - 1]["high"]) and hi > float(sub[i - 2]["high"]) and hi >= float(sub[i + 1]["high"]) and hi >= float(sub[i + 2]["high"]):
            sh.append(hi)
        if lo < float(sub[i - 1]["low"]) and lo < float(sub[i - 2]["low"]) and lo <= float(sub[i + 1]["low"]) and lo <= float(sub[i + 2]["low"]):
            sl.append(lo)
    if len(sh) < 2 or len(sl) < 2:
        return "NEUTRAL"
    ref_c = float(sub[-1]["close"])
    if ref_c > sh[-1] or (sh[-1] > sh[-2] and sl[-1] > sl[-2]):
        return "BULLISH_BOS"
    if ref_c < sl[-1] or (sh[-1] < sh[-2] and sl[-1] < sl[-2]):
        return "BEARISH_BOS"
    return "RANGING_STRUCT"


# ─── MASTER ENGINE 1: 7-REGIME CLASSIFIER & STRATEGY ROUTER ─────────────────

def classify_market_regime(
    h1_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    m5_closed: List[Dict[str, Any]],
    live_price: float,
    spread: float = 0.50,
    live_vwap: float = 0.0,
    news_shield: Optional[Dict[str, Any]] = None,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    utc_ts: Optional[float] = None,
    is_backtest: bool = False,
) -> Dict[str, Any]:
    """
    Classifies current market into exactly ONE authoritative regime (Priority 1 -> 7):
      1. NEWS EVENT
      2. LOW LIQUIDITY
      3. HIGH VOLATILITY
      4. BREAKOUT
      5. TRENDING BULLISH
      6. TRENDING BEARISH
      7. SIDEWAYS / RANGING
    Also outputs `allowed_directions`, `allowed_strategies`, `blocked_strategies`, and full telemetry.
    """
    now_ts = float(utc_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    ns = news_shield or {}
    bm = bookmap_intel or {}

    # 1. H1 EMA 50 & EMA 200, ADX(14), ATR(14) Expansion, VWAP, Structure
    h1_closes = [float(b["close"]) for b in h1_closed] if h1_closed else []
    ema50 = round(_ema_series(h1_closes, 50)[-1], 2) if len(h1_closes) >= 20 else p
    ema200 = round(_ema_series(h1_closes, min(200, len(h1_closes)))[-1], 2) if len(h1_closes) >= 20 else p
    adx_h1 = calc_adx(h1_closed[-90:], 14) if len(h1_closed) >= 30 else {"adx": 0.0, "plus_di": 0.0, "minus_di": 0.0, "adx_prev": 0.0, "adx_rising": False}
    adx_m15 = calc_adx(m15_closed[-90:], 14) if len(m15_closed) >= 30 else {"adx": 0.0, "plus_di": 0.0, "minus_di": 0.0, "adx_prev": 0.0, "adx_rising": False}
    vol_h1 = calc_volatility_expansion(h1_closed[-80:], 14, 50)
    vol_m15 = calc_volatility_expansion(m15_closed[-80:], 14, 50)
    vwap = round(live_vwap, 2) if live_vwap > 100.0 else _calc_vwap(h1_closed, 24)
    h1_struct = _detect_h1_structure(h1_closed)

    # 2. Volume Conditions (M15 relative volume + live L2/Tape health)
    vol_ratio_m15 = 1.0
    if len(m15_closed) >= 22:
        vols_20 = [max(0.01, float(b.get("volume", 0.0) or 0.0)) for b in m15_closed[-21:-1]]
        avg_v20 = sum(vols_20) / len(vols_20)
        cur_v15 = max(0.01, float(m15_closed[-1].get("volume", 0.0) or 0.0))
        vol_ratio_m15 = round(cur_v15 / max(0.01, avg_v20), 2)

    # 3. M15 Range, Price Displacement & Breakout Check
    m5_range_last = 0.0
    if m5_closed:
        lb5 = m5_closed[-1]
        m5_range_last = round(float(lb5["high"]) - float(lb5["low"]), 2)

    breakout_dir = "NONE"
    displacement_detected = False
    range_pos = 0.5
    if len(m15_closed) >= 16:
        prev12 = m15_closed[-13:-1]
        r_hi = max(float(b["high"]) for b in prev12)
        r_lo = min(float(b["low"]) for b in prev12)
        r_span = max(0.50, r_hi - r_lo)
        range_pos = round(max(0.0, min(1.0, (p - r_lo) / r_span)), 2)

        lb15 = m15_closed[-1]
        b_o, b_h, b_l, b_c = float(lb15["open"]), float(lb15["high"]), float(lb15["low"]), float(lb15["close"])
        b_body = b_c - b_o
        b_rng = max(0.05, b_h - b_l)
        atr15 = max(0.60, vol_m15["atr14"])
        if abs(b_body) >= atr15 * 1.25 and (abs(b_body) / b_rng) >= 0.55:
            displacement_detected = True
            if b_c > r_hi + 0.15 and b_body > 0:
                breakout_dir = "BUY"
            elif b_c < r_lo - 0.15 and b_body < 0:
                breakout_dir = "SELL"

    # 4. Rollover / Low Liquidity Window (21:00 - 22:15 UTC = 5:00 AM - 6:15 AM MYT)
    dt_utc = datetime.fromtimestamp(now_ts, tz=timezone.utc)
    utc_mins = dt_utc.hour * 60 + dt_utc.minute
    is_rollover_window = (21 * 60 <= utc_mins <= 22 * 60 + 15)
    l2_total_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0) + float(bm.get("dom_ask_oz", 0.0) or 0.0)
    real_trades_5m = int(bm.get("real_trades_5m_count", 0) or 0)
    wide_spread = (float(spread or 0.50) > 0.85)

    eff_exp = max(vol_h1["expansion_ratio"], vol_m15["expansion_ratio"])
    eff_adx = round(max(adx_h1["adx"], adx_m15["adx"] * 0.85), 1)
    ema_gap_atr = abs(ema50 - ema200) / max(1.0, vol_h1["atr14"] or 3.0)

    # ─── PRIORITY 1 -> 7 CLASSIFICATION ─────────────────────────────────────
    regime = "SIDEWAYS / RANGING"
    regime_code = "SIDEWAYS"
    bias = "NEUTRAL"
    allowed_directions = ["BUY", "SELL"]
    allowed_strategies = ["RANGE_EDGE_SNR", "BOOKMAP_ABSORPTION"]
    blocked_strategies = ["BREAKOUT_MOMENTUM", "MID_RANGE_TIER4"]
    reason = f"ADX {eff_adx} < 22 & price ranging around VWAP (${vwap:.2f})"
    color = "#fbbf24"  # Amber

    # Pre-compute strong impulse trend flags (catches rapid -$85 / +$85 Gold trends before EMA50 crosses EMA200)
    strong_bull_impulse = (
        p > ema50 + vol_h1["atr14"]
        and p > ema200 + vol_h1["atr14"]
        and adx_h1["plus_di"] >= adx_h1["minus_di"] + 8.0
        and eff_adx >= 24.0
    )
    strong_bear_impulse = (
        p < ema50 - vol_h1["atr14"]
        and p < ema200 - vol_h1["atr14"]
        and adx_h1["minus_di"] >= adx_h1["plus_di"] + 8.0
        and eff_adx >= 24.0
    )

    # PRIORITY 1: NEWS EVENT
    if bool(ns.get("is_blocked", False) or ns.get("active", False)):
        regime = "NEWS EVENT"
        regime_code = "NEWS_EVENT"
        bias = "NEUTRAL"
        allowed_directions = []
        allowed_strategies = ["NEWS_CALCULATOR_ONLY"]
        blocked_strategies = ["ALL_STANDARD_SIGNALS", "ALL_AUTO_ENTRIES"]
        reason = str(ns.get("headline") or "High-Impact USD News Freeze / Post-News Aftershock Active")
        color = "#ef4444"  # Red

    # PRIORITY 2: LOW LIQUIDITY
    elif (
        wide_spread
        or (is_rollover_window and not is_backtest)
        or (vol_m15["expansion_ratio"] < 0.62 and vol_ratio_m15 < 0.55 and eff_adx < 18.0)
        or ((not is_backtest) and l2_total_oz > 0 and l2_total_oz < 3.0 and real_trades_5m == 0)
    ):
        regime = "LOW LIQUIDITY"
        regime_code = "LOW_LIQUIDITY"
        bias = "NEUTRAL"
        allowed_directions = []
        allowed_strategies = ["WAIT_FOR_LIQUIDITY"]
        blocked_strategies = ["ALL_ENTRIES"]
        if wide_spread:
            reason = f"Spread too wide (${spread:.2f} > $0.85) — thin liquidity"
        elif is_rollover_window:
            reason = "Daily Market Rollover window (5:00–6:15 AM MYT) — low liquidity"
        else:
            reason = f"Volatility compression (ATR {vol_m15['expansion_ratio']:.2f}x) & thin volume ({vol_ratio_m15:.2f}x)"
        color = "#94a3b8"  # Slate grey

    # PRIORITY 3: HIGH VOLATILITY
    elif eff_exp >= 2.15 or m5_range_last >= 8.50:
        regime = "HIGH VOLATILITY"
        regime_code = "HIGH_VOLATILITY"
        bias = "BULLISH" if p > ema50 else ("BEARISH" if p < ema50 else "NEUTRAL")
        allowed_directions = ["BUY"] if bias == "BULLISH" else (["SELL"] if bias == "BEARISH" else [])
        allowed_strategies = ["A_PLUS_SNIPER_WIDE_SL"]
        blocked_strategies = ["TIER4_SCALPING", "COUNTER_TREND", "TIGHT_SL"]
        reason = f"Extreme volatility expansion (ATR {eff_exp:.2f}x | M5 range ${m5_range_last:.2f}) — Tier 4 blocked"
        color = "#f97316"  # Orange

    # PRIORITY 4: BREAKOUT
    elif breakout_dir in ("BUY", "SELL") and displacement_detected and (eff_exp >= 1.35 or vol_ratio_m15 >= 1.35 or adx_m15["adx_rising"]):
        regime = "BREAKOUT"
        regime_code = "BREAKOUT"
        bias = "BULLISH" if breakout_dir == "BUY" else "BEARISH"
        allowed_directions = [breakout_dir]
        allowed_strategies = ["BREAKOUT_RETEST", "MSS_MOMENTUM", "FVG_CONTINUATION"]
        blocked_strategies = ["COUNTER_TREND_SNR_BOUNCE", "MEAN_REVERSION"]
        reason = f"{breakout_dir} Displacement Breakout (ATR {eff_exp:.2f}x | Vol {vol_ratio_m15:.2f}x | ADX {adx_m15['adx']})"
        color = "#a855f7"  # Purple

    # PRIORITY 5: TRENDING BULLISH (Classic EMA50>EMA200 OR strong impulse >=1x H1 ATR above BOTH EMAs with +DI dominance!)
    elif (
        (
            ema50 > ema200
            and p >= ema50 - (vol_h1["atr14"] * 0.35)
            and (eff_adx >= 21.0 or ema_gap_atr >= 0.85)
            and (adx_h1["plus_di"] >= adx_h1["minus_di"] - 2.0 or h1_struct == "BULLISH_BOS")
            and p >= vwap - (vol_h1["atr14"] * 0.40)
        )
        or strong_bull_impulse
    ):
        regime = "TRENDING BULLISH"
        regime_code = "TRENDING_BULLISH"
        bias = "BULLISH"
        allowed_directions = ["BUY"]
        allowed_strategies = ["BUY_PULLBACK_FVG_OB", "BUY_HTF_SNR", "BUY_SNIPER"]
        blocked_strategies = ["SELL_COUNTER_TREND", "SELL_TIER4"]
        reason = f"EMA50 (${ema50:.1f}) vs EMA200 (${ema200:.1f}) | ADX {adx_h1['adx']} (+DI {adx_h1['plus_di']}) | Price ${p:.1f}"
        color = "#10b981"  # Emerald green

    # PRIORITY 6: TRENDING BEARISH
    elif (
        (
            ema50 < ema200
            and p <= ema50 + (vol_h1["atr14"] * 0.35)
            and (eff_adx >= 21.0 or ema_gap_atr >= 0.85)
            and (adx_h1["minus_di"] >= adx_h1["plus_di"] - 2.0 or h1_struct == "BEARISH_BOS")
            and p <= vwap + (vol_h1["atr14"] * 0.40)
        )
        or strong_bear_impulse
    ):
        regime = "TRENDING BEARISH"
        regime_code = "TRENDING_BEARISH"
        bias = "BEARISH"
        allowed_directions = ["SELL"]
        allowed_strategies = ["SELL_PULLBACK_FVG_OB", "SELL_HTF_SNR", "SELL_SNIPER"]
        blocked_strategies = ["BUY_COUNTER_TREND", "BUY_TIER4"]
        reason = f"EMA50 (${ema50:.1f}) vs EMA200 (${ema200:.1f}) | ADX {adx_h1['adx']} (-DI {adx_h1['minus_di']}) | Price ${p:.1f}"
        color = "#f43f5e"  # Rose red

    # PRIORITY 7: SIDEWAYS / RANGING (default)
    else:
        regime = "SIDEWAYS / RANGING"
        regime_code = "SIDEWAYS"
        bias = "NEUTRAL"
        # In sideways, only allow BUY near range bottom (<= 35%) and SELL near range top (>= 65%)
        allowed_directions = []
        if range_pos <= 0.38:
            allowed_directions.append("BUY")
        if range_pos >= 0.62:
            allowed_directions.append("SELL")
        allowed_strategies = ["RANGE_EDGE_SNR", "BOOKMAP_ABSORPTION"]
        blocked_strategies = ["BREAKOUT_MOMENTUM", "MID_RANGE_ENTRIES", "TIER4_TREND"]
        reason = f"Ranging market (ADX {adx_h1['adx']} / M15 {adx_m15['adx']} | Pos {int(range_pos*100)}% of range) — edge absorption only"
        color = "#fbbf24"

    return {
        "regime": regime,
        "regime_code": regime_code,
        "bias": bias,
        "color": color,
        "reason": reason,
        "allowed_directions": allowed_directions,
        "allowed_strategies": allowed_strategies,
        "blocked_strategies": blocked_strategies,
        "metrics": {
            "ema50": ema50,
            "ema200": ema200,
            "vwap": vwap,
            "adx_h1": adx_h1["adx"],
            "plus_di_h1": adx_h1["plus_di"],
            "minus_di_h1": adx_h1["minus_di"],
            "adx_m15": adx_m15["adx"],
            "adx_rising": bool(adx_h1["adx_rising"] or adx_m15["adx_rising"]),
            "atr14_h1": vol_h1["atr14"],
            "atr_expansion": eff_exp,
            "vol_ratio_m15": vol_ratio_m15,
            "m5_range": m5_range_last,
            "h1_structure": h1_struct,
            "displacement": displacement_detected,
            "breakout_dir": breakout_dir,
            "range_pos": range_pos,
            "spread": round(float(spread or 0.50), 2),
        },
        "updated_utc_ms": int(now_ts * 1000),
    }


def is_strategy_allowed_for_regime(
    regime_obj: Optional[Dict[str, Any]],
    direction: str,
    strategy_kind: str = "PRECISION",
    is_tier4: bool = False,
) -> Tuple[bool, str]:
    """
    Master Strategy Activation Gate:
    Ensures each strategy activates ONLY in suitable market regimes.
    """
    if not regime_obj:
        return True, "Regime initializing"

    code = str(regime_obj.get("regime_code", "SIDEWAYS")).upper()
    d = str(direction or "").upper()
    allowed_dirs = regime_obj.get("allowed_directions") or []
    metrics = regime_obj.get("metrics") or {}
    r_pos = float(metrics.get("range_pos", 0.5))

    if code == "NEWS_EVENT":
        return False, "ENGINE 1 BLOCK: NEWS EVENT active — standard entries disabled"
    if code == "LOW_LIQUIDITY":
        return False, "ENGINE 1 BLOCK: LOW LIQUIDITY — no-trade zone"
    if code == "HIGH_VOLATILITY":
        if is_tier4:
            return False, "ENGINE 1 BLOCK: HIGH VOLATILITY — Tier 4 disabled (A+/S++ only)"
        if allowed_dirs and d not in allowed_dirs:
            return False, f"ENGINE 1 BLOCK: HIGH VOLATILITY opposing {regime_obj.get('bias')} flow"
        return True, "Allowed (High Volatility A+/S++ with-flow)"
    if code == "BREAKOUT":
        if d not in allowed_dirs:
            return False, f"ENGINE 1 BLOCK: BREAKOUT {allowed_dirs} active — counter-trend {d} disabled"
        return True, f"Allowed (Breakout {d} continuation)"
    if code == "TRENDING_BULLISH":
        if d != "BUY":
            return False, "ENGINE 1 BLOCK: TRENDING BULLISH — SELL counter-trend disabled"
        return True, "Allowed (Trending Bullish BUY Pullback)"
    if code == "TRENDING_BEARISH":
        if d != "SELL":
            return False, "ENGINE 1 BLOCK: TRENDING BEARISH — BUY counter-trend disabled"
        return True, "Allowed (Trending Bearish SELL Pullback)"
    if code == "SIDEWAYS":
        if strategy_kind == "PRECISION":
            # Precision trend/MSS engine requires range edge (<=35% for BUY, >=65% for SELL)
            at_edge = (d == "BUY" and r_pos <= 0.35) or (d == "SELL" and r_pos >= 0.65)
            if not at_edge:
                return False, f"ENGINE 1 BLOCK: SIDEWAYS mid-range ({int(r_pos*100)}%) — edge setups only"
            return True, f"Allowed (Sideways Range-Edge {d})"
        if is_tier4:
            return False, "ENGINE 1 BLOCK: SIDEWAYS — Tier 4 trend/scalp disabled (A+/S++ edge only)"
        if d not in allowed_dirs:
            return False, f"ENGINE 1 BLOCK: SIDEWAYS mid-range ({int(r_pos*100)}%) — wait for range edge"
        return True, f"Allowed (Sideways Range-Edge {d})"

    return True, "Allowed"
