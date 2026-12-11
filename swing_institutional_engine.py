"""
GRINGGO ORDERFLOW — SWING INSTITUTIONAL ENGINE (D1 / H4 -> H1) (v150.0)

Multi-day XAUUSD institutional swing engine built strictly on CLOSED candles
(ZERO repainting, ZERO look-ahead bias, 100% genuine market & taker-delta data):

Top-Down Architecture:
  1. D1 & H4 Macro Trend Bias (EMA 50 / EMA 200 + Confirmed Fractal BOS / Structure)
  2. HTF Key Value Locations:
       - D1 / H4 Confirmed Swing SNR zones & Previous Weekly High/Low (PWH/PWL)
       - Unmitigated H4 Fair Value Gaps (FVG) & Institutional Order Blocks (OB)
  3. H1 / H4 Institutional Japanese Candlestick Confirmation (v149.0 Zero-Repaint Rules):
       - Morning Star, Evening Star, Bull/Bear Engulfing, Hammer, Shooting Star,
         Dragonfly/Gravestone Doji (backward-only swings + prior trend context + Real Delta/Vol)
  4. H1 Structure Confirmation & 50% 4-Candle Pullback Entry Zone
  5. Adaptive Swing ATR Stop Loss (1.35x-2.60x H1/H4 ATR — immune to broker spread noise!)
     + Minimum 1:2.5 R:R (TP1=1.5R, TP2=2.5R, TP3=4.0R) + H4 Chandelier Trailing Exit.
"""
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple


# ─── Non-Repainting Core Indicators ─────────────────────────────────────────

def _ema_series(vals: List[float], period: int) -> List[float]:
    if not vals:
        return []
    k = 2.0 / (period + 1.0)
    out = [float(vals[0])]
    for v in vals[1:]:
        out.append(float(v) * k + out[-1] * (1.0 - k))
    return out


def _calc_atr(bars: List[Dict[str, Any]], period: int = 14) -> float:
    if len(bars) < 2:
        return 0.0
    trs: List[float] = []
    for i in range(1, len(bars)):
        h = float(bars[i].get("high", 0.0) or 0.0)
        l = float(bars[i].get("low", 0.0) or 0.0)
        pc = float(bars[i - 1].get("close", 0.0) or 0.0)
        if h > 0 and l > 0 and pc > 0:
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if not trs:
        return 0.0
    w = trs[-period:]
    return round(sum(w) / len(w), 3)


def _find_confirmed_swings(bars: List[Dict[str, Any]], left: int = 2, right: int = 2) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Strictly non-repainting confirmed fractal swings."""
    highs: List[Dict[str, Any]] = []
    lows: List[Dict[str, Any]] = []
    n = len(bars)
    if n < left + right + 1:
        return highs, lows
    for i in range(left, n - right):
        hi = float(bars[i]["high"])
        lo = float(bars[i]["low"])
        if all(hi > float(bars[j]["high"]) for j in range(i - left, i)) and all(
            hi >= float(bars[j]["high"]) for j in range(i + 1, i + right + 1)
        ):
            highs.append({"idx": i, "price": round(hi, 2)})
        if all(lo < float(bars[j]["low"]) for j in range(i - left, i)) and all(
            lo <= float(bars[j]["low"]) for j in range(i + 1, i + right + 1)
        ):
            lows.append({"idx": i, "price": round(lo, 2)})
    return highs, lows


def _detect_htf_fvg_and_ob(h4_closed: List[Dict[str, Any]], live_price: float, atr4: float) -> Dict[str, Any]:
    """Extracts nearest unmitigated H4 Bull/Bear FVG and Order Block strictly on closed H4 bars."""
    out: Dict[str, Any] = {"bull_zone": None, "bear_zone": None, "zones_bull": [], "zones_bear": []}
    if len(h4_closed) < 12:
        return out
    recent = h4_closed[-40:]
    n = len(recent)
    for i in range(2, n):
        c0, c1, c2 = recent[i - 2], recent[i - 1], recent[i]
        # Bullish FVG: c2.low > c0.high
        if float(c2["low"]) > float(c0["high"]) + atr4 * 0.15:
            z_lo, z_hi = round(float(c0["high"]), 2), round(float(c2["low"]), 2)
            # Check not fully broken below since formation
            broken = any(float(recent[k]["close"]) < z_lo - atr4 * 0.20 for k in range(i + 1, n))
            if not broken:
                out["zones_bull"].append({"name": "H4 BULL FVG", "low": z_lo, "high": z_hi, "mid": round((z_lo + z_hi) * 0.5, 2)})
        # Bearish FVG: c2.high < c0.low
        if float(c2["high"]) < float(c0["low"]) - atr4 * 0.15:
            z_lo, z_hi = round(float(c2["high"]), 2), round(float(c0["low"]), 2)
            broken = any(float(recent[k]["close"]) > z_hi + atr4 * 0.20 for k in range(i + 1, n))
            if not broken:
                out["zones_bear"].append({"name": "H4 BEAR FVG", "low": z_lo, "high": z_hi, "mid": round((z_lo + z_hi) * 0.5, 2)})

        # Institutional H4 Order Block (strong displacement bar engulfing prior opposing bar)
        b1_body = float(c1["close"]) - float(c1["open"])
        b2_body = float(c2["close"]) - float(c2["open"])
        if b1_body < 0 and b2_body >= atr4 * 1.15 and float(c2["close"]) > float(c1["high"]):
            z_lo, z_hi = round(float(c1["low"]), 2), round(float(c1["high"]), 2)
            broken = any(float(recent[k]["close"]) < z_lo - atr4 * 0.20 for k in range(i + 1, n))
            if not broken:
                out["zones_bull"].append({"name": "H4 BULL OB", "low": z_lo, "high": z_hi, "mid": round((z_lo + z_hi) * 0.5, 2)})
        if b1_body > 0 and b2_body <= -atr4 * 1.15 and float(c2["close"]) < float(c1["low"]):
            z_lo, z_hi = round(float(c1["low"]), 2), round(float(c1["high"]), 2)
            broken = any(float(recent[k]["close"]) > z_hi + atr4 * 0.20 for k in range(i + 1, n))
            if not broken:
                out["zones_bear"].append({"name": "H4 BEAR OB", "low": z_lo, "high": z_hi, "mid": round((z_lo + z_hi) * 0.5, 2)})

    if out["zones_bull"]:
        out["bull_zone"] = min(out["zones_bull"], key=lambda z: abs(live_price - z["mid"]))
    if out["zones_bear"]:
        out["bear_zone"] = min(out["zones_bear"], key=lambda z: abs(live_price - z["mid"]))
    return out


def detect_japanese_candle_signal(bars: List[Dict[str, Any]], direction: str) -> Dict[str, Any]:
    """
    Zero-repaint backward-only Institutional Japanese Candlestick detector (v149.0 spec)
    evaluated on the latest CLOSED H1/H4 candle (bars[-1]) with prior trend context & real delta!
    """
    if len(bars) < 16 or direction not in ("BUY", "SELL"):
        return {"confirmed": False, "pattern": "NONE", "of_confirmed": False, "zone_bot": 0.0, "zone_top": 0.0}

    c0, c1, c2 = bars[-3], bars[-2], bars[-1]
    rngs = [max(0.10, float(b["high"]) - float(b["low"])) for b in bars[-15:-1]]
    vols = [max(0.01, float(b.get("volume", 1.0) or 1.0)) for b in bars[-15:-1]]
    avg_r = max(1.0, sum(rngs) / max(1, len(rngs)))
    avg_v = max(1.0, sum(vols) / max(1, len(vols)))

    r0, b0 = max(0.10, float(c0["high"]) - float(c0["low"])), abs(float(c0["close"]) - float(c0["open"]))
    r1, b1 = max(0.10, float(c1["high"]) - float(c1["low"])), abs(float(c1["close"]) - float(c1["open"]))
    r2, b2 = max(0.10, float(c2["high"]) - float(c2["low"])), abs(float(c2["close"]) - float(c2["open"]))
    if r2 < avg_r * 0.45:
        return {"confirmed": False, "pattern": "NONE", "of_confirmed": False, "zone_bot": 0.0, "zone_top": 0.0}

    o2, h2, l2, cl2 = float(c2["open"]), float(c2["high"]), float(c2["low"]), float(c2["close"])
    o1, h1, l1, cl1 = float(c1["open"]), float(c1["high"]), float(c1["low"]), float(c1["close"])
    o0, h0, l0, cl0 = float(c0["open"]), float(c0["high"]), float(c0["low"]), float(c0["close"])
    u_w2 = h2 - max(o2, cl2)
    l_w2 = min(o2, cl2) - l2

    # Strictly backward-only prior 6-bar context (ZERO look-ahead!)
    prev6 = bars[-7:-1]
    prior_hi = max(float(b["high"]) for b in prev6)
    prior_lo = min(float(b["low"]) for b in prev6)
    had_drop = (prior_hi - min(l1, l2)) >= avg_r * 0.65
    had_rally = (max(h1, h2) - prior_lo) >= avg_r * 0.65
    is_local_lo = l2 <= prior_lo + 0.10
    is_local_hi = h2 >= prior_hi - 0.10

    v2 = max(0.01, float(c2.get("volume", 1.0) or 1.0))
    d2 = float(c2.get("delta", 0.0) or 0.0)
    of_bull = (d2 > 0 and v2 >= avg_v * 0.80) or (d2 >= max(0.5, v2 * 0.10))
    of_bear = (d2 < 0 and v2 >= avg_v * 0.80) or (d2 <= -max(0.5, v2 * 0.10))
    mid2 = round((o2 + cl2) * 0.5, 2)

    if direction == "BUY" and had_drop:
        if (
            cl0 < o0 and b0 >= avg_r * 0.45 and (b0 / r0) >= 0.45
            and b1 <= r0 * 0.38 and l1 <= l0 + avg_r * 0.30
            and cl2 > o2 and b2 >= avg_r * 0.40 and cl2 >= (o0 + cl0) * 0.50
        ):
            return {"confirmed": True, "pattern": "MORNING_STAR", "of_confirmed": of_bull, "zone_bot": round(min(l1, l2), 2), "zone_top": max(round(min(l1, l2), 2) + 0.5, mid2)}
        if cl1 < o1 and cl2 > o2 and cl2 >= o1 and o2 <= cl1 + 0.25 and b2 >= avg_r * 0.50 and b2 >= b1 * 1.10:
            return {"confirmed": True, "pattern": "BULL_ENGULF", "of_confirmed": of_bull, "zone_bot": round(l2, 2), "zone_top": max(round(l2, 2) + 0.5, mid2)}
        if (not is_local_hi) and (l_w2 / r2) >= 0.50 and (b2 / r2) <= 0.34 and (u_w2 / r2) <= 0.22:
            return {"confirmed": True, "pattern": "HAMMER_PIN", "of_confirmed": of_bull, "zone_bot": round(l2, 2), "zone_top": round(max(o2, cl2), 2)}
        if (not is_local_hi) and (b2 / r2) <= 0.14 and (l_w2 / r2) >= 0.58:
            return {"confirmed": True, "pattern": "DRAGONFLY_DOJI", "of_confirmed": of_bull, "zone_bot": round(l2, 2), "zone_top": round(max(o2, cl2), 2)}
        # Strong institutional bullish reclaim close off pullback low
        if cl2 > o2 and (b2 / r2) >= 0.55 and cl2 > h1 and of_bull:
            return {"confirmed": True, "pattern": "BULL_RECLAIM_CLOSE", "of_confirmed": True, "zone_bot": round(l2, 2), "zone_top": mid2}

    elif direction == "SELL" and had_rally:
        if (
            cl0 > o0 and b0 >= avg_r * 0.45 and (b0 / r0) >= 0.45
            and b1 <= r0 * 0.38 and h1 >= h0 - avg_r * 0.30
            and cl2 < o2 and b2 >= avg_r * 0.40 and cl2 <= (o0 + cl0) * 0.50
        ):
            return {"confirmed": True, "pattern": "EVENING_STAR", "of_confirmed": of_bear, "zone_bot": min(round(max(h1, h2), 2) - 0.5, mid2), "zone_top": round(max(h1, h2), 2)}
        if cl1 > o1 and cl2 < o2 and cl2 <= o1 and o2 >= cl1 - 0.25 and b2 >= avg_r * 0.50 and b2 >= b1 * 1.10:
            return {"confirmed": True, "pattern": "BEAR_ENGULF", "of_confirmed": of_bear, "zone_bot": min(round(h2, 2) - 0.5, mid2), "zone_top": round(h2, 2)}
        if (not is_local_lo) and (u_w2 / r2) >= 0.50 and (b2 / r2) <= 0.34 and (l_w2 / r2) <= 0.22:
            return {"confirmed": True, "pattern": "SHOOTING_STAR", "of_confirmed": of_bear, "zone_bot": round(min(o2, cl2), 2), "zone_top": round(h2, 2)}
        if (not is_local_lo) and (b2 / r2) <= 0.14 and (u_w2 / r2) >= 0.58:
            return {"confirmed": True, "pattern": "GRAVESTONE_DOJI", "of_confirmed": of_bear, "zone_bot": round(min(o2, cl2), 2), "zone_top": round(h2, 2)}
        if cl2 < o2 and (b2 / r2) >= 0.55 and cl2 < l1 and of_bear:
            return {"confirmed": True, "pattern": "BEAR_RECLAIM_CLOSE", "of_confirmed": True, "zone_bot": mid2, "zone_top": round(h2, 2)}

    return {"confirmed": False, "pattern": "NONE", "of_confirmed": False, "zone_bot": 0.0, "zone_top": 0.0}


# ─── Main Swing Engine Evaluator (D1/H4 -> H1) ──────────────────────────────

def evaluate_swing_setup(
    d1_closed: List[Dict[str, Any]],
    h4_closed: List[Dict[str, Any]],
    h1_closed: List[Dict[str, Any]],
    live_price: float,
    news_protection: Optional[Dict[str, Any]] = None,
    structural_levels: Optional[Dict[str, Any]] = None,
    is_backtest: bool = False,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Evaluates the Institutional Multi-Day Swing Setup strictly on closed D1 / H4 / H1 candles.
    """
    now = float(now_ts or time.time())
    out: Dict[str, Any] = {
        "engine": "SWING ENGINE — D1/H4 → H1 INSTITUTIONAL",
        "signal": "WAIT",
        "stage": "SCANNING",
        "d1_bias": "NEUTRAL",
        "h4_bias": "NEUTRAL",
        "h4_structure": "NONE",
        "value_zone": "NONE",
        "at_value_zone": False,
        "candle_pattern": "NONE",
        "candle_of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "entry_zone": "",
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 0.0,
        "h4_atr": 0.0,
        "h4_ema50": 0.0,
        "h4_ema200": 0.0,
        "invalidation_rule": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if len(h4_closed) < 55 or len(h1_closed) < 30:
        out["reasons_blocked"].append("Data lilin tertutup H4/H1 tidak mencukupi untuk analisis Swing")
        return out

    p = round(float(live_price or h1_closed[-1]["close"]), 2)
    accepted: List[str] = []
    blocked: List[str] = []

    # 1. D1 Macro Trend Bias (EMA 20 / EMA 50)
    d1_bias = "NEUTRAL"
    if len(d1_closed) >= 25:
        d1_c = [float(b["close"]) for b in d1_closed]
        d1_e20 = _ema_series(d1_c, 20)[-1]
        d1_e50 = _ema_series(d1_c, min(50, len(d1_c)))[-1]
        if d1_c[-1] > d1_e20 and d1_e20 >= d1_e50:
            d1_bias = "BULLISH"
        elif d1_c[-1] < d1_e20 and d1_e20 <= d1_e50:
            d1_bias = "BEARISH"
    out["d1_bias"] = d1_bias

    # 2. H4 Trend, EMA 50 / EMA 200 & Confirmed Fractal Structure
    h4_c = [float(b["close"]) for b in h4_closed]
    h4_e20 = round(_ema_series(h4_c, 20)[-1], 2)
    h4_e50_s = _ema_series(h4_c, 50)
    h4_e50 = round(h4_e50_s[-1], 2)
    h4_e50_prev = round(h4_e50_s[-4], 2) if len(h4_e50_s) >= 4 else h4_e50
    h4_e200 = round(_ema_series(h4_c, min(200, len(h4_c)))[-1], 2)
    atr4 = max(3.5, _calc_atr(h4_closed, 14))
    atr1 = max(1.8, _calc_atr(h1_closed, 14))

    sw_h4, sw_l4 = _find_confirmed_swings(h4_closed[-60:], left=2, right=2)
    h4_struct = "RANGING"
    if len(sw_h4) >= 2 and len(sw_l4) >= 2:
        if sw_h4[-1]["price"] > sw_h4[-2]["price"] and sw_l4[-1]["price"] >= sw_l4[-2]["price"]:
            h4_struct = "BULLISH_HH_HL"
        elif sw_h4[-1]["price"] <= sw_h4[-2]["price"] and sw_l4[-1]["price"] < sw_l4[-2]["price"]:
            h4_struct = "BEARISH_LH_LL"

    h4_bull = (h4_c[-1] > h4_e200 and h4_e50 >= h4_e200 - atr4 * 0.25 and h4_e50 >= h4_e50_prev - atr4 * 0.15)
    h4_bear = (h4_c[-1] < h4_e200 and h4_e50 <= h4_e200 + atr4 * 0.25 and h4_e50 <= h4_e50_prev + atr4 * 0.15)

    h4_bias = "BULLISH" if h4_bull else ("BEARISH" if h4_bear else "NEUTRAL")
    out.update({
        "h4_bias": h4_bias,
        "h4_structure": h4_struct,
        "h4_atr": round(atr4, 2),
        "h4_ema50": h4_e50,
        "h4_ema200": h4_e200,
    })

    # Determine dominant macro swing direction (require H4 trend + D1 not opposing!)
    direction = "NONE"
    if h4_bias == "BULLISH" and d1_bias != "BEARISH":
        direction = "BUY"
        accepted.append(f"Trend Makro BULLISH: D1 {d1_bias} + H4 atas EMA200 (${h4_e200:.1f}) & EMA50 (${h4_e50:.1f})")
    elif h4_bias == "BEARISH" and d1_bias != "BULLISH":
        direction = "SELL"
        accepted.append(f"Trend Makro BEARISH: D1 {d1_bias} + H4 bawah EMA200 (${h4_e200:.1f}) & EMA50 (${h4_e50:.1f})")
    else:
        blocked.append(f"Tiada keselarasan Trend Makro D1 ({d1_bias}) / H4 ({h4_bias})")
        out["reasons_blocked"] = blocked
        return out

    # 3. HTF Key Value Location (H4 EMA20/EMA50 Pullback, H4 FVG/OB, H4 Swing SNR, PWH/PWL)
    htf_zones = _detect_htf_fvg_and_ob(h4_closed, p, atr4)
    lv = structural_levels or {}
    h1_last = h1_closed[-1]
    h1_lo, h1_hi, h1_c = float(h1_last["low"]), float(h1_last["high"]), float(h1_last["close"])
    h1_recent4 = h1_closed[-4:]
    min_l4 = min(float(b["low"]) for b in h1_recent4)
    max_h4 = max(float(b["high"]) for b in h1_recent4)

    tol4 = max(2.5, atr4 * 0.55)
    at_value = False
    value_name = "NONE"

    if direction == "BUY":
        # Check pullback into H4 EMA20/EMA50, H4 Bull FVG/OB, H4 Swing Support, or PWL/PDL
        if htf_zones["bull_zone"] and min_l4 <= htf_zones["bull_zone"]["high"] + tol4 * 0.4 and max_h4 >= htf_zones["bull_zone"]["low"] - tol4 * 0.4:
            at_value, value_name = True, f"{htf_zones['bull_zone']['name']} (${htf_zones['bull_zone']['mid']:.1f})"
        elif abs(min_l4 - h4_e50) <= tol4 or (min_l4 <= h4_e20 + tol4 * 0.35 and min_l4 >= h4_e50 - tol4 * 0.5):
            at_value, value_name = True, f"H4 EMA20/50 VALUE ZONE (${h4_e50:.1f}-${h4_e20:.1f})"
        elif sw_l4 and abs(min_l4 - sw_l4[-1]["price"]) <= tol4:
            at_value, value_name = True, f"H4 SWING SNR SUPPORT (${sw_l4[-1]['price']:.1f})"
        elif float(lv.get("pwl", 0.0) or 0.0) > 100 and abs(min_l4 - float(lv["pwl"])) <= tol4:
            at_value, value_name = True, f"PWL MACRO SUPPORT (${float(lv['pwl']):.1f})"
        # Reject chasing far above H4 EMA20
        overextended = (h1_c - h4_e20) > atr4 * 1.35
    else:
        if htf_zones["bear_zone"] and max_h4 >= htf_zones["bear_zone"]["low"] - tol4 * 0.4 and min_l4 <= htf_zones["bear_zone"]["high"] + tol4 * 0.4:
            at_value, value_name = True, f"{htf_zones['bear_zone']['name']} (${htf_zones['bear_zone']['mid']:.1f})"
        elif abs(max_h4 - h4_e50) <= tol4 or (max_h4 >= h4_e20 - tol4 * 0.35 and max_h4 <= h4_e50 + tol4 * 0.5):
            at_value, value_name = True, f"H4 EMA20/50 VALUE ZONE (${h4_e20:.1f}-${h4_e50:.1f})"
        elif sw_h4 and abs(max_h4 - sw_h4[-1]["price"]) <= tol4:
            at_value, value_name = True, f"H4 SWING SNR RESISTANCE (${sw_h4[-1]['price']:.1f})"
        elif float(lv.get("pwh", 0.0) or 0.0) > 100 and abs(max_h4 - float(lv["pwh"])) <= tol4:
            at_value, value_name = True, f"PWH MACRO RESISTANCE (${float(lv['pwh']):.1f})"
        overextended = (h4_e20 - h1_c) > atr4 * 1.35

    if overextended:
        at_value = False
        blocked.append(f"Harga terlalu jauh daripada H4 EMA20 (${h4_e20:.1f}) — tunggu pullback Swing")
    elif at_value:
        accepted.append(f"Zon Nilai HTF Sah: {value_name}")
    else:
        blocked.append(f"Menunggu harga pullback ke H4 EMA20/50 (${h4_e20:.1f}/${h4_e50:.1f}) atau H4 FVG/OB")

    out["at_value_zone"] = at_value
    out["value_zone"] = value_name

    # 4. H1 (or H4) Institutional Japanese Candlestick + Real Order Flow Delta Confirmation
    pat_h1 = detect_japanese_candle_signal(h1_closed, direction)
    pat_h4 = detect_japanese_candle_signal(h4_closed, direction)
    pat = pat_h4 if pat_h4["confirmed"] else pat_h1
    pat_tf = "H4" if pat_h4["confirmed"] else "H1"

    out["candle_pattern"] = f"{pat_tf} {pat['pattern']}" if pat["confirmed"] else "NONE"
    out["candle_of_confirmed"] = bool(pat["of_confirmed"])
    if pat["confirmed"]:
        accepted.append(f"Lilin Jepun {pat_tf} {pat['pattern']} {'★OF✓' if pat['of_confirmed'] else ''}")
    else:
        blocked.append(f"Menunggu corak Lilin Jepun penolakan {direction} (H1/H4 tutup)")

    # 5. Engine 7 News Blackout Guard (skip entries right inside active FOMC/CPI/NFP blackout)
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        blocked.append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    # 6. Adaptive Swing ATR + Structural SL (120-260p typical — immune to 7.7p spread!) & Min 1:2.5 R:R
    entry = round(h1_c if is_backtest else p, 2)
    min_sl_usd = max(8.0, round(atr4 * 0.95, 2))
    max_sl_usd = max(18.0, min(32.0, round(atr4 * 2.15, 2)))

    if direction == "BUY":
        sl_struct = min(min_l4, pat["zone_bot"] if pat["zone_bot"] > 100 else min_l4) - atr1 * 0.45
        risk = max(min_sl_usd, min(max_sl_usd, entry - sl_struct))
        sl = round(entry - risk, 2)
        tp1 = round(entry + risk * 1.5, 2)
        tp2 = round(entry + risk * 2.5, 2)
        tp3 = round(entry + risk * 4.0, 2)
        e_zone = f"${pat['zone_bot']:.1f} - ${pat['zone_top']:.1f}" if pat["zone_bot"] > 100 else f"${round(entry - atr1 * 0.4, 1):.1f} - ${entry:.1f}"
        inv_rule = f"Swing batal jika lilin H4 tutup di bawah ${sl:.2f} atau H4 patah bawah EMA200 (${h4_e200:.1f})"
    else:
        sl_struct = max(max_h4, pat["zone_top"] if pat["zone_top"] > 100 else max_h4) + atr1 * 0.45
        risk = max(min_sl_usd, min(max_sl_usd, sl_struct - entry))
        sl = round(entry + risk, 2)
        tp1 = round(entry - risk * 1.5, 2)
        tp2 = round(entry - risk * 2.5, 2)
        tp3 = round(entry - risk * 4.0, 2)
        e_zone = f"${pat['zone_bot']:.1f} - ${pat['zone_top']:.1f}" if pat["zone_bot"] > 100 else f"${entry:.1f} - ${round(entry + atr1 * 0.4, 1):.1f}"
        inv_rule = f"Swing batal jika lilin H4 tutup di atas ${sl:.2f} atau H4 patah atas EMA200 (${h4_e200:.1f})"

    rr = round(abs(tp2 - entry) / max(0.5, risk), 2)

    # Confluence Quality Score (0..100)
    score = 20  # H4 trend aligned
    if d1_bias == ("BULLISH" if direction == "BUY" else "BEARISH"):
        score += 15
    if (direction == "BUY" and h4_struct == "BULLISH_HH_HL") or (direction == "SELL" and h4_struct == "BEARISH_LH_LL"):
        score += 10
    if at_value:
        score += 25
    if pat["confirmed"]:
        score += 20
    if pat["of_confirmed"]:
        score += 10
    score = min(100, score)

    if at_value and pat["confirmed"] and pat["of_confirmed"] and news_ok and rr >= 2.5 and score >= 75:
        signal = direction
        stage = f"CONFIRMED_SWING_{direction}"
    elif at_value and news_ok:
        signal = "WAIT"
        stage = "VALUE_ZONE_WATCHLIST"
    else:
        signal = "WAIT"
        stage = "TREND_MONITORING"

    out.update({
        "signal": signal,
        "stage": stage,
        "score": score,
        "entry": entry,
        "entry_zone": e_zone,
        "sl": sl,
        "sl_pips": round(risk * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": rr,
        "invalidation_rule": inv_rule,
        "reasons_accepted": accepted,
        "reasons_blocked": blocked,
    })
    return out


# ─── Multi-Day Swing Exit Manager (Net-BE + H4 Chandelier Trail + TP3 4.0R) ─

def evaluate_swing_exit_step(
    direction: str,
    entry: float,
    initial_sl: float,
    current_sl: float,
    closed_h1_bar: Dict[str, Any],
    h4_ema20: float,
    h4_atr: float,
    be_active: bool,
    trail_active: bool,
) -> Dict[str, Any]:
    """Conservative intrabar SL-first swing trade manager on closed H1 progression."""
    risk = max(2.0, abs(entry - initial_sl))
    hi = float(closed_h1_bar["high"])
    lo = float(closed_h1_bar["low"])
    cl = float(closed_h1_bar["close"])
    new_sl = current_sl

    if direction == "BUY":
        if lo <= current_sl:
            reason = "SWING_TRAIL_WIN" if trail_active else ("NET_BREAKEVEN" if be_active else "STOP_LOSS")
            return {"closed": True, "exit_price": current_sl, "reason": reason, "new_sl": current_sl, "be_active": be_active, "trail_active": trail_active}
        tp3 = round(entry + risk * 4.0, 2)
        if hi >= tp3:
            return {"closed": True, "exit_price": tp3, "reason": "TP3_4R_TARGET", "new_sl": current_sl, "be_active": True, "trail_active": True}
        if hi >= entry + risk * 1.25:
            be_active = True
            new_sl = max(new_sl, round(entry + 1.20, 2))  # Covers spread + overnight swap
        if hi >= entry + risk * 1.85:
            trail_active = True
            trail_cand = round(max(h4_ema20 - h4_atr * 0.65, cl - h4_atr * 1.25), 2)
            new_sl = max(new_sl, round(entry + risk * 0.90, 2), trail_cand)
        return {"closed": False, "exit_price": 0.0, "reason": "HOLD", "new_sl": round(new_sl, 2), "be_active": be_active, "trail_active": trail_active}
    else:
        if hi >= current_sl:
            reason = "SWING_TRAIL_WIN" if trail_active else ("NET_BREAKEVEN" if be_active else "STOP_LOSS")
            return {"closed": True, "exit_price": current_sl, "reason": reason, "new_sl": current_sl, "be_active": be_active, "trail_active": trail_active}
        tp3 = round(entry - risk * 4.0, 2)
        if lo <= tp3:
            return {"closed": True, "exit_price": tp3, "reason": "TP3_4R_TARGET", "new_sl": current_sl, "be_active": True, "trail_active": True}
        if lo <= entry - risk * 1.25:
            be_active = True
            new_sl = min(new_sl, round(entry - 1.20, 2))
        if lo <= entry - risk * 1.85:
            trail_active = True
            trail_cand = round(min(h4_ema20 + h4_atr * 0.65, cl + h4_atr * 1.25), 2)
            new_sl = min(new_sl, round(entry - risk * 0.90, 2), trail_cand)
        return {"closed": False, "exit_price": 0.0, "reason": "HOLD", "new_sl": round(new_sl, 2), "be_active": be_active, "trail_active": trail_active}
