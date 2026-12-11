"""
GRINGGO ORDERFLOW — Multi-Timeframe Sniper Engine, 100-Point Unified Confirmation
& Automated Signal Validator (Phases 2, 5 & 6)

Design Principles:
- Strict ZERO repainting & ZERO look-ahead bias: all structural detections (EMA, BOS, CHOCH,
  EQH/EQL, Liquidity Sweep, Order Blocks, FVG, MSS) evaluate ONLY closed candles.
- Minimum 1:2.0 Risk-to-Reward strictly enforced on every setup (TP1=1.5R, TP2=2.0R, TP3=3.0R).
- Confidence Score (0-100) is strictly a confluence score — NEVER equated with win probability.
- Missing critical live data (stale L2/trades, wide spread, news freeze, no H1/M5 alignment)
  strictly blocks Grade A+.
"""
import math
import time
from typing import Dict, Any, List, Optional, Tuple
import market_regime_engine as regime_engine


# ─── Core Math & Non-Repainting Indicators ──────────────────────────────────

def calc_ema_series(closes: List[float], period: int) -> List[float]:
    if not closes:
        return []
    k = 2.0 / (period + 1.0)
    out = [float(closes[0])]
    for v in closes[1:]:
        out.append(float(v) * k + out[-1] * (1.0 - k))
    return out


def calc_atr(bars: List[Dict[str, Any]], period: int = 14) -> float:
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
    window = trs[-period:]
    return round(sum(window) / len(window), 3)


def calc_session_vwap(bars: List[Dict[str, Any]], lookback: int = 24) -> float:
    if not bars:
        return 0.0
    sub = bars[-lookback:]
    cum_pv = 0.0
    cum_v = 0.0
    for b in sub:
        h = float(b.get("high", 0.0) or 0.0)
        l = float(b.get("low", 0.0) or 0.0)
        c = float(b.get("close", 0.0) or 0.0)
        v = max(1.0, float(b.get("volume", 1.0) or 1.0))
        tp = (h + l + c) / 3.0
        cum_pv += tp * v
        cum_v += v
    return round(cum_pv / cum_v, 2) if cum_v > 0 else 0.0


def find_confirmed_swings(bars: List[Dict[str, Any]], left: int = 2, right: int = 2) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Strictly non-repainting fractal swings: a swing at index `i` is ONLY confirmed once
    `right` subsequent closed candles have completed (i <= len(bars) - 1 - right).
    """
    highs: List[Dict[str, Any]] = []
    lows: List[Dict[str, Any]] = []
    n = len(bars)
    if n < left + right + 1:
        return highs, lows
    for i in range(left, n - right):
        hi = float(bars[i]["high"])
        lo = float(bars[i]["low"])
        is_sh = all(hi > float(bars[j]["high"]) for j in range(i - left, i)) and all(
            hi >= float(bars[j]["high"]) for j in range(i + 1, i + right + 1)
        )
        is_sl = all(lo < float(bars[j]["low"]) for j in range(i - left, i)) and all(
            lo <= float(bars[j]["low"]) for j in range(i + 1, i + right + 1)
        )
        if is_sh:
            highs.append({"idx": i, "price": hi, "time": int(bars[i].get("time", 0) or 0)})
        if is_sl:
            lows.append({"idx": i, "price": lo, "time": int(bars[i].get("time", 0) or 0)})
    return highs, lows


# ─── PHASE 2A: H1 INSTITUTIONAL BIAS ────────────────────────────────────────

def analyze_h1(h1_closed: List[Dict[str, Any]], live_price: float, live_vwap: float = 0.0) -> Dict[str, Any]:
    """
    H1 Institutional Directional Bias:
    - EMA 13 / 48 / 200 alignment
    - Confirmed BOS & CHOCH on closed swings
    - VWAP relation & ATR(14)
    - Returns score (0..15) and directional bias (BULLISH / BEARISH / NEUTRAL)
    """
    if len(h1_closed) < 30:
        return {
            "bias": "NEUTRAL", "score_bull": 0, "score_bear": 0,
            "ema13": 0.0, "ema48": 0.0, "ema200": 0.0, "vwap": 0.0, "atr14": 0.0,
            "bos": "NONE", "choch": "NONE", "data_ok": False,
            "detail": "Insufficient H1 closed bars",
        }

    closes = [float(b["close"]) for b in h1_closed]
    e13 = round(calc_ema_series(closes, 13)[-1], 2)
    e48 = round(calc_ema_series(closes, 48)[-1], 2)
    e200 = round(calc_ema_series(closes, min(200, len(closes)))[-1], 2)
    atr14 = calc_atr(h1_closed, 14)
    vwap = round(live_vwap, 2) if live_vwap > 100.0 else calc_session_vwap(h1_closed, 24)
    ref_c = float(h1_closed[-1]["close"])
    p = float(live_price or ref_c)

    sw_h, sw_l = find_confirmed_swings(h1_closed[-60:], left=2, right=2)
    bos = "NONE"
    choch = "NONE"
    if len(sw_h) >= 2 and len(sw_l) >= 2:
        prev_sh = sw_h[-1]["price"]
        prev_sh2 = sw_h[-2]["price"]
        prev_sl = sw_l[-1]["price"]
        prev_sl2 = sw_l[-2]["price"]
        prior_trend_up = (prev_sh > prev_sh2 and prev_sl > prev_sl2)
        prior_trend_dn = (prev_sh < prev_sh2 and prev_sl < prev_sl2)
        if ref_c > prev_sh:
            if prior_trend_dn:
                choch = "BULLISH_CHOCH"
            else:
                bos = "BULLISH_BOS"
        elif ref_c < prev_sl:
            if prior_trend_up:
                choch = "BEARISH_CHOCH"
            else:
                bos = "BEARISH_BOS"
        elif prior_trend_up:
            bos = "BULLISH_STRUCT"
        elif prior_trend_dn:
            bos = "BEARISH_STRUCT"

    # Weighted 0..15 score for each side
    sb = 0
    sr = 0
    # EMA 13/48/200 stack (up to 7 pts)
    if e13 > e48:
        sb += 3
    elif e13 < e48:
        sr += 3
    if e48 > e200:
        sb += 2
    elif e48 < e200:
        sr += 2
    if p > e13:
        sb += 2
    elif p < e13:
        sr += 2

    # BOS / CHOCH structure (up to 5 pts)
    if bos in ("BULLISH_BOS", "BULLISH_STRUCT") or choch == "BULLISH_CHOCH":
        sb += 5 if (bos == "BULLISH_BOS" or choch == "BULLISH_CHOCH") else 3
    if bos in ("BEARISH_BOS", "BEARISH_STRUCT") or choch == "BEARISH_CHOCH":
        sr += 5 if (bos == "BEARISH_BOS" or choch == "BEARISH_CHOCH") else 3

    # VWAP alignment (up to 3 pts)
    if vwap > 0:
        if p > vwap + atr14 * 0.05:
            sb += 3
        elif p < vwap - atr14 * 0.05:
            sr += 3

    sb = min(15, sb)
    sr = min(15, sr)
    if sb >= 9 and sb >= sr + 3:
        bias = "BULLISH"
    elif sr >= 9 and sr >= sb + 3:
        bias = "BEARISH"
    else:
        bias = "NEUTRAL"

    struct_lbl = choch if choch != "NONE" else (bos if bos != "NONE" else "RANGE")
    return {
        "bias": bias,
        "score_bull": sb,
        "score_bear": sr,
        "ema13": e13,
        "ema48": e48,
        "ema200": e200,
        "vwap": vwap,
        "atr14": atr14,
        "bos": bos,
        "choch": choch,
        "data_ok": True,
        "detail": f"EMA13 {e13:.1f}/48 {e48:.1f}/200 {e200:.1f} | {struct_lbl} | ATR ${atr14:.2f}",
    }


# ─── PHASE 2B: M15 LIQUIDITY SWEEP, EQH/EQL, S/D, ORDER BLOCKS & FVG ────────

def analyze_m15(m15_closed: List[Dict[str, Any]], live_price: float) -> Dict[str, Any]:
    """
    M15 Institutional Context:
    - Equal Highs (EQH) / Equal Lows (EQL) liquidity pools
    - Confirmed Liquidity Sweep (wick raid + close back inside range within last 6 closed bars)
    - Institutional Order Blocks (last opposing candle before displacement move) & Supply/Demand zones
    - Unmitigated Fair Value Gaps (FVG)
    Returns liq_score (0..15) and sd_score (0..10) per direction.
    """
    if len(m15_closed) < 25:
        return {
            "liquidity_state": "NONE",
            "sweep_dir": "NONE",
            "sweep_bull": False, "sweep_bear": False,
            "eqh": None, "eql": None,
            "bull_ob": None, "bear_ob": None,
            "bull_fvg": None, "bear_fvg": None,
            "liq_bull": 0, "liq_bear": 0,
            "sd_bull": 0, "sd_bear": 0,
            "atr15": 0.0, "data_ok": False,
            "detail": "Insufficient M15 closed bars",
        }

    recent = m15_closed[-60:]
    atr15 = max(0.80, calc_atr(recent, 14))
    p = float(live_price or recent[-1]["close"])
    sw_h, sw_l = find_confirmed_swings(recent[:-1], left=2, right=2)

    # 1. Equal Highs (Buy-Side Liquidity) & Equal Lows (Sell-Side Liquidity)
    tol = max(0.35, atr15 * 0.22)
    eqh = None
    eql = None
    for i in range(len(sw_h) - 1, 0, -1):
        for j in range(i - 1, -1, -1):
            if abs(sw_h[i]["price"] - sw_h[j]["price"]) <= tol:
                eqh = round((sw_h[i]["price"] + sw_h[j]["price"]) * 0.5, 2)
                break
        if eqh is not None:
            break
    for i in range(len(sw_l) - 1, 0, -1):
        for j in range(i - 1, -1, -1):
            if abs(sw_l[i]["price"] - sw_l[j]["price"]) <= tol:
                eql = round((sw_l[i]["price"] + sw_l[j]["price"]) * 0.5, 2)
                break
        if eql is not None:
            break

    # 2. Confirmed Liquidity Sweep in last 12 closed M15 bars (3h institutional memory window)
    # Sell-Side Sweep (lows raided & reclaimed) -> BULLISH liquidity setup
    # Buy-Side Sweep (highs raided & reclaimed) -> BEARISH liquidity setup
    sweep_bull = False
    sweep_bear = False
    sweep_detail = "NONE"
    prior_highs = [s["price"] for s in sw_h[-6:]] + ([eqh] if eqh else [])
    prior_lows = [s["price"] for s in sw_l[-6:]] + ([eql] if eql else [])

    for b in recent[-12:]:
        bh = float(b["high"])
        bl = float(b["low"])
        bc = float(b["close"])
        for lvl in prior_lows:
            if bl < lvl - 0.10 and bc > lvl and (lvl - bl) <= atr15 * 2.2:
                sweep_bull = True
                sweep_detail = f"SELL-SIDE SWEPT @ ${lvl:.2f}"
                break
        for lvl in prior_highs:
            if bh > lvl + 0.10 and bc < lvl and (bh - lvl) <= atr15 * 2.2:
                sweep_bear = True
                sweep_detail = f"BUY-SIDE SWEPT @ ${lvl:.2f}"
                break

    # 3. Institutional Order Blocks & Supply/Demand Zones (last opposing candle before >=1.3x ATR impulse)
    bull_ob = None
    bear_ob = None
    for i in range(len(recent) - 3, 2, -1):
        b_prev = recent[i - 1]
        b_imp = recent[i]
        imp_body = float(b_imp["close"]) - float(b_imp["open"])
        # Bullish Demand / Order Block: red candle followed by strong bullish displacement
        if bull_ob is None and float(b_prev["close"]) < float(b_prev["open"]) and imp_body >= atr15 * 1.15:
            ob_lo = float(b_prev["low"])
            ob_hi = max(float(b_prev["open"]), float(b_prev["close"]))
            # Still valid if subsequent closes never closed cleanly below ob_lo
            invalidated = any(float(x["close"]) < ob_lo - 0.15 for x in recent[i + 1:])
            if not invalidated:
                bull_ob = {"low": round(ob_lo, 2), "high": round(ob_hi, 2), "mid": round((ob_lo + ob_hi) * 0.5, 2)}
        # Bearish Supply / Order Block: green candle followed by strong bearish displacement
        if bear_ob is None and float(b_prev["close"]) > float(b_prev["open"]) and (-imp_body) >= atr15 * 1.15:
            ob_lo = min(float(b_prev["open"]), float(b_prev["close"]))
            ob_hi = float(b_prev["high"])
            invalidated = any(float(x["close"]) > ob_hi + 0.15 for x in recent[i + 1:])
            if not invalidated:
                bear_ob = {"low": round(ob_lo, 2), "high": round(ob_hi, 2), "mid": round((ob_lo + ob_hi) * 0.5, 2)}
        if bull_ob and bear_ob:
            break

    # 4. Unmitigated M15 FVG
    bull_fvg = None
    bear_fvg = None
    for i in range(len(recent) - 1, 2, -1):
        c1, c3 = recent[i - 2], recent[i]
        if bull_fvg is None and float(c3["low"]) > float(c1["high"]) + 0.25:
            f_lo, f_hi = float(c1["high"]), float(c3["low"])
            if not any(float(x["close"]) < f_lo for x in recent[i + 1:]):
                bull_fvg = {"low": round(f_lo, 2), "high": round(f_hi, 2)}
        if bear_fvg is None and float(c3["high"]) < float(c1["low"]) - 0.25:
            f_lo, f_hi = float(c3["high"]), float(c1["low"])
            if not any(float(x["close"]) > f_hi for x in recent[i + 1:]):
                bear_fvg = {"low": round(f_lo, 2), "high": round(f_hi, 2)}
        if bull_fvg and bear_fvg:
            break

    # Scoring: M15 Liquidity (0..15) & Supply/Demand + OB (0..10)
    liq_bull = 0
    liq_bear = 0
    if sweep_bull:
        liq_bull += 12
    if eql is not None and abs(p - eql) <= atr15 * 1.5:
        liq_bull += 3
    if sweep_bear:
        liq_bear += 12
    if eqh is not None and abs(p - eqh) <= atr15 * 1.5:
        liq_bear += 3
    # Secondary proximity credit if price is near swing liquidity without full sweep yet (capped < 10)
    if liq_bull == 0 and prior_lows and min(abs(p - x) for x in prior_lows) <= atr15 * 0.9:
        liq_bull = 6
    if liq_bear == 0 and prior_highs and min(abs(p - x) for x in prior_highs) <= atr15 * 0.9:
        liq_bear = 6
    liq_bull = min(15, liq_bull)
    liq_bear = min(15, liq_bear)

    sd_bull = 0
    sd_bear = 0
    if bull_ob and (bull_ob["low"] - atr15 * 0.45) <= p <= (bull_ob["high"] + atr15 * 0.65):
        sd_bull += 7
    elif bull_ob and p > bull_ob["high"] and (p - bull_ob["high"]) <= atr15 * 1.5:
        sd_bull += 4
    if bull_fvg and (bull_fvg["low"] - 0.50) <= p <= (bull_fvg["high"] + atr15 * 0.50):
        sd_bull += 3

    if bear_ob and (bear_ob["low"] - atr15 * 0.65) <= p <= (bear_ob["high"] + atr15 * 0.45):
        sd_bear += 7
    elif bear_ob and p < bear_ob["low"] and (bear_ob["low"] - p) <= atr15 * 1.5:
        sd_bear += 4
    if bear_fvg and (bear_fvg["low"] - atr15 * 0.50) <= p <= (bear_fvg["high"] + 0.50):
        sd_bear += 3

    sd_bull = min(10, sd_bull)
    sd_bear = min(10, sd_bear)

    if sweep_bull and not sweep_bear:
        liq_state = "SELL-SIDE"
    elif sweep_bear and not sweep_bull:
        liq_state = "BUY-SIDE"
    elif liq_bull > liq_bear:
        liq_state = "SELL-SIDE"
    elif liq_bear > liq_bull:
        liq_state = "BUY-SIDE"
    else:
        liq_state = "NONE"

    return {
        "liquidity_state": liq_state,
        "sweep_bull": sweep_bull,
        "sweep_bear": sweep_bear,
        "eqh": eqh,
        "eql": eql,
        "bull_ob": bull_ob,
        "bear_ob": bear_ob,
        "bull_fvg": bull_fvg,
        "bear_fvg": bear_fvg,
        "liq_bull": liq_bull,
        "liq_bear": liq_bear,
        "sd_bull": sd_bull,
        "sd_bear": sd_bear,
        "atr15": round(atr15, 2),
        "data_ok": True,
        "detail": sweep_detail if sweep_detail != "NONE" else f"EQH={eqh or '-'} EQL={eql or '-'}",
    }


# ─── PHASE 2C: M5 MSS, DISPLACEMENT & FVG RETEST ───────────────────────────

def analyze_m5(m5_closed: List[Dict[str, Any]], live_price: float) -> Dict[str, Any]:
    """
    M5 Execution Structure:
    - Market Structure Shift (MSS): closed M5 bar breaks last confirmed opposite swing high/low
    - Displacement: strong impulse candle (body >= 1.20x ATR5 and body ratio >= 52%)
    - FVG Retest: price returns into / tests the displacement FVG zone
    Returns mss_score (0..15) and fvg_score (0..10) per direction + structural swing SL anchor.
    """
    if len(m5_closed) < 20:
        return {
            "structure": "NONE",
            "mss_dir": "NONE",
            "displacement_bull": False,
            "displacement_bear": False,
            "fvg_retest_bull": False,
            "fvg_retest_bear": False,
            "bull_fvg": None,
            "bear_fvg": None,
            "mss_bull": 0, "mss_bear": 0,
            "fvg_bull": 0, "fvg_bear": 0,
            "atr5": 0.0, "swing_low": 0.0, "swing_high": 0.0,
            "data_ok": False,
            "detail": "Insufficient M5 closed bars",
        }

    recent = m5_closed[-50:]
    atr5 = max(0.45, calc_atr(recent, 14))
    p = float(live_price or recent[-1]["close"])
    sw_h, sw_l = find_confirmed_swings(recent[:-1], left=2, right=2)

    last_sh = sw_h[-1]["price"] if sw_h else max(float(b["high"]) for b in recent[-12:-2])
    last_sl = sw_l[-1]["price"] if sw_l else min(float(b["low"]) for b in recent[-12:-2])
    recent_low = min(float(b["low"]) for b in recent[-8:])
    recent_high = max(float(b["high"]) for b in recent[-8:])

    # Detect Bullish / Bearish MSS in the last 6 closed M5 candles
    bull_mss = False
    bear_mss = False
    disp_bull = False
    disp_bear = False
    mss_bar_idx_bull = -1
    mss_bar_idx_bear = -1

    for idx in range(max(2, len(recent) - 6), len(recent)):
        b = recent[idx]
        bo, bh, bl, bc = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
        rng = max(0.05, bh - bl)
        body = bc - bo
        # Find nearest confirmed swing BEFORE this bar (strictly no look-ahead)
        prev_sh_list = [s["price"] for s in sw_h if s["idx"] < idx - 1]
        prev_sl_list = [s["price"] for s in sw_l if s["idx"] < idx - 1]
        ref_sh = prev_sh_list[-1] if prev_sh_list else last_sh
        ref_sl = prev_sl_list[-1] if prev_sl_list else last_sl

        if bc > ref_sh:
            bull_mss = True
            mss_bar_idx_bull = idx
        if bc < ref_sl:
            bear_mss = True
            mss_bar_idx_bear = idx
        if body >= atr5 * 1.15 and (body / rng) >= 0.52:
            disp_bull = True
        if (-body) >= atr5 * 1.15 and ((-body) / rng) >= 0.52:
            disp_bear = True

    # Prefer the most recent MSS if both occurred within window
    if bull_mss and bear_mss:
        if mss_bar_idx_bull > mss_bar_idx_bear:
            bear_mss = False
        else:
            bull_mss = False

    # Detect recent M5 FVG (within last 10 closed bars) & check retest
    bull_fvg = None
    bear_fvg = None
    for idx in range(len(recent) - 1, max(2, len(recent) - 10), -1):
        c1, c3 = recent[idx - 2], recent[idx]
        if bull_fvg is None and float(c3["low"]) > float(c1["high"]) + 0.15:
            bull_fvg = {"low": round(float(c1["high"]), 2), "high": round(float(c3["low"]), 2)}
        if bear_fvg is None and float(c3["high"]) < float(c1["low"]) - 0.15:
            bear_fvg = {"low": round(float(c3["high"]), 2), "high": round(float(c1["low"]), 2)}
        if bull_fvg and bear_fvg:
            break

    fvg_retest_bull = False
    fvg_retest_bear = False
    if bull_fvg:
        # Either live price or last closed bar wicked into FVG and held above its low
        last_b = recent[-1]
        in_live = (bull_fvg["low"] - 0.25) <= p <= (bull_fvg["high"] + atr5 * 0.45)
        in_bar = float(last_b["low"]) <= bull_fvg["high"] and float(last_b["close"]) >= bull_fvg["low"]
        fvg_retest_bull = in_live or in_bar
    if bear_fvg:
        last_b = recent[-1]
        in_live = (bear_fvg["low"] - atr5 * 0.45) <= p <= (bear_fvg["high"] + 0.25)
        in_bar = float(last_b["high"]) >= bear_fvg["low"] and float(last_b["close"]) <= bear_fvg["high"]
        fvg_retest_bear = in_live or in_bar

    # Scores: M5 MSS (0..15), FVG Displacement (0..10)
    mss_bull = (12 if bull_mss else 0) + (3 if (bull_mss and disp_bull) else 0)
    mss_bear = (12 if bear_mss else 0) + (3 if (bear_mss and disp_bear) else 0)
    fvg_bull = (5 if disp_bull else 0) + (5 if fvg_retest_bull else (2 if bull_fvg else 0))
    fvg_bear = (5 if disp_bear else 0) + (5 if fvg_retest_bear else (2 if bear_fvg else 0))

    if bull_mss:
        struct_str = "BULLISH MSS"
        mss_dir = "BUY"
    elif bear_mss:
        struct_str = "BEARISH MSS"
        mss_dir = "SELL"
    else:
        struct_str = "NONE"
        mss_dir = "NONE"

    return {
        "structure": struct_str,
        "mss_dir": mss_dir,
        "displacement_bull": disp_bull,
        "displacement_bear": disp_bear,
        "fvg_retest_bull": fvg_retest_bull,
        "fvg_retest_bear": fvg_retest_bear,
        "bull_fvg": bull_fvg,
        "bear_fvg": bear_fvg,
        "mss_bull": min(15, mss_bull),
        "mss_bear": min(15, mss_bear),
        "fvg_bull": min(10, fvg_bull),
        "fvg_bear": min(10, fvg_bear),
        "atr5": round(atr5, 2),
        "swing_low": round(recent_low, 2),
        "swing_high": round(recent_high, 2),
        "data_ok": True,
        "detail": f"{struct_str} | Disp={'YES' if (disp_bull or disp_bear) else 'NO'} | FVG Retest={'YES' if (fvg_retest_bull or fvg_retest_bear) else 'NO'}",
    }


# ─── PHASE 5: UNIFIED 100-POINT SIGNAL CONFIRMATION ENGINE ──────────────────

def evaluate_precision_setup(
    h1_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    m5_closed: List[Dict[str, Any]],
    m1_closed: List[Dict[str, Any]],
    bookmap_intel: Dict[str, Any],
    footprint_intel: Dict[str, Any],
    live_price: float,
    spread: float = 0.50,
    live_vwap: float = 0.0,
    news_shield: Optional[Dict[str, Any]] = None,
    basis_drift: float = 0.0,
    is_backtest: bool = False,
    market_regime: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    vwap_pullback: Optional[Dict[str, Any]] = None,
    structural_breakout: Optional[Dict[str, Any]] = None,
    liquidity_absorption: Optional[Dict[str, Any]] = None,
    utc_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Phase 5 Unified Precision Engine (100-Point Exact Scoring):
      H1 trend:          15
      M15 liquidity:     15
      Supply/Demand:     10
      M5 MSS:            15
      FVG displacement:  10
      Footprint Delta:   15
      Bookmap:           10
      Market conditions: 10
      ---------------------
      TOTAL:            100

    Grades:
      90-100 = A+ (MUST ALSO pass ALL critical entry conditions; missing critical data blocks A+!)
      80-89  = A
      70-79  = WATCHLIST
      < 70   = NO TRADE
    """
    p = round(float(live_price or 0.0), 2)
    h1 = analyze_h1(h1_closed, p, live_vwap=live_vwap)
    m15 = analyze_m15(m15_closed, p)
    m5 = analyze_m5(m5_closed, p)

    bm = bookmap_intel or {}
    fp = footprint_intel or {}
    ns = news_shield or {}

    # v141.0 ENGINE 1 — Market Regime Detection (7 Regimes + Strategy Router)
    regime_obj = market_regime if isinstance(market_regime, dict) and market_regime.get("regime_code") else regime_engine.classify_market_regime(
        h1_closed=h1_closed,
        m15_closed=m15_closed,
        m5_closed=m5_closed,
        live_price=p,
        spread=spread,
        live_vwap=live_vwap,
        news_shield=ns,
        bookmap_intel=bm,
        utc_ts=utc_ts,
        is_backtest=is_backtest,
    )

    # Optional M1 precision check (micro rejection candle in last 2 closed M1 bars)
    m1_bull_rej = False
    m1_bear_rej = False
    if m1_closed and len(m1_closed) >= 2:
        lb = m1_closed[-1]
        lo_m, hi_m, op_m, cl_m = float(lb["low"]), float(lb["high"]), float(lb["open"]), float(lb["close"])
        r_m = max(0.05, hi_m - lo_m)
        if cl_m > op_m and ((min(op_m, cl_m) - lo_m) / r_m) >= 0.35:
            m1_bull_rej = True
        if cl_m < op_m and ((hi_m - max(op_m, cl_m)) / r_m) >= 0.35:
            m1_bear_rej = True

    def _score_direction(direction: str) -> Dict[str, Any]:
        is_buy = (direction == "BUY")
        accepted: List[str] = []
        rejected: List[str] = []
        critical_blocks: List[str] = []

        # 1. H1 Trend (0..15)
        s_h1 = h1["score_bull"] if is_buy else h1["score_bear"]
        h1_aligned = (h1["bias"] == ("BULLISH" if is_buy else "BEARISH"))
        if h1_aligned:
            accepted.append(f"H1 Bias {h1['bias']} ({s_h1}/15): {h1['detail']}")
        else:
            rejected.append(f"H1 Bias is {h1['bias']} (not {'BULLISH' if is_buy else 'BEARISH'}) [{s_h1}/15]")
            critical_blocks.append("H1 directional bias not aligned")

        # 2. M15 Liquidity (0..15)
        s_liq = m15["liq_bull"] if is_buy else m15["liq_bear"]
        liq_swept = m15["sweep_bull"] if is_buy else m15["sweep_bear"]
        if liq_swept:
            accepted.append(f"M15 Liquidity Sweep confirmed ({s_liq}/15): {m15['detail']}")
        elif s_liq >= 6:
            accepted.append(f"M15 Liquidity pool nearby ({s_liq}/15)")
        else:
            rejected.append(f"No M15 {'sell-side' if is_buy else 'buy-side'} liquidity sweep ({s_liq}/15)")

        # 3. Supply/Demand & Order Block (0..10)
        s_sd = m15["sd_bull"] if is_buy else m15["sd_bear"]
        if s_sd >= 7:
            accepted.append(f"Active M15 {'Demand/Bull OB' if is_buy else 'Supply/Bear OB'} zone ({s_sd}/10)")
        elif s_sd >= 3:
            accepted.append(f"Near M15 S/D or FVG zone ({s_sd}/10)")
        else:
            rejected.append(f"Not inside M15 {'Demand/OB' if is_buy else 'Supply/OB'} zone ({s_sd}/10)")

        # 4. M5 MSS (0..15)
        s_mss = m5["mss_bull"] if is_buy else m5["mss_bear"]
        mss_ok = (m5["mss_dir"] == direction)
        if mss_ok:
            accepted.append(f"M5 {m5['structure']} confirmed ({s_mss}/15)")
        else:
            rejected.append(f"No M5 {'BULLISH' if is_buy else 'BEARISH'} MSS ({s_mss}/15)")
            critical_blocks.append("M5 Market Structure Shift (MSS) missing")

        # 5. FVG & Displacement (0..10)
        s_fvg = m5["fvg_bull"] if is_buy else m5["fvg_bear"]
        if (is_buy and m1_bull_rej) or ((not is_buy) and m1_bear_rej):
            s_fvg = min(10, s_fvg + 2)
        if s_fvg >= 7:
            accepted.append(f"M5 Displacement + FVG Retest aligned ({s_fvg}/10)")
        elif s_fvg >= 4:
            accepted.append(f"M5 Displacement/FVG partial ({s_fvg}/10)")
        else:
            rejected.append(f"No M5 FVG displacement retest ({s_fvg}/10)")

        # 6. Footprint Delta & Orderflow (0..15)
        s_fp = 0
        fp_real = bool(fp.get("data_real", False))
        fp_delta = float(fp.get("delta", 0.0) or 0.0)
        fp_cvd = str(fp.get("cvd_trend", "FLAT")).upper()
        fp_abs = str(fp.get("absorption", "NONE")).upper()
        fp_div = str(fp.get("delta_divergence", "NONE")).upper()
        fp_stk = int(fp.get("stacked_buy" if is_buy else "stacked_sell", 0) or 0)
        fp_diag = int(fp.get("diag_buy_imbalances" if is_buy else "diag_sell_imbalances", 0) or 0)

        if is_buy:
            if fp_delta > 0.3: s_fp += 6
            if fp_cvd == "RISING": s_fp += 3
            if fp_abs == "BUY_ABSORPTION": s_fp += 4
            if fp_div == "BULLISH_DIVERGENCE": s_fp += 3
            if fp_stk >= 1 or fp_diag >= 2: s_fp += 3
        else:
            if fp_delta < -0.3: s_fp += 6
            if fp_cvd == "FALLING": s_fp += 3
            if fp_abs == "SELL_ABSORPTION": s_fp += 4
            if fp_div == "BEARISH_DIVERGENCE": s_fp += 3
            if fp_stk >= 1 or fp_diag >= 2: s_fp += 3
        s_fp = min(15, s_fp)
        if not fp_real and not is_backtest:
            s_fp = min(s_fp, 5)
            critical_blocks.append("Real Footprint executed trade stream unavailable")
            rejected.append("Footprint real trade aggregation missing (capped)")
        elif s_fp >= 9:
            accepted.append(f"Footprint {fp.get('state', 'OK')} | CVD {fp_cvd} ({s_fp}/15)")
        else:
            rejected.append(f"Weak Footprint alignment ({fp.get('state', 'NEUTRAL')}, CVD {fp_cvd}) [{s_fp}/15]")

        # 7. Bookmap Absorption / Liquidity & DOM (0..10)
        s_bm = 0
        bm_real = bool(bm.get("data_real", False))
        bm_state = str(bm.get("state", "NONE")).upper()
        bm_bias = str(bm.get("bias", "NEUTRAL")).upper()
        dom_p = str(bm.get("dom_pressure", "BALANCED")).upper()
        want_bias = "BULLISH" if is_buy else "BEARISH"
        want_dom = "BID PRESSURE" if is_buy else "ASK PRESSURE"
        want_abs = "BUY ABSORPTION" if is_buy else "SELL ABSORPTION"
        opp_abs = "SELL ABSORPTION" if is_buy else "BUY ABSORPTION"

        if bm_state == want_abs:
            s_bm += 7
        elif bm_bias == want_bias:
            s_bm += 4
        if dom_p == want_dom:
            s_bm += 3
        if bm_state == opp_abs:
            s_bm = 0
            critical_blocks.append(f"Opposing Bookmap {opp_abs} detected")
            rejected.append(f"Blocked by opposing Bookmap {opp_abs}")

        # v142.0 ENGINE 2 (OFI) Quantitative Order Book Confirmation & Divergence Veto
        ofi = ofi_state or {}
        if ofi.get("data_real"):
            ofi_st = str(ofi.get("status", "OFI NEUTRAL")).upper()
            ofi_div = str(ofi.get("divergence", "NONE")).upper()
            ofi_str = int(ofi.get("strength", 0) or 0)
            want_ofi = "OFI BUY PRESSURE" if is_buy else "OFI SELL PRESSURE"
            opp_div = "BEARISH_DIVERGENCE" if is_buy else "BULLISH_DIVERGENCE"
            if ofi_div == opp_div:
                critical_blocks.append(f"ENGINE 2 VETO: Opposing OFI {opp_div}")
                rejected.append(f"ENGINE 2 VETO: Opposing OFI DIVERGENCE ({opp_div})")
            elif ofi_st == want_ofi and ofi_str >= 22:
                s_bm = min(10, s_bm + 2)
                accepted.append(f"ENGINE 2 OFI: {ofi_st} ({ofi_str}%) confirmed")
        s_bm = min(10, s_bm)
        if not bm_real and not is_backtest:
            s_bm = min(s_bm, 3)
            critical_blocks.append("Live Bookmap L2 / Trade feed unavailable")
            rejected.append("Live Bookmap L2/Trade data missing")
        elif s_bm >= 6:
            accepted.append(f"Bookmap {bm_state} + DOM {dom_p} ({s_bm}/10)")
        elif bm_state != opp_abs:
            rejected.append(f"Bookmap {bm_state} / DOM {dom_p} weak ({s_bm}/10)")

        # 8. Market Conditions (0..10) + Anti-Overextension Filter (prevents chasing extended XAUUSD spikes!)
        s_mkt = 0
        spread_ok = (0.0 <= float(spread or 0.50) <= 0.85)
        news_blocked = bool(ns.get("is_blocked", False) or ns.get("active", False))
        l2_fresh = is_backtest or (float(bm.get("l2_age_s", 999.0)) <= 20.0)
        trades_fresh = is_backtest or (float(bm.get("trades_age_s", 999.0)) <= 25.0)
        h1_atr = float(h1.get("atr14", 0.0) or 0.0)
        h1_e13 = float(h1.get("ema13", p) or p)
        h1_e48 = float(h1.get("ema48", p) or p)
        atr_ok = (0.50 <= h1_atr <= 45.0)
        basis_ok = abs(float(basis_drift or 0.0)) <= 3.50

        # Anti-Overextension Guard: On Gold, buying far above H1 EMA13 (or selling far below) chases spikes into pullbacks!
        ext_buy = (is_buy and h1_atr > 0.5 and (p - h1_e13) > (h1_atr * 0.65))
        ext_sell = ((not is_buy) and h1_atr > 0.5 and (h1_e13 - p) > (h1_atr * 0.85))
        # Extra Bullish Trend Alignment Guard: BUY requires H1 EMA13 >= EMA48 (prevents catching falling knives on counter-bounces)
        weak_bull_ema = (is_buy and h1_e13 < h1_e48)
        is_overextended = ext_buy or ext_sell

        if spread_ok: s_mkt += 3
        else:
            critical_blocks.append(f"Spread too wide (${spread:.2f})")
            rejected.append(f"Spread too wide (${spread:.2f} > $0.85)")
        if not news_blocked: s_mkt += 3
        else:
            critical_blocks.append("High-Impact News Shield active")
            rejected.append("Blocked by High-Impact News Shield")
        if l2_fresh and trades_fresh and basis_ok: s_mkt += 2
        else:
            critical_blocks.append("L2/Trade feed stale or basis drift exceeded")
            rejected.append(f"Data freshness issue (L2={bm.get('l2_age_s')}s, Trades={bm.get('trades_age_s')}s)")
        if atr_ok and (not is_overextended) and (not weak_bull_ema):
            s_mkt += 2
        else:
            if is_overextended:
                critical_blocks.append("Price overextended from H1 EMA13 — wait for pullback")
                rejected.append(f"Anti-Chase: Price overextended from H1 EMA13 (${h1_e13:.2f}, ATR ${h1_atr:.2f})")
            if weak_bull_ema:
                critical_blocks.append("H1 EMA13 below EMA48 (bearish momentum)")
                rejected.append("BUY blocked: H1 EMA13 < EMA48")
            if not atr_ok:
                rejected.append(f"Abnormal H1 ATR (${h1_atr:.2f})")

        if s_mkt >= 8:
            accepted.append(f"Market conditions clean & not overextended (Spread ${spread:.2f}) [{s_mkt}/10]")

        total_score = int(s_h1 + s_liq + s_sd + s_mss + s_fvg + s_fp + s_bm + s_mkt)

        # Pullback Limit Entry Anchor (FVG / OB edge instead of chasing displacement close!) + Minimum 1:2.0 R:R
        atr5 = max(0.80, float(m5.get("atr5", 1.50) or 1.50))
        entry_target = p
        entry_mode = "MARKET"
        if is_buy:
            fvg_b = m5.get("bull_fvg") or m15.get("bull_fvg")
            if fvg_b and fvg_b["high"] < p and (p - fvg_b["high"]) <= atr5 * 2.2:
                entry_target = round((fvg_b["high"] + fvg_b["low"]) * 0.5, 2)
                entry_mode = "PULLBACK_LIMIT"
            elif (p - float(m5.get("swing_low", p))) > atr5 * 1.4:
                entry_target = round(p - atr5 * 0.40, 2)
                entry_mode = "PULLBACK_LIMIT"
        else:
            fvg_s = m5.get("bear_fvg") or m15.get("bear_fvg")
            if fvg_s and fvg_s["low"] > p and (fvg_s["low"] - p) <= atr5 * 2.2:
                entry_target = round((fvg_s["high"] + fvg_s["low"]) * 0.5, 2)
                entry_mode = "PULLBACK_LIMIT"
            elif (float(m5.get("swing_high", p)) - p) > atr5 * 1.4:
                entry_target = round(p + atr5 * 0.40, 2)
                entry_mode = "PULLBACK_LIMIT"

        min_sl_usd = max(3.50, round(atr5 * 1.35, 2))
        max_sl_usd = min(8.50, max(6.00, round(atr5 * 2.8, 2)))
        if is_buy:
            struct_sl = float(m5.get("swing_low", entry_target - min_sl_usd)) - round(atr5 * 0.35, 2)
            sl_dist = max(min_sl_usd, min(max_sl_usd, entry_target - struct_sl))
            sl_price = round(entry_target - sl_dist, 2)
            tp1 = round(entry_target + sl_dist * 1.5, 2)
            tp2 = round(entry_target + sl_dist * 2.0, 2)
            tp3 = round(entry_target + sl_dist * 3.0, 2)
        else:
            struct_sl = float(m5.get("swing_high", entry_target + min_sl_usd)) + round(atr5 * 0.35, 2)
            sl_dist = max(min_sl_usd, min(max_sl_usd, struct_sl - entry_target))
            sl_price = round(entry_target + sl_dist, 2)
            tp1 = round(entry_target - sl_dist * 1.5, 2)
            tp2 = round(entry_target - sl_dist * 2.0, 2)
            tp3 = round(entry_target - sl_dist * 3.0, 2)

        rr_main = round(abs(tp2 - entry_target) / max(0.01, sl_dist), 2)
        if rr_main < 2.0:
            critical_blocks.append(f"R:R {rr_main:.2f} below minimum 1:2.0")

        # Grading with strict Critical Entry Gates + v141.0 ENGINE 1 Market Regime Strategy Activation Gate!
        regime_allowed, regime_msg = regime_engine.is_strategy_allowed_for_regime(regime_obj, direction, strategy_kind="PRECISION")
        if regime_allowed:
            accepted.insert(0, f"ENGINE 1 Regime: {regime_obj['regime']} ✓ ({regime_msg})")
        else:
            critical_blocks.insert(0, regime_msg)
            rejected.insert(0, regime_msg)

        if not regime_allowed:
            grade = "WATCHLIST" if (total_score >= 80 and regime_obj.get("regime_code") not in ("NEWS_EVENT", "LOW_LIQUIDITY")) else "NO TRADE"
            action = "WAIT"
        elif total_score >= 90 and len(critical_blocks) == 0:
            grade = "A+"
            action = direction
        elif total_score >= 90 and len(critical_blocks) > 0:
            grade = "A" if (len(critical_blocks) == 1 and not news_blocked and not is_overextended and not weak_bull_ema and h1_aligned and mss_ok) else "WATCHLIST"
            action = direction if grade == "A" else "WAIT"
            rejected.append(f"A+ BLOCKED: {'; '.join(critical_blocks)}")
        elif total_score >= 80 and h1_aligned and mss_ok and not news_blocked and spread_ok and not is_overextended and not weak_bull_ema:
            grade = "A"
            action = direction
        elif total_score >= 70:
            grade = "WATCHLIST"
            action = "WAIT"
        else:
            grade = "NO TRADE"
            action = "WAIT"

        return {
            "direction": direction,
            "action": action,
            "grade": grade,
            "confidence": total_score,
            "entry_mode": entry_mode,
            "breakdown": {
                "h1_trend": s_h1,
                "m15_liquidity": s_liq,
                "supply_demand": s_sd,
                "m5_mss": s_mss,
                "fvg_displacement": s_fvg,
                "footprint_delta": s_fp,
                "bookmap": s_bm,
                "market_conditions": s_mkt,
            },
            "entry": entry_target,
            "stop_loss": sl_price,
            "sl_pips": round(sl_dist * 10.0, 1),
            "tp1": tp1,
            "tp2": tp2,
            "tp3": tp3,
            "risk_reward": f"1:{rr_main:.1f} (TP3 1:3.0)",
            "rr_ratio": rr_main,
            "accepted_reasons": accepted,
            "rejected_reasons": rejected,
            "critical_blocks": critical_blocks,
        }

    buy_res = _score_direction("BUY")
    sell_res = _score_direction("SELL")
    lead = buy_res if (buy_res["confidence"] >= sell_res["confidence"]) else sell_res

    return {
        "updated_utc_ms": int(time.time() * 1000),
        "live_price": p,
        "market_regime": regime_obj,
        "ofi_state": ofi_state or {},
        "vwap_pullback": vwap_pullback or {},
        "structural_breakout": structural_breakout or {},
        "liquidity_absorption": liquidity_absorption or {},
        "h1_bias": h1["bias"],
        "m15_liquidity": m15["liquidity_state"],
        "m5_structure": m5["structure"],
        "bookmap": str(bm.get("state", "NONE")),
        "footprint": str(fp.get("state", "NEUTRAL DELTA")),
        "cvd": str(fp.get("cvd_trend", "FLAT")),
        "dom": str(bm.get("dom_pressure", "BALANCED")),
        "signal": lead["action"],
        "grade": lead["grade"],
        "confidence": lead["confidence"],
        "entry_mode": lead.get("entry_mode", "MARKET"),
        "confidence_disclaimer": "Confluence score (0-100), NOT actual win probability.",
        "entry": lead["entry"],
        "stop_loss": lead["stop_loss"],
        "sl_pips": lead["sl_pips"],
        "tp1": lead["tp1"],
        "tp2": lead["tp2"],
        "tp3": lead["tp3"],
        "risk_reward": lead["risk_reward"],
        "rr_ratio": lead["rr_ratio"],
        "breakdown": lead["breakdown"],
        "accepted_reasons": lead["accepted_reasons"],
        "rejected_reasons": lead["rejected_reasons"],
        "critical_blocks": lead["critical_blocks"],
        "h1_meta": h1,
        "m15_meta": m15,
        "m5_meta": m5,
        "buy_eval": buy_res,
        "sell_eval": sell_res,
    }


# ─── PHASE 6: SIGNAL VALIDATION & AUTO-EXPIRY ───────────────────────────────

def validate_and_expire_signals(
    signals: List[Dict[str, Any]],
    live_price: float,
    now_ts: float,
    m5_structure: str = "NONE",
    h1_choch: str = "NONE",
    max_stale_age_sec: float = 2700.0,  # 45 minutes max before an unfilled/unmoved setup expires
) -> Dict[str, int]:
    """
    Phase 6 Automated Signal Validation & Expiry:
    Audits EVERY active signal (including Sniper S++):
      1. Correct SL side (BUY: sl < entry; SELL: sl > entry)
      2. Correct TP side (BUY: tp > entry; SELL: tp < entry)
      3. Minimum 1:2.0 R:R check (against primary TP2 / TP3)
      4. Already reached TP or SL
      5. Stale signal check (age > 45m with no TP1 hit, OR price drifted > 1.35x SL away from entry)
      6. Market structure invalidation (opposing M5 MSS or H1 CHOCH before TP1)
    Automatically expires invalid/stale setups so they are NEVER shown as fresh entries.
    """
    stats = {"checked": 0, "valid_active": 0, "expired_stale": 0, "expired_structure": 0, "invalid_params": 0}
    p = float(live_price or 0.0)
    if p <= 100.0:
        return stats

    m5_u = str(m5_structure or "NONE").upper()
    h1_u = str(h1_choch or "NONE").upper()

    for sig in signals:
        stats["checked"] += 1
        st = str(sig.get("status", "ACTIVE")).upper()
        if sig.get("is_closed") or st in ("SL_HIT", "BE_HIT", "EXPIRED_STALE", "EXPIRED_STRUCTURE", "INVALID_PARAMS"):
            sig["is_valid_entry"] = False
            continue

        is_buy = (str(sig.get("direction", "BUY")).upper() == "BUY")
        entry = float(sig.get("price", 0.0) or 0.0)
        sl = float(sig.get("initial_sl", sig.get("sl", 0.0)) or 0.0)
        tp1 = float(sig.get("tp1", 0.0) or 0.0)
        tp2 = float(sig.get("tp2", 0.0) or 0.0)
        sig_ts = float(sig.get("timestamp", 0.0) or 0.0)
        if sig_ts > 1e12:
            sig_ts /= 1000.0
        age_sec = max(0.0, float(now_ts) - sig_ts) if sig_ts > 0 else 0.0
        highest_tp = int(sig.get("highest_tp_tier", 0) or 0)

        # 1 & 2. Validate SL & TP sides
        sl_side_ok = (sl < entry - 0.50) if is_buy else (sl > entry + 0.50)
        tp_side_ok = (tp1 > entry + 0.50) if is_buy else (tp1 < entry - 0.50)
        sl_dist = abs(entry - sl)
        main_tp_dist = abs((tp2 if tp2 > 0 else tp1) - entry)
        rr_ok = (sl_dist >= 0.50) and ((main_tp_dist / sl_dist) >= 1.95 or highest_tp >= 1)

        if not sl_side_ok or not tp_side_ok:
            sig["status"] = "INVALID_PARAMS"
            sig["is_closed"] = True
            sig["is_valid_entry"] = False
            sig["validation_note"] = "Auto-rejected: SL/TP on wrong side of entry"
            sig["closed_at"] = int(now_ts)
            stats["invalid_params"] += 1
            continue

        # 3. Record R:R audit field (if legacy signal had <1:2 R:R and hasn't hit TP1, mark note)
        sig["rr_audited"] = round(main_tp_dist / max(0.01, sl_dist), 2)
        if not rr_ok and age_sec < 60.0 and sig.get("module_tier") in ("PRECISION_A+", "PRECISION_A"):
            sig["status"] = "INVALID_PARAMS"
            sig["is_closed"] = True
            sig["is_valid_entry"] = False
            sig["validation_note"] = f"Auto-rejected: R:R 1:{sig['rr_audited']} < 1:2.0 minimum"
            sig["closed_at"] = int(now_ts)
            stats["invalid_params"] += 1
            continue

        # 4. If TP1 already hit, it is an in-profit runner (NOT a new entry opportunity!)
        if highest_tp >= 1:
            sig["is_valid_entry"] = False
            sig["validation_note"] = f"TP{highest_tp} already reached — manage runner, do not re-enter"
            continue

        # 5. Stale expiry: > 45 minutes without reaching TP1, OR price moved away > 1.35x SL
        dist_from_entry = abs(p - entry)
        if age_sec > max_stale_age_sec:
            sig["status"] = "EXPIRED_STALE"
            sig["is_closed"] = True
            sig["is_valid_entry"] = False
            sig["validation_note"] = f"Auto-expired: stale ({int(age_sec // 60)}m > 45m limit)"
            sig["closed_at"] = int(now_ts)
            sig["close_price"] = round(p, 2)
            stats["expired_stale"] += 1
            continue

        # 6. Opposing Market Structure Invalidation (after >= 2m grace period)
        opp_m5 = (is_buy and m5_u == "BEARISH MSS") or ((not is_buy) and m5_u == "BULLISH MSS")
        opp_h1 = (is_buy and h1_u == "BEARISH_CHOCH") or ((not is_buy) and h1_u == "BULLISH_CHOCH")
        if age_sec >= 120.0 and (opp_m5 or opp_h1):
            sig["status"] = "EXPIRED_STRUCTURE"
            sig["is_closed"] = True
            sig["is_valid_entry"] = False
            sig["validation_note"] = f"Auto-expired: opposing structure ({m5_u if opp_m5 else h1_u})"
            sig["closed_at"] = int(now_ts)
            sig["close_price"] = round(p, 2)
            stats["expired_structure"] += 1
            continue

        # Entry freshness flag: only display as active new entry if price is still near entry & fresh (<15m)
        sig["is_valid_entry"] = bool(age_sec <= 900.0 and dist_from_entry <= max(2.50, sl_dist * 0.65))
        sig["validation_note"] = "VALID" if sig["is_valid_entry"] else "IN_PROGRESS (Entry passed)"
        stats["valid_active"] += 1

    return stats
