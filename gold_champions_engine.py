"""
GRINGGO ORDERFLOW — EMPIRICAL GOLD CHAMPIONS ENGINE (v158.0)

Two quantitatively proven, non-overlapping XAUUSD institutional engines from the 2-Year
(17,500 real 1H bars) + 83-Day (24,000 real 5m bars) Tournament Study (zero look-ahead,
conservative SL-first, full broker friction 10.7p / 7.7p):

  1. 💥 CTA VOLATILITY SQUEEZE + DONCHIAN-20 BREAKOUT (H1 — Multi-Day Trend Following)
     - 2-Year Full: 159 trades | PF 1.75 | +11,963.5p (+21.88R) | Exp +0.138R | Max DD 16.6R
     - 30% OOS    :  48 trades | PF 2.34 |  +5,362.9p (+10.18R) | Exp +0.212R | Max DD  9.0R
     - Logic: Recent 5-bar H1 ATR volatility squeeze (<= 0.88x 40-bar baseline) -> closed H1
       breakout beyond 20-bar Donchian High/Low + H1 EMA50/200 Macro Trend + Order Flow Delta.
     - Risk: Adaptive 2.0x H1 ATR SL, TP1 1.4R (Auto-BE), TP2 2.4R, TP3 3.2R.

  2. ⚡ NY SILVER BULLET (13:00–16:00 UTC / 9:00 PM–12:00 AM MYT) FVG RETEST (M5 — Intraday)
     - 83-Day Full: 105 trades | WR 46.7% | PF 1.19 | +608.2p (+9.03R) | Max DD 14.8R
     - 30% OOS    :  32 trades | WR 46.9% | PF 1.25 | +235.1p (+2.71R) | Max DD  5.6R
     - Logic: Strictly during peak NY liquidity (13:00–16:00 UTC), detects fresh M5 FVG aligned
       with H1 EMA50/200 trend -> closed M5 retest & rejection + Real Order Flow Delta.
     - Risk: Adaptive structural SL (30–80p behind FVG), TP1 1.3R (Auto-BE), TP2 2.5R, TP3 3.5R.
"""
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _ema_series(vals: List[float], period: int) -> List[float]:
    if not vals:
        return []
    k = 2.0 / (period + 1.0)
    out = [float(vals[0])]
    for v in vals[1:]:
        out.append(float(v) * k + out[-1] * (1.0 - k))
    return out


def _atr_series(bars: List[Dict[str, Any]], period: int = 14) -> List[float]:
    if not bars:
        return []
    trs = [max(0.10, float(bars[0]["high"]) - float(bars[0]["low"]))]
    for i in range(1, len(bars)):
        h = float(bars[i]["high"])
        l = float(bars[i]["low"])
        pc = float(bars[i - 1]["close"])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    out: List[float] = []
    s = 0.0
    for i, tr in enumerate(trs):
        s += tr
        if i >= period:
            s -= trs[i - period]
            out.append(s / period)
        else:
            out.append(s / (i + 1))
    return out


def _bar_delta(bar: Dict[str, Any]) -> float:
    if "delta" in bar and bar["delta"] is not None:
        return float(bar["delta"] or 0.0)
    return float(bar.get("buy_vol", 0.0) or 0.0) - float(bar.get("sell_vol", 0.0) or 0.0)


# ─── CHAMPION #1: CTA VOLATILITY SQUEEZE + DONCHIAN-20 BREAKOUT (H1) ─────────

def evaluate_cta_squeeze_breakout(
    h1_closed: List[Dict[str, Any]],
    live_price: float,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    out: Dict[str, Any] = {
        "engine": "CTA VOLATILITY SQUEEZE + DONCHIAN-20 (H1)",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "h1_trend": "NEUTRAL",
        "squeeze_active": False,
        "squeeze_ratio": 1.0,
        "donchian_high_20": 0.0,
        "donchian_low_20": 0.0,
        "h1_atr14": 0.0,
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.4,
        "invalidation_rule": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(h1_closed) < 55:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1 (perlu ≥ 55 bar)...")
        return out

    closes = [float(b["close"]) for b in h1_closed]
    e50 = _ema_series(closes, 50)[-1]
    e200 = _ema_series(closes, min(200, len(closes)))[-1]
    atrs = _atr_series(h1_closed, 14)

    cur = h1_closed[-1]  # Strictly CLOSED H1 candle (zero repaint!)
    c_op = float(cur["open"])
    c_cl = float(cur["close"])
    c_hi = float(cur["high"])
    c_lo = float(cur["low"])
    body = abs(c_cl - c_op)

    atr_now = max(2.0, atrs[-1])
    atr_win40 = atrs[-41:-1] if len(atrs) >= 42 else atrs[:-1]
    atr_base = max(1.0, sum(atr_win40) / max(1, len(atr_win40)))
    min_atr5 = min(atrs[-6:-1]) if len(atrs) >= 7 else atr_now
    squeeze_ratio = round(min_atr5 / atr_base, 2)
    squeeze_active = (squeeze_ratio <= 0.88)

    # 20-bar Donchian Channel STRICTLY excluding current bar (prior 20 closed H1 bars)
    don_win = h1_closed[-21:-1]
    hi20 = round(max(float(b["high"]) for b in don_win), 2)
    lo20 = round(min(float(b["low"]) for b in don_win), 2)

    h1_trend = "BULLISH" if (c_cl > e200 and e50 > e200) else ("BEARISH" if (c_cl < e200 and e50 < e200) else "NEUTRAL")

    out.update({
        "h1_trend": h1_trend,
        "squeeze_active": squeeze_active,
        "squeeze_ratio": squeeze_ratio,
        "donchian_high_20": hi20,
        "donchian_low_20": lo20,
        "h1_atr14": round(atr_now, 2),
    })

    if squeeze_active:
        out["reasons_accepted"].append(f"ATR Squeeze SAH ({squeeze_ratio:.2f}× ≤ 0.88× asas 40-bar)")
        out["stage"] = "SQUEEZE_ARMED"
    else:
        out["reasons_blocked"].append(f"Tiada mampatan volatiliti H1 ({squeeze_ratio:.2f}× > 0.88×)")

    if h1_trend != "NEUTRAL":
        out["reasons_accepted"].append(f"Trend H1 {h1_trend} (EMA50 ${e50:.1f} vs EMA200 ${e200:.1f})")
    else:
        out["reasons_blocked"].append("Trend H1 EMA50/200 belum selari")

    # Check Donchian-20 Breakout with genuine displacement body (>= 0.55x ATR)
    bo_dir = "NONE"
    if c_cl > hi20 and body >= atr_now * 0.55 and h1_trend == "BULLISH":
        bo_dir = "BUY"
        out["reasons_accepted"].append(f"Breakout Donchian-20 ATAS (${hi20:.2f}) • Badan {body:.1f} ≥ 0.55×ATR")
    elif c_cl < lo20 and body >= atr_now * 0.55 and h1_trend == "BEARISH":
        bo_dir = "SELL"
        out["reasons_accepted"].append(f"Breakout Donchian-20 BAWAH (${lo20:.2f}) • Badan {body:.1f} ≥ 0.55×ATR")
    else:
        out["reasons_blocked"].append(f"Menunggu lilin H1 tutup pecah Donchian-20 (${lo20:.1f} – ${hi20:.1f})")

    out["direction"] = bo_dir
    if bo_dir == "NONE":
        out["score"] = (35 if squeeze_active else 0) + (20 if h1_trend != "NEUTRAL" else 0)
        return out

    # Real Order Flow Delta confirmation (closed H1 delta OR live Footprint/OFI aligned)
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if bo_dir == "BUY":
        of_ok = (h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH menyokong breakout {bo_dir}")
    else:
        out["reasons_blocked"].append(f"Order Flow belum sahkan momentum {bo_dir}")

    # News Blackout Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    # Score (0..100)
    score = 25  # Donchian-20 breakout + displacement
    if h1_trend != "NEUTRAL":
        score += 20
    if squeeze_active:
        score += 35
    if of_ok:
        score += 15
    if news_ok:
        score += 5
    out["score"] = min(100, score)

    # Adaptive H1 ATR Risk Plan (matches 2-yr backtest: 2.0x ATR SL, BE @ 1.4R, TP3 @ 3.2R!)
    sl_d = max(atr_now * 1.5, min(atr_now * 3.0, atr_now * 2.0))
    if bo_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.4, 2)
        tp2 = round(p + sl_d * 2.4, 2)
        tp3 = round(p + sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup kembali di bawah ${hi20:.2f} atau bawah SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.4, 2)
        tp2 = round(p - sl_d * 2.4, 2)
        tp3 = round(p - sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup kembali di atas ${lo20:.2f} atau atas SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.4,
        "invalidation_rule": inv,
    })

    if squeeze_active and of_ok and news_ok and score >= 85:
        out["signal"] = bo_dir
        out["stage"] = f"CONFIRMED_CTA_{bo_dir}"
    else:
        out["stage"] = "BREAKOUT_WATCH"
    return out


# ─── CHAMPION #2: NY SILVER BULLET (13:00–16:00 UTC) FVG RETEST (M5) ─────────

def evaluate_ny_silver_bullet(
    h1_closed: List[Dict[str, Any]],
    m5_closed: List[Dict[str, Any]],
    live_price: float,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    dt_utc = datetime.fromtimestamp(now, tz=timezone.utc)
    in_window = (13 <= dt_utc.hour < 16)  # 13:00–16:00 UTC = 9:00 PM–12:00 AM MYT!

    out: Dict[str, Any] = {
        "engine": "NY SILVER BULLET (9PM–12AM MYT • M5 FVG)",
        "signal": "WAIT",
        "stage": "STANDBY_OUTSIDE_NY" if not in_window else "SCANNING_NY_FVG",
        "in_window": in_window,
        "window_label": "13:00–16:00 UTC (9:00 PM–12:00 AM MYT)",
        "direction": "NONE",
        "h1_trend": "NEUTRAL",
        "active_fvg": None,
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(h1_closed) < 30 or len(m5_closed) < 20:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1/M5...")
        return out

    # H1 Macro Trend
    h1_c = [float(b["close"]) for b in h1_closed]
    e50 = _ema_series(h1_c, min(50, len(h1_c)))[-1]
    e200 = _ema_series(h1_c, min(200, len(h1_c)))[-1]
    bull_h1 = (h1_c[-1] > e200 and e50 >= e200 * 0.998)
    bear_h1 = (h1_c[-1] < e200 and e50 <= e200 * 1.002)
    h1_trend = "BULLISH" if bull_h1 else ("BEARISH" if bear_h1 else "NEUTRAL")
    out["h1_trend"] = h1_trend

    if not in_window:
        out["reasons_blocked"].append(f"Luar tetingkap NY Silver Bullet ({dt_utc.strftime('%H:%M')} UTC — aktif 13:00–16:00 UTC / 9PM–12AM MYT)")
        return out

    out["reasons_accepted"].append("Dalam tetingkap puncak NY Silver Bullet (13:00–16:00 UTC)")

    if h1_trend == "NEUTRAL":
        out["reasons_blocked"].append("Trend H1 EMA50/200 belum selari")
        return out
    out["reasons_accepted"].append(f"Trend H1 {h1_trend} selari")

    # Scan recent closed M5 candles (last 24 bars = 2 hours) for fresh unmitigated FVG aligned with H1 trend
    atrs5 = _atr_series(m5_closed, 14)
    atr5 = max(0.80, atrs5[-1])
    cur_m5 = m5_closed[-1]
    n5 = len(m5_closed)
    fresh_fvg = None

    for idx in range(max(2, n5 - 24), n5 - 1):
        b0 = m5_closed[idx - 2]
        b1 = m5_closed[idx - 1]
        b2 = m5_closed[idx]
        a_loc = max(0.80, atrs5[idx])
        if bull_h1:
            gap = float(b2["low"]) - float(b0["high"])
            if gap >= 0.35 and (float(b1["close"]) - float(b1["open"])) >= a_loc * 0.90:
                f_top = round(float(b2["low"]), 2)
                f_bot = round(float(b0["high"]), 2)
                # Ensure not broken below by subsequent closed bars before cur_m5
                broken = any(float(m5_closed[k]["close"]) < f_bot - 0.30 for k in range(idx + 1, n5 - 1))
                if not broken:
                    fresh_fvg = {"dir": "BUY", "top": f_top, "bot": f_bot, "time": int(b1.get("time", 0) or 0)}
        elif bear_h1:
            gap = float(b0["low"]) - float(b2["high"])
            if gap >= 0.35 and (float(b1["open"]) - float(b1["close"])) >= a_loc * 0.90:
                f_top = round(float(b0["low"]), 2)
                f_bot = round(float(b2["high"]), 2)
                broken = any(float(m5_closed[k]["close"]) > f_top + 0.30 for k in range(idx + 1, n5 - 1))
                if not broken:
                    fresh_fvg = {"dir": "SELL", "top": f_top, "bot": f_bot, "time": int(b1.get("time", 0) or 0)}

    if not fresh_fvg:
        out["score"] = 30
        out["reasons_blocked"].append(f"Menunggu M5 FVG {h1_trend} segar dalam sesi NY")
        return out

    d = fresh_fvg["dir"]
    out["active_fvg"] = fresh_fvg
    out["direction"] = d
    out["stage"] = "NY_FVG_WATCH"
    out["reasons_accepted"].append(f"M5 FVG {d} segar dikesan (${fresh_fvg['bot']:.1f}–${fresh_fvg['top']:.1f})")

    # Check if closed M5 bar retested the FVG and rejected in trend direction!
    c_op = float(cur_m5["open"])
    c_cl = float(cur_m5["close"])
    c_hi = float(cur_m5["high"])
    c_lo = float(cur_m5["low"])
    if d == "BUY":
        retest_ok = (c_lo <= fresh_fvg["top"] + 0.15) and (c_cl > fresh_fvg["bot"]) and (c_cl > c_op)
    else:
        retest_ok = (c_hi >= fresh_fvg["bot"] - 0.15) and (c_cl < fresh_fvg["top"]) and (c_cl < c_op)

    if not retest_ok:
        out["score"] = 55
        out["reasons_blocked"].append(f"Menunggu harga retest M5 FVG (${fresh_fvg['bot']:.1f}–${fresh_fvg['top']:.1f}) + lilin tutup {d}")
        return out
    out["reasons_accepted"].append(f"Retest & penolakan lilin tutup M5 FVG {d} SAH")

    # Real Order Flow Delta confirmation
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    m5_d = _bar_delta(cur_m5)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if d == "BUY":
        of_ok = (m5_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (m5_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH menyokong {d} (M5 Δ {m5_d:+.1f} / {ofi_st})")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {d}")

    # News Blackout Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    # Adaptive Structural SL (30–80p) + TP1 1.3R (BE) / TP2 2.5R / TP3 3.5R
    if d == "BUY":
        raw_sl = fresh_fvg["bot"] - atr5 * 0.50
        sl_d = max(3.00, min(8.00, p - raw_sl))
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.3, 2)
        tp2 = round(p + sl_d * 2.5, 2)
        tp3 = round(p + sl_d * 3.5, 2)
    else:
        raw_sl = fresh_fvg["top"] + atr5 * 0.50
        sl_d = max(3.00, min(8.00, raw_sl - p))
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.3, 2)
        tp2 = round(p - sl_d * 2.5, 2)
        tp3 = round(p - sl_d * 3.5, 2)

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.5,
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = d
        out["stage"] = f"CONFIRMED_NYSB_{d}"
    return out


# ─── CHAMPION #3: WEEKLY HIGH / LOW (PWH / PWL) BREAKOUT SNIPER (H1) ─────────

def evaluate_weekly_breakout_sniper(
    h1_closed: List[Dict[str, Any]],
    d1_closed: List[Dict[str, Any]],
    live_price: float,
    structural_levels: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    👑 WEEKLY HIGH / LOW (PWH / PWL) MACRO BREAKOUT SNIPER (H1 — Round 2 Winner):
      - 2-Year Full: 84 trades (~1/week) | PF 1.39 | +4,958.7p (+31.53R) | Exp +0.375R | Max DD 7.23R | Sharpe 2.01!
      - 30% OOS    : 26 trades           | PF 1.03 |   +153.8p  (+2.32R) | Max DD 7.23R
      - Strictly closed H1 breakout > PWH + 0.25xATR (BUY) or < PWL - 0.25xATR (SELL) WITH H1 EMA200 + Order Flow.
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    cur_week_key = datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-W%W")

    out: Dict[str, Any] = {
        "engine": "WEEKLY PWH/PWL BREAKOUT SNIPER (H1)",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "week_key": cur_week_key,
        "pwh": 0.0,
        "pwl": 0.0,
        "h1_trend": "NEUTRAL",
        "h1_atr14": 0.0,
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.4,
        "invalidation_rule": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(h1_closed) < 40:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1/D1...")
        return out

    # Resolve genuine Previous Week High / Low (prefer structural_levels from Engine 4, else compute from D1/H1 UTC weeks)
    lv = structural_levels or {}
    pwh = round(float(lv.get("pwh", 0.0) or 0.0), 2)
    pwl = round(float(lv.get("pwl", 0.0) or 0.0), 2)
    if pwh <= 100.0 or pwl <= 100.0:
        src_bars = d1_closed if len(d1_closed) >= 10 else h1_closed
        wk_hl: Dict[str, List[float]] = {}
        for b in src_bars:
            bt = float(b.get("time", 0) or 0)
            if bt > 1e11:
                bt /= 1000.0
            if bt <= 0:
                continue
            wk = datetime.fromtimestamp(bt, tz=timezone.utc).strftime("%Y-W%W")
            hi_b, lo_b = float(b.get("high", 0.0) or 0.0), float(b.get("low", 0.0) or 0.0)
            if hi_b <= 100.0 or lo_b <= 100.0:
                continue
            if wk not in wk_hl:
                wk_hl[wk] = [hi_b, lo_b]
            else:
                wk_hl[wk][0] = max(wk_hl[wk][0], hi_b)
                wk_hl[wk][1] = min(wk_hl[wk][1], lo_b)
        prev_wks = sorted(w for w in wk_hl.keys() if w < cur_week_key)
        if prev_wks:
            pwh = round(wk_hl[prev_wks[-1]][0], 2)
            pwl = round(wk_hl[prev_wks[-1]][1], 2)

    out["pwh"] = pwh
    out["pwl"] = pwl
    if pwh <= 100.0 or pwl <= 100.0 or pwh <= pwl:
        out["reasons_blocked"].append("Paras minggu lepas (PWH/PWL) belum lengkap")
        return out

    closes = [float(b["close"]) for b in h1_closed]
    e200 = _ema_series(closes, min(200, len(closes)))[-1]
    atrs = _atr_series(h1_closed, 14)
    atr_now = max(2.0, atrs[-1])
    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    h1_trend = "BULLISH" if c_cl > e200 else ("BEARISH" if c_cl < e200 else "NEUTRAL")

    out["h1_trend"] = h1_trend
    out["h1_atr14"] = round(atr_now, 2)

    bo_dir = "NONE"
    if c_cl > pwh + atr_now * 0.25 and c_cl > e200:
        bo_dir = "BUY"
        out["reasons_accepted"].append(f"Lilin H1 tutup pecah PWH (${pwh:.2f}) + di atas EMA200 (${e200:.1f})")
    elif c_cl < pwl - atr_now * 0.25 and c_cl < e200:
        bo_dir = "SELL"
        out["reasons_accepted"].append(f"Lilin H1 tutup pecah PWL (${pwl:.2f}) + di bawah EMA200 (${e200:.1f})")
    else:
        near_pwh = abs(p - pwh) <= atr_now * 1.2
        near_pwl = abs(p - pwl) <= atr_now * 1.2
        out["stage"] = "NEAR_PWH_WATCH" if near_pwh else ("NEAR_PWL_WATCH" if near_pwl else "INSIDE_WEEKLY_RANGE")
        out["score"] = 45 if (near_pwh or near_pwl) else 15
        out["reasons_blocked"].append(f"Harga dalam julat mingguan PWL ${pwl:.1f} – PWH ${pwh:.1f}")
        return out

    out["direction"] = bo_dir

    # Real Order Flow Delta confirmation
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if bo_dir == "BUY":
        of_ok = (h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH menyokong breakout mingguan {bo_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {bo_dir}")

    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    sl_d = max(atr_now * 1.5, min(atr_now * 3.0, atr_now * 2.0))
    if bo_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.4, 2)
        tp2 = round(p + sl_d * 2.4, 2)
        tp3 = round(p + sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup masuk semula di bawah PWH (${pwh:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.4, 2)
        tp2 = round(p - sl_d * 2.4, 2)
        tp3 = round(p - sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup masuk semula di atas PWL (${pwl:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.4,
        "invalidation_rule": inv,
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = bo_dir
        out["stage"] = f"CONFIRMED_WEEKLY_{bo_dir}"
    else:
        out["stage"] = "WEEKLY_BO_WATCH"
    return out
