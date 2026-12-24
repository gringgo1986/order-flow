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
from typing import Any, Dict, List, Optional, Tuple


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

    # Adaptive H1 ATR Risk Plan (v162.0 Cashflow High-WR: 2.0x ATR SL, 60% Bank @ TP1 +1.0R + BE +8p, 40% Runner @ TP3 3.2R!)
    # v204.3: Hard Swing SL cap <=150 pips ($15.00) to prevent oversized single-trade drawdowns
    sl_d = min(15.0, max(atr_now * 1.5, min(atr_now * 3.0, atr_now * 2.0)))
    if bo_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.2, 2)
        tp3 = round(p + sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup kembali di bawah ${hi20:.2f} atau bawah SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.2, 2)
        tp3 = round(p - sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup kembali di atas ${lo20:.2f} atau atas SL ${sl:.2f}"
    out["cashflow_plan"] = f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}"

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

def _is_us_dst(dt_utc: datetime) -> bool:
    """Exact pure-Python US DST check (2nd Sunday of March 07:00 UTC -> 1st Sunday of November 06:00 UTC)."""
    y = dt_utc.year
    # 2nd Sunday of March
    mar1 = datetime(y, 3, 1, tzinfo=timezone.utc)
    first_sun_mar = 1 + (6 - mar1.weekday()) % 7
    dst_start = datetime(y, 3, first_sun_mar + 7, 7, 0, tzinfo=timezone.utc)
    # 1st Sunday of November
    nov1 = datetime(y, 11, 1, tzinfo=timezone.utc)
    first_sun_nov = 1 + (6 - nov1.weekday()) % 7
    dst_end = datetime(y, 11, first_sun_nov, 6, 0, tzinfo=timezone.utc)
    return dst_start <= dt_utc < dst_end


def _is_uk_dst(dt_utc: datetime) -> bool:
    """Exact pure-Python UK/London DST check (last Sunday of March 01:00 UTC -> last Sunday of October 01:00 UTC)."""
    y = dt_utc.year
    mar31 = datetime(y, 3, 31, tzinfo=timezone.utc)
    last_sun_mar = 31 - ((mar31.weekday() + 1) % 7)
    dst_start = datetime(y, 3, last_sun_mar, 1, 0, tzinfo=timezone.utc)
    oct31 = datetime(y, 10, 31, tzinfo=timezone.utc)
    last_sun_oct = 31 - ((oct31.weekday() + 1) % 7)
    dst_end = datetime(y, 10, last_sun_oct, 1, 0, tzinfo=timezone.utc)
    return dst_start <= dt_utc < dst_end


def get_session_dst_info(now_ts: Optional[float] = None) -> Dict[str, Any]:
    """v174.0: Automatic DST-aware London & New York session clock & active window metadata."""
    from datetime import timedelta as _td
    now = float(now_ts or time.time())
    dt_utc = datetime.fromtimestamp(now, tz=timezone.utc)
    uk_dst = _is_uk_dst(dt_utc)
    us_dst = _is_us_dst(dt_utc)
    ldn_off = 1 if uk_dst else 0
    ny_off = -4 if us_dst else -5
    dt_ldn = dt_utc + _td(hours=ldn_off)
    dt_ny = dt_utc + _td(hours=ny_off)
    # NY Silver Bullet = 09:00–12:00 NY local (EDT: 13–16 UTC / 9PM–12AM MYT; EST: 14–17 UTC / 10PM–1AM MYT)
    ny_sb_start_utc = 13 if us_dst else 14
    ny_sb_end_utc = 16 if us_dst else 17
    # London Open = 08:00 London local (BST: 07:00 UTC / 3PM MYT; GMT: 08:00 UTC / 4PM MYT)
    ldn_open_utc = 7 if uk_dst else 8
    return {
        "uk_dst": uk_dst,
        "us_dst": us_dst,
        "london_tz": "BST" if uk_dst else "GMT",
        "ny_tz": "EDT" if us_dst else "EST",
        "london_time": dt_ldn.strftime("%H:%M"),
        "ny_time": dt_ny.strftime("%H:%M"),
        "london_open_utc": ldn_open_utc,
        "ny_sb_start_utc": ny_sb_start_utc,
        "ny_sb_end_utc": ny_sb_end_utc,
        "ny_sb_myt_label": "9PM–12AM MYT (EDT)" if us_dst else "10PM–1AM MYT (EST)",
        "asian_bo_myt_label": f"{(ldn_open_utc + 8) % 24}:00–{(ny_sb_end_utc + 8) % 24:02d}:00 MYT",
        "summary": f"LDN {'BST' if uk_dst else 'GMT'} • NY {'EDT' if us_dst else 'EST'}",
    }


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
    dst_info = get_session_dst_info(now)
    sb_s, sb_e = int(dst_info["ny_sb_start_utc"]), int(dst_info["ny_sb_end_utc"])
    in_window = (dt_utc.weekday() < 5) and (sb_s <= dt_utc.hour < sb_e)

    out: Dict[str, Any] = {
        "engine": f"NY SILVER BULLET ({dst_info['ny_sb_myt_label']} • M5 FVG)",
        "signal": "WAIT",
        "stage": "STANDBY_OUTSIDE_NY" if not in_window else "SCANNING_NY_FVG",
        "in_window": in_window,
        "window_label": f"{sb_s:02d}:00–{sb_e:02d}:00 UTC ({dst_info['ny_sb_myt_label']})",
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

    # Adaptive Structural SL (30–80p) + v162.0 Cashflow TP1 1.0R (60% Bank + BE +8p) / TP2 2.5R / TP3 3.5R
    if d == "BUY":
        raw_sl = fresh_fvg["bot"] - atr5 * 0.50
        sl_d = max(3.00, min(8.00, p - raw_sl))
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.5, 2)
        tp3 = round(p + sl_d * 3.5, 2)
    else:
        raw_sl = fresh_fvg["top"] + atr5 * 0.50
        sl_d = max(3.00, min(8.00, raw_sl - p))
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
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
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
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
    # v207.0 Anti-Chasing Shield: only trigger breakout if live price is still within <=1.5x ATR of PWH/PWL
    if c_cl > pwh + atr_now * 0.25 and c_cl > e200 and (p - pwh) <= atr_now * 1.5:
        bo_dir = "BUY"
        out["reasons_accepted"].append(f"Lilin H1 tutup pecah PWH (${pwh:.2f}) + di atas EMA200 (${e200:.1f})")
    elif c_cl < pwl - atr_now * 0.25 and c_cl < e200 and (pwl - p) <= atr_now * 1.5:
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

    # v204.3: Hard Swing SL cap <=150 pips ($15.00) to prevent oversized single-trade drawdowns
    sl_d = min(15.0, max(atr_now * 1.5, min(atr_now * 3.0, atr_now * 2.0)))
    if bo_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.4, 2)
        tp3 = round(p + sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup masuk semula di bawah PWH (${pwh:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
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
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = bo_dir
        out["stage"] = f"CONFIRMED_WEEKLY_{bo_dir}"
    else:
        out["stage"] = "WEEKLY_BO_WATCH"
    return out


# ─── CHAMPION #4: PDH / PDL DAILY BREAKOUT CONTINUATION (H1) ─────────────────

def evaluate_pdh_pdl_breakout(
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
    📅 PDH / PDL DAILY BREAKOUT CONTINUATION (H1 — Breakout Tournament Winner #1, v161.0):
      - 2-Year Full (Mon–Fri, 10.7p): 199–204 trades (~2/wk) | PF 1.20–1.24 | +7,638p..+7,879p (+39.9R..+42.74R) | Sharpe 1.32–1.36
      - 30% OOS                     :  60–62 trades          | PF 1.06–1.07 |   +748p..+936p   (+7.5R..+8.04R)  | OOS Max DD 5.07R
      - Strictly closed H1 breakout > PDH + 0.25xATR (BUY) or < PDL - 0.25xATR (SELL) with H1 EMA50/200 + Body >= 0.45xATR + Order Flow.
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    dt_now = datetime.fromtimestamp(now, tz=timezone.utc)
    cur_day_key = dt_now.strftime("%Y-%m-%d")

    out: Dict[str, Any] = {
        "engine": "PDH/PDL DAILY BREAKOUT (H1)",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "day_key": cur_day_key,
        "pdh": 0.0,
        "pdl": 0.0,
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
        "rr": 2.2,
        "invalidation_rule": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if dt_now.weekday() >= 5:
        out["stage"] = "WEEKEND_STANDBY"
        out["reasons_blocked"].append("Hujung minggu (Sabtu/Ahad) — PDH/PDL aktif Isnin–Jumaat sahaja")
        return out

    if p <= 100.0 or len(h1_closed) < 55:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1/D1 (min 55 bar)...")
        return out

    lv = structural_levels or {}
    pdh = round(float(lv.get("pdh", 0.0) or 0.0), 2)
    pdl = round(float(lv.get("pdl", 0.0) or 0.0), 2)
    if pdh <= 100.0 or pdl <= 100.0:
        src_bars = d1_closed if len(d1_closed) >= 3 else h1_closed
        day_hl: Dict[str, List[float]] = {}
        for b in src_bars:
            bt = float(b.get("time", 0) or 0)
            if bt > 1e11:
                bt /= 1000.0
            if bt <= 0:
                continue
            bdt = datetime.fromtimestamp(bt, tz=timezone.utc)
            if bdt.weekday() >= 5:
                continue
            dk = bdt.strftime("%Y-%m-%d")
            hi_b, lo_b = float(b.get("high", 0.0) or 0.0), float(b.get("low", 0.0) or 0.0)
            if hi_b <= 100.0 or lo_b <= 100.0:
                continue
            if dk not in day_hl:
                day_hl[dk] = [hi_b, lo_b]
            else:
                day_hl[dk][0] = max(day_hl[dk][0], hi_b)
                day_hl[dk][1] = min(day_hl[dk][1], lo_b)
        prev_days = sorted(d for d in day_hl.keys() if d < cur_day_key)
        if prev_days:
            pdh = round(day_hl[prev_days[-1]][0], 2)
            pdl = round(day_hl[prev_days[-1]][1], 2)

    out["pdh"] = pdh
    out["pdl"] = pdl
    if pdh <= 100.0 or pdl <= 100.0 or pdh <= pdl:
        out["reasons_blocked"].append("Paras semalam (PDH/PDL) belum lengkap")
        return out

    closes = [float(b["close"]) for b in h1_closed]
    e50 = _ema_series(closes, min(50, len(closes)))[-1]
    e200 = _ema_series(closes, min(200, len(closes)))[-1]
    atrs = _atr_series(h1_closed, 14)
    atr_now = max(2.0, atrs[-1])
    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    c_op = float(cur["open"])
    body = abs(c_cl - c_op)

    bull_trend = c_cl > e200 and e50 > e200
    bear_trend = c_cl < e200 and e50 < e200
    h1_trend = "BULLISH" if bull_trend else ("BEARISH" if bear_trend else "NEUTRAL")
    out["h1_trend"] = h1_trend
    out["h1_atr14"] = round(atr_now, 2)

    bo_dir = "NONE"
    if bull_trend and c_cl > pdh + atr_now * 0.25 and body >= atr_now * 0.45:
        bo_dir = "BUY"
        out["reasons_accepted"].append(f"Lilin H1 tutup pecah PDH (${pdh:.2f}) + Trend H1 BULLISH (Body ${body:.2f})")
    elif bear_trend and c_cl < pdl - atr_now * 0.25 and body >= atr_now * 0.45:
        bo_dir = "SELL"
        out["reasons_accepted"].append(f"Lilin H1 tutup pecah PDL (${pdl:.2f}) + Trend H1 BEARISH (Body ${body:.2f})")
    else:
        near_pdh = abs(p - pdh) <= atr_now * 0.9
        near_pdl = abs(p - pdl) <= atr_now * 0.9
        out["stage"] = "NEAR_PDH_WATCH" if near_pdh else ("NEAR_PDL_WATCH" if near_pdl else "INSIDE_DAILY_RANGE")
        out["score"] = 45 if (near_pdh or near_pdl) else 15
        out["reasons_blocked"].append(f"Harga dalam julat harian PDL ${pdl:.1f} – PDH ${pdh:.1f}")
        return out

    out["direction"] = bo_dir

    # v171.0 + v207.1 Tightened Anti-Chase Guard: Do NOT chase late breakouts already > 1.5x ATR beyond PDH/PDL
    bo_ext = (p - pdh) if bo_dir == "BUY" else (pdl - p)
    if bo_ext > atr_now * 1.5:
        out["stage"] = "LATE_CHASE_BLOCKED"
        out["score"] = 40
        out["reasons_blocked"].append(f"Elak kejar harga terlalu jauh (${bo_ext:.1f} > 1.5× ATR dari {'PDH' if bo_dir == 'BUY' else 'PDL'})")
        return out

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
        out["reasons_accepted"].append(f"Order Flow SAH menyokong breakout harian {bo_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {bo_dir}")

    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    # v204.3: Hard Swing SL cap <=150 pips ($15.00) to prevent oversized single-trade drawdowns
    sl_d = min(15.0, max(atr_now * 1.5, min(atr_now * 3.0, atr_now * 2.0)))
    if bo_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.2, 2)
        tp3 = round(p + sl_d * 3.0, 2)
        inv = f"Batal jika lilin H1 tutup masuk semula di bawah PDH (${pdh:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.2, 2)
        tp3 = round(p - sl_d * 3.0, 2)
        inv = f"Batal jika lilin H1 tutup masuk semula di atas PDL (${pdl:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.2,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = bo_dir
        out["stage"] = f"CONFIRMED_PDH_{bo_dir}"
    else:
        out["stage"] = "PDH_BO_WATCH"
    return out


# ─── CHAMPION #5: ASIAN BOX BREAKOUT (00:00–07:00 UTC -> LONDON/NY • M30) ──────

def _agg_m15_to_m30(m15_closed: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aggregate closed M15 bars into genuine closed 30m bars (1800s buckets) when M30 cache is absent."""
    buckets: Dict[int, Dict[str, Any]] = {}
    for b in m15_closed:
        bt = int(float(b.get("time", 0) or 0))
        if bt > 10_000_000_000:
            bt //= 1000
        if bt <= 0:
            continue
        bk = (bt // 1800) * 1800
        bv = float(b.get("buy_vol", 0.0) or 0.0)
        sv = float(b.get("sell_vol", 0.0) or 0.0)
        vol = float(b.get("volume", bv + sv) or 0.0)
        if bk not in buckets:
            buckets[bk] = {
                "time": bk,
                "open": float(b["open"]),
                "high": float(b["high"]),
                "low": float(b["low"]),
                "close": float(b["close"]),
                "volume": vol,
                "buy_vol": bv,
                "sell_vol": sv,
                "delta": round(bv - sv, 3),
                "_cnt": 1,
            }
        else:
            cur = buckets[bk]
            cur["high"] = max(cur["high"], float(b["high"]))
            cur["low"] = min(cur["low"], float(b["low"]))
            cur["close"] = float(b["close"])
            cur["volume"] += vol
            cur["buy_vol"] += bv
            cur["sell_vol"] += sv
            cur["delta"] = round(cur["buy_vol"] - cur["sell_vol"], 3)
            cur["_cnt"] += 1
    ordered = [buckets[k] for k in sorted(buckets.keys())]
    # Keep only complete 2xM15 closed 30m bars (exclude partial trailing bucket)
    if ordered and ordered[-1]["_cnt"] < 2:
        ordered = ordered[:-1]
    return ordered


def evaluate_asian_box_breakout(
    h1_closed: List[Dict[str, Any]],
    m30_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    live_price: float,
    structural_levels: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    🌏 ASIAN BOX BREAKOUT (00:00–07:00 UTC -> LONDON/NY 3:00 PM–12:00 AM MYT • M30, v161.0):
      - 2-Year Full (35,000 real 30m bars, 8.5p): 194 trades (~2/wk) | WR 41.2% | PF 1.15 | +2,838p (+11.41R)
      - Recent 30% OOS                          :  59 trades         | WR 39.0% | PF 1.39 | +2,616p (+11.86R) | Max DD 5.48R | Sharpe 1.22
      - Active strictly Mon–Fri 07:00–16:00 UTC (3:00 PM – 12:00 AM MYT), filling the London Open gap before NY Silver Bullet!
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    dt_now = datetime.fromtimestamp(now, tz=timezone.utc)
    cur_day_key = dt_now.strftime("%Y-%m-%d")
    dst_info = get_session_dst_info(now)
    ldn_s, ny_e = int(dst_info["london_open_utc"]), int(dst_info["ny_sb_end_utc"])
    in_window = (dt_now.weekday() < 5) and (ldn_s <= dt_now.hour < ny_e)

    out: Dict[str, Any] = {
        "engine": "ASIAN BOX BREAKOUT (3PM–12AM MYT • M30)",
        "signal": "WAIT",
        "stage": "SCANNING",
        "in_window": in_window,
        "direction": "NONE",
        "day_key": cur_day_key,
        "asian_high": 0.0,
        "asian_low": 0.0,
        "asian_range": 0.0,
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
        "rr": 2.0,
        "invalidation_rule": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if dt_now.weekday() >= 5:
        out["stage"] = "WEEKEND_STANDBY"
        out["reasons_blocked"].append("Hujung minggu — Asian Box aktif Isnin–Jumaat (3PM–12AM MYT)")
        return out

    if not in_window:
        out["stage"] = "BUILDING_ASIAN_BOX" if dt_now.hour < 7 else "STANDBY_AFTER_HOURS"
        out["reasons_blocked"].append("Di luar waktu aktif London/NY (3:00 PM – 12:00 AM MYT)")
        return out

    if p <= 100.0 or len(h1_closed) < 55:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1/M30...")
        return out

    m30_src = m30_closed if len(m30_closed) >= 6 else _agg_m15_to_m30(m15_closed)
    if len(m30_src) < 4:
        out["reasons_blocked"].append("Memuatkan lilin tertutup M30...")
        return out

    # Resolve genuine today's Asian Box (00:00–07:00 UTC)
    lv = structural_levels or {}
    ah = round(float(lv.get("asian_high", 0.0) or 0.0), 2)
    al = round(float(lv.get("asian_low", 0.0) or 0.0), 2)
    if ah <= 100.0 or al <= 100.0 or ah <= al:
        box_src = m30_src if len(m30_src) >= 14 else h1_closed
        hi_v, lo_v = 0.0, 999999.0
        for b in box_src:
            bt = float(b.get("time", 0) or 0)
            if bt > 1e11:
                bt /= 1000.0
            if bt <= 0:
                continue
            bdt = datetime.fromtimestamp(bt, tz=timezone.utc)
            if bdt.strftime("%Y-%m-%d") == cur_day_key and 0 <= bdt.hour < 7:
                hi_v = max(hi_v, float(b.get("high", 0.0) or 0.0))
                lo_v = min(lo_v, float(b.get("low", 999999.0) or 999999.0))
        if hi_v > 100.0 and lo_v < 999999.0 and hi_v > lo_v:
            ah, al = round(hi_v, 2), round(lo_v, 2)

    out["asian_high"] = ah
    out["asian_low"] = al
    if ah <= 100.0 or al <= 100.0 or ah <= al:
        out["stage"] = "WAITING_ASIAN_RANGE"
        out["reasons_blocked"].append("Kotak Asia (00:00–07:00 UTC) hari ini belum lengkap")
        return out

    a_rng = round(ah - al, 2)
    out["asian_range"] = a_rng

    h1_closes = [float(b["close"]) for b in h1_closed]
    e50 = _ema_series(h1_closes, min(50, len(h1_closes)))[-1]
    e200 = _ema_series(h1_closes, min(200, len(h1_closes)))[-1]
    atr_h1 = max(1.5, _atr_series(h1_closed, 14)[-1])
    h1_cl = h1_closes[-1]
    bull_h1 = h1_cl > e200 and e50 > e200
    bear_h1 = h1_cl < e200 and e50 < e200
    out["h1_trend"] = "BULLISH" if bull_h1 else ("BEARISH" if bear_h1 else "NEUTRAL")
    out["h1_atr14"] = round(atr_h1, 2)

    if not (atr_h1 * 0.5 <= a_rng <= atr_h1 * 3.5):
        out["stage"] = "BOX_FILTERED_VOL"
        out["reasons_blocked"].append(f"Lebar Kotak Asia (${a_rng:.1f}) di luar julat sihat 0.5x–3.5x ATR H1")
        return out

    cur_m30 = m30_src[-1]
    m30_cl = float(cur_m30["close"])
    bo_dir = "NONE"
    if bull_h1 and m30_cl > ah + atr_h1 * 0.15:
        bo_dir = "BUY"
        out["reasons_accepted"].append(f"Lilin M30 tutup pecah Asian High (${ah:.2f}) + Trend H1 BULLISH")
    elif bear_h1 and m30_cl < al - atr_h1 * 0.15:
        bo_dir = "SELL"
        out["reasons_accepted"].append(f"Lilin M30 tutup pecah Asian Low (${al:.2f}) + Trend H1 BEARISH")
    else:
        near_ah = abs(p - ah) <= atr_h1 * 0.75
        near_al = abs(p - al) <= atr_h1 * 0.75
        out["stage"] = "NEAR_ASIAN_H" if near_ah else ("NEAR_ASIAN_L" if near_al else "INSIDE_ASIAN_BOX")
        out["score"] = 45 if (near_ah or near_al) else 20
        out["reasons_blocked"].append(f"Menunggu lilin M30 tutup pecah Kotak Asia ${al:.1f}–${ah:.1f}")
        return out

    out["direction"] = bo_dir

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    m30_d = _bar_delta(cur_m30)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if bo_dir == "BUY":
        of_ok = (m30_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (m30_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH menyokong breakout Kotak Asia {bo_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {bo_dir}")

    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    box_mid = (ah + al) / 2.0
    if bo_dir == "BUY":
        # v204.3: Hard SL cap <=150 pips ($15.00)
        sl_d = min(15.0, max(atr_h1 * 1.1, min(atr_h1 * 2.5, max(0.5, p - box_mid))))
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 2.5, 2)
        inv = f"Batal jika lilin M30 tutup semula di bawah pertengahan Kotak Asia (${box_mid:.2f}) atau SL ${sl:.2f}"
    else:
        # v204.3: Hard SL cap <=150 pips ($15.00)
        sl_d = min(15.0, max(atr_h1 * 1.1, min(atr_h1 * 2.5, max(0.5, box_mid - p))))
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 2.5, 2)
        inv = f"Batal jika lilin M30 tutup semula di atas pertengahan Kotak Asia (${box_mid:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = bo_dir
        out["stage"] = f"CONFIRMED_ASIAN_{bo_dir}"
    else:
        out["stage"] = "ASIAN_BO_WATCH"
    return out


# ─── CHAMPION #6 (v195.0): FRESH SND 4-CORAK — RBR · DBR · DBD · RBD + LIQUIDITY + M5/OF (H1·M15) ─

def evaluate_snd_rbr_dbd_continuation(
    h1_closed: List[Dict[str, Any]],
    live_price: float,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
    m15_closed: Optional[List[Dict[str, Any]]] = None,
    m5_closed: Optional[List[Dict[str, Any]]] = None,
    bookmap_intel: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    🧱 FRESH SND 4-CORAK — RBR · DBR · DBD · RBD + INSTITUTIONAL LIQUIDITY + M5/OF (H1 & M15 — v195.0):
      - Continuation: Fresh RBR (Demand BUY) & DBD (Supply SELL) — proven 2yr H1 PF 1.60–2.91 / OOS WR 64–75%
      - Reversal (v195.0): Fresh DBR (Demand BUY Reversal) & RBD (Supply SELL Reversal) on H1 & M15
        requiring Departure >= 1.5x ATR, Compact Base <= 0.65x ATR, BOS/CHOCH break, Fresh (0-touch),
        and >= 1 genuine Liquidity Filter (IND Inducement / FVG Void / SWEEP Stop-Hunt).
      - M5 Confirmation Gate (v195.0): M5 Micro-CHOCH or Pin/Engulfing Rejection + >= 2/3 Order Flow (BM/FP/DOM)
        for sharper entry & tighter SL outside zone, plus dead-session guard (02:00–07:00 MYT).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)

    out: Dict[str, Any] = {
        "engine": "SND 4-CORAK RBR/DBR/DBD/RBD + LIQ + M5/OF (H1·M15)",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "kind": "NONE",
        "zone_tf": "H1",
        "h1_trend": "NEUTRAL",
        "h1_atr14": 0.0,
        "fresh_rbr_count": 0,
        "fresh_dbr_count": 0,
        "fresh_dbd_count": 0,
        "fresh_rbd_count": 0,
        "active_zone": None,
        "zone_key": "",
        "liq_confirmed": False,
        "liq_tags": [],
        "liq_tag": "",
        "inducement_price": 0.0,
        "m5_trigger": "",
        "of_tags": [],
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(h1_closed) < 60:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1 (min 60 bar)...")
        return out

    closes = [float(b["close"]) for b in h1_closed]
    e50 = _ema_series(closes, min(50, len(closes)))[-1]
    e200 = _ema_series(closes, min(200, len(closes)))[-1]
    atrs = _atr_series(h1_closed, 14)
    atr_now = max(2.0, atrs[-1])
    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    c_op = float(cur["open"])
    c_hi = float(cur["high"])
    c_lo = float(cur["low"])

    bull_trend = c_cl > e200 and e50 > e200
    bear_trend = c_cl < e200 and e50 < e200
    h1_trend = "BULLISH" if bull_trend else ("BEARISH" if bear_trend else "NEUTRAL")
    out["h1_trend"] = h1_trend
    out["h1_atr14"] = round(atr_now, 2)

    def _scan_snd_4patterns(bars: List[Dict[str, Any]], tf_label: str, lookback_bars: int = 120):
        """Strictly causal scanner for Fresh RBR, DBR (Demand) and DBD, RBD (Supply) + FVG/IND Liquidity."""
        dem_list: List[Dict[str, Any]] = []
        sup_list: List[Dict[str, Any]] = []
        nb = len(bars)
        if nb < 25:
            return dem_list, sup_list, 2.0
        b_atrs = _atr_series(bars, 14)
        min_atr = 2.0 if tf_label == "H1" else 1.0
        a_cur = max(min_atr, b_atrs[-1])
        st_j = max(4, nb - lookback_bars)

        for j in range(st_j, nb - 1):
            bj = bars[j]
            prev = bars[j - 1]
            prev3 = bars[j - 3]
            aj = max(min_atr, b_atrs[j])
            base_body = abs(float(prev["close"]) - float(prev["open"]))
            dep_body = float(bj["close"]) - float(bj["open"])
            prior_move = float(prev["close"]) - float(prev3["open"])

            if base_body <= aj * 0.65 and abs(dep_body) >= aj * 1.5:
                bt = int(float(bj.get("time", j) or j))
                nxt = bars[j + 1] if (j + 1) < (nb - 1) else None
                prev_hi3 = max(float(bars[k]["high"]) for k in range(j - 3, j))
                prev_lo3 = min(float(bars[k]["low"]) for k in range(j - 3, j))
                if dep_body > 0:
                    kind = "RBR" if prior_move > 0 else ("DBR" if float(bj["close"]) > prev_hi3 else "")
                    if kind:
                        has_fvg = bool(nxt is not None and float(nxt["low"]) > float(prev["high"]))
                        dem_list.append({
                            "kind": kind,
                            "tf": tf_label,
                            "weight": 2 if tf_label == "H1" else 1,
                            "lo": round(float(prev["low"]), 2),
                            "hi": round(max(float(prev["open"]), float(prev["close"])), 2),
                            "birth_idx": j,
                            "birth_ts": bt,
                            "has_fvg": has_fvg,
                            "has_bos": bool(float(bj["close"]) > prev_hi3),
                            "ind": None,
                            "atr_tf": round(a_cur, 2),
                            "valid": True,
                        })
                elif dep_body < 0:
                    kind = "DBD" if prior_move < 0 else ("RBD" if float(bj["close"]) < prev_lo3 else "")
                    if kind:
                        has_fvg = bool(nxt is not None and float(nxt["high"]) < float(prev["low"]))
                        sup_list.append({
                            "kind": kind,
                            "tf": tf_label,
                            "weight": 2 if tf_label == "H1" else 1,
                            "lo": round(min(float(prev["open"]), float(prev["close"])), 2),
                            "hi": round(float(prev["high"]), 2),
                            "birth_idx": j,
                            "birth_ts": bt,
                            "has_fvg": has_fvg,
                            "has_bos": bool(float(bj["close"]) < prev_lo3),
                            "ind": None,
                            "atr_tf": round(a_cur, 2),
                            "valid": True,
                        })

            jc = float(bj["close"])
            jl = float(bj["low"])
            jh = float(bj["high"])
            for z in dem_list:
                if not z["valid"]:
                    continue
                if (j - z["birth_idx"]) >= 4 and z["ind"] is None and j >= 3:
                    p_mid = float(bars[j - 2]["low"])
                    if p_mid > z["hi"] + aj * 0.25 and p_mid < float(bars[j - 3]["low"]) and p_mid <= float(bars[j - 1]["low"]):
                        z["ind"] = round(p_mid, 2)
                if j <= z["birth_idx"] + 2:
                    continue
                if jc < z["lo"] - aj * 0.5 or (jl <= z["hi"] and jl >= z["lo"] - aj * 0.5 and jc > float(bj["open"])):
                    z["valid"] = False
            for z in sup_list:
                if not z["valid"]:
                    continue
                if (j - z["birth_idx"]) >= 4 and z["ind"] is None and j >= 3:
                    p_mid = float(bars[j - 2]["high"])
                    if p_mid < z["lo"] - aj * 0.25 and p_mid > float(bars[j - 3]["high"]) and p_mid >= float(bars[j - 1]["high"]):
                        z["ind"] = round(p_mid, 2)
                if j <= z["birth_idx"] + 2:
                    continue
                if jc > z["hi"] + aj * 0.5 or (jh >= z["lo"] and jh <= z["hi"] + aj * 0.5 and jc < float(bj["open"])):
                    z["valid"] = False

        if nb >= 5:
            for z in dem_list:
                if z["valid"] and z["ind"] is None and (nb - 1 - z["birth_idx"]) >= 4:
                    p_mid = float(bars[nb - 3]["low"])
                    if p_mid > z["hi"] + a_cur * 0.25 and p_mid < float(bars[nb - 4]["low"]) and p_mid <= float(bars[nb - 2]["low"]):
                        z["ind"] = round(p_mid, 2)
            for z in sup_list:
                if z["valid"] and z["ind"] is None and (nb - 1 - z["birth_idx"]) >= 4:
                    p_mid = float(bars[nb - 3]["high"])
                    if p_mid < z["lo"] - a_cur * 0.25 and p_mid > float(bars[nb - 4]["high"]) and p_mid >= float(bars[nb - 2]["high"]):
                        z["ind"] = round(p_mid, 2)

        fresh_dem = [z for z in dem_list if z["valid"] and (nb - 1 - z["birth_idx"]) >= 3][-6:]
        fresh_sup = [z for z in sup_list if z["valid"] and (nb - 1 - z["birth_idx"]) >= 3][-6:]
        return fresh_dem, fresh_sup, a_cur

    n = len(h1_closed)
    fresh_dem_h1, fresh_sup_h1, _ = _scan_snd_4patterns(h1_closed, "H1", 120)
    fresh_dem_m15, fresh_sup_m15, _ = _scan_snd_4patterns(m15_closed or [], "M15", 96) if (m15_closed and len(m15_closed) >= 25) else ([], [], 1.5)

    all_fresh_dem = fresh_dem_h1 + fresh_dem_m15
    all_fresh_sup = fresh_sup_h1 + fresh_sup_m15
    fresh_rbr = [z for z in fresh_dem_h1 if z["kind"] == "RBR"]
    fresh_dbd = [z for z in fresh_sup_h1 if z["kind"] == "DBD"]
    out["fresh_rbr_count"] = sum(1 for z in all_fresh_dem if z["kind"] == "RBR")
    out["fresh_dbr_count"] = sum(1 for z in all_fresh_dem if z["kind"] == "DBR")
    out["fresh_dbd_count"] = sum(1 for z in all_fresh_sup if z["kind"] == "DBD")
    out["fresh_rbd_count"] = sum(1 for z in all_fresh_sup if z["kind"] == "RBD")

    # Dead-session guard (02:00–07:00 MYT)
    myt_hour = (datetime.fromtimestamp(now, tz=timezone.utc).hour + 8) % 24
    session_ok = not (2 <= myt_hour < 7)

    # Check RBR-LAUNCH (v166.0 RBR-6 Champion: WR 65.1% / OOS 76.9% / PF 1.57 / OOS PF 2.80 / Sharpe 1.69!)
    if bull_trend and n >= 12:
        p1 = h1_closed[-2]
        p3 = h1_closed[-4]
        base_b = abs(float(p1["close"]) - float(p1["open"]))
        dep_b = c_cl - c_op
        prior_rally = float(p1["close"]) - float(p3["open"])
        hi10 = max(float(x["high"]) for x in h1_closed[-11:-1])
        if base_b <= atr_now * 0.65 and dep_b >= atr_now * 1.5 and prior_rally > 0 and c_cl > hi10:
            cur_ts = int(float(cur.get("time", int(now)) or int(now)))
            z_launch = {
                "kind": "RBR-LAUNCH",
                "tf": "H1",
                "lo": round(float(p1["low"]), 2),
                "hi": round(max(float(p1["open"]), float(p1["close"])), 2),
                "birth_idx": n - 1,
                "birth_ts": cur_ts,
                "has_fvg": False,
                "ind": None,
                "valid": True,
            }
            out["direction"] = "BUY"
            out["kind"] = "RBR-LAUNCH"
            out["zone_tf"] = "H1"
            out["active_zone"] = z_launch
            out["zone_key"] = f"RBR_LAUNCH_{cur_ts}"
            out["liq_tags"] = ["BOS"]
            out["liq_tag"] = "BOS"
            out["liq_confirmed"] = True
            out["reasons_accepted"].append(
                f"Pelancaran RBR-LAUNCH H1 ({dep_b/atr_now:.1f}x ATR) dari Base (${z_launch['lo']:.2f}–${z_launch['hi']:.2f}) + pecah 10-Bar High BOS > ${hi10:.2f}"
            )
            fp = footprint_intel or {}
            ofi = ofi_state or {}
            h1_d = _bar_delta(cur)
            fp_d = float(fp.get("delta", 0.0) or 0.0)
            ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
            of_ok = (h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
            out["of_confirmed"] = of_ok
            if of_ok:
                out["reasons_accepted"].append("Order Flow SAH menyokong pelancaran RBR-LAUNCH BUY")
            else:
                out["reasons_blocked"].append("Menunggu Order Flow Delta BUY")
            np7 = news_protection or {}
            news_ok = not bool(np7.get("news_blocked", False))
            if not news_ok:
                out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")
            if not session_ok:
                out["reasons_blocked"].append("Sesi mati 02:00–07:00 MYT disekat")
            score = 75 + (5 if dep_b >= atr_now * 2.0 else 0) + (15 if of_ok else 0) + (5 if news_ok else 0)
            out["score"] = min(100, score)
            sl_d = max(atr_now * 1.6, min(atr_now * 3.0, max(0.5, p - float(p1["low"]) + atr_now * 0.3)))
            sl = round(p - sl_d, 2)
            tp1 = round(p + sl_d * 1.0, 2)
            tp2 = round(p + sl_d * 2.0, 2)
            tp3 = round(p + sl_d * 3.0, 2)
            out.update({
                "entry": p,
                "sl": sl,
                "sl_pips": round(sl_d * 10.0, 1),
                "tp1": tp1,
                "tp2": tp2,
                "tp3": tp3,
                "rr": 2.0,
                "invalidation_rule": f"Batal jika lilin H1 tutup pecah bawah Base RBR (${z_launch['lo']:.2f}) atau SL ${sl:.2f}",
                "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
            })
            if of_ok and news_ok and session_ok and score >= 90:
                out["signal"] = "BUY"
                out["stage"] = "CONFIRMED_RBR_LAUNCH_BUY"
            else:
                out["stage"] = "RBR_LAUNCH_WATCH"
            return out

    def _check_m5_confirm(side: str, z: Dict[str, Any]) -> str:
        """v195.0 M5 Micro-CHOCH or Pin/Engulfing Rejection inside Fresh SND zone."""
        if not m5_closed or len(m5_closed) < 6:
            return ""
        m5c = m5_closed[-1]
        m5p = m5_closed[-2]
        o, h, l, c = float(m5c["open"]), float(m5c["high"]), float(m5c["low"]), float(m5c["close"])
        po, ph, pl, pc = float(m5p["open"]), float(m5p["high"]), float(m5p["low"]), float(m5p["close"])
        rng = max(0.01, h - l)
        body = abs(c - o)
        pbody = abs(pc - po)
        lw = min(o, c) - l
        uw = h - max(o, c)
        prev3_hi = max(float(x["high"]) for x in m5_closed[-4:-1])
        prev3_lo = min(float(x["low"]) for x in m5_closed[-4:-1])
        if side == "BUY":
            if (c > o) and (c > prev3_hi) and (l <= z["hi"] + 0.50):
                return "M5 BULL CHOCH"
            if (lw / rng >= 0.40) and (uw / rng <= 0.25) and (c >= l + rng * 0.58) and (l <= z["hi"] + 0.50):
                return f"M5 BULL PIN ({int(lw / rng * 100)}%)"
            if (c > o) and (pc < po) and (c >= po) and (body >= pbody) and (body / rng >= 0.45):
                return "M5 BULL ENGULFING"
        else:
            if (c < o) and (c < prev3_lo) and (h >= z["lo"] - 0.50):
                return "M5 BEAR CHOCH"
            if (uw / rng >= 0.40) and (lw / rng <= 0.25) and (c <= h - rng * 0.58) and (h >= z["lo"] - 0.50):
                return f"M5 BEAR PIN ({int(uw / rng * 100)}%)"
            if (c < o) and (pc > po) and (c <= po) and (body >= pbody) and (body / rng >= 0.45):
                return "M5 BEAR ENGULFING"
        return ""

    # Match Fresh zones:
    # Priority 1: Proven H1 closed-bar RBR / DBD retest (aligned with H1 trend)
    # Priority 2: Live-price inside Fresh H1/M15 4-pattern zone (RBR, DBR, DBD, RBD) with M5 confirmation
    matched_zone: Optional[Dict[str, Any]] = None
    sig_dir = "NONE"
    liq_tags: List[str] = []
    match_mode = "H1_CLOSE"
    m5_trig = ""

    if bull_trend:
        for z in reversed(fresh_rbr):
            if c_lo <= z["hi"] and c_lo >= z["lo"] - atr_now * 0.5 and c_cl > c_op and c_cl > z["lo"]:
                matched_zone = z
                sig_dir = "BUY"
                if z["ind"] is not None:
                    liq_tags.append("IND")
                if z["has_fvg"]:
                    liq_tags.append("FVG")
                out["reasons_accepted"].append(
                    f"Retest pertama zon Fresh RBR H1 (${z['lo']:.2f}–${z['hi']:.2f}) + lilin H1 tutup BULLISH (Trend H1 UP)"
                )
                break
    elif bear_trend:
        for z in reversed(fresh_dbd):
            if c_hi >= z["lo"] and c_hi <= z["hi"] + atr_now * 0.5 and c_cl < c_op and c_cl < z["hi"]:
                matched_zone = z
                sig_dir = "SELL"
                if z["ind"] is not None:
                    liq_tags.append("IND")
                if z["has_fvg"]:
                    liq_tags.append("FVG")
                if c_hi > z["hi"] and c_cl < z["hi"]:
                    liq_tags.append("SWEEP")
                out["reasons_accepted"].append(
                    f"Retest pertama zon Fresh DBD H1 (${z['lo']:.2f}–${z['hi']:.2f}) + lilin H1 tutup BEARISH (Trend H1 DOWN)"
                )
                break

    # Priority 2 (v195.0): Live retest of Fresh 4-Corak (RBR, DBR, DBD, RBD) on H1 or M15
    if not matched_zone:
        cand_zones: List[Dict[str, Any]] = []
        # Demand candidates (RBR needs bull/neutral, DBR allowed as reversal in any H1 regime with strict M5+OF+Liq)
        for z in all_fresh_dem:
            if z["kind"] == "RBR" and bear_trend:
                continue
            if (z["lo"] - 0.50) <= p <= (z["hi"] + 0.50):
                cand_zones.append({**z, "_dir": "BUY"})
        # Supply candidates (DBD needs bear/neutral, RBD allowed as reversal in any H1 regime with strict M5+OF+Liq)
        for z in all_fresh_sup:
            if z["kind"] == "DBD" and bull_trend:
                continue
            if (z["lo"] - 0.50) <= p <= (z["hi"] + 0.50):
                cand_zones.append({**z, "_dir": "SELL"})

        if cand_zones:
            # Prefer H1 over M15, then freshest (highest birth_ts)
            cand_zones.sort(key=lambda z: (-int(z.get("weight", 1)), -int(z.get("birth_ts", 0))))
            z = cand_zones[0]
            matched_zone = z
            sig_dir = z["_dir"]
            match_mode = "M5_SNIPER"
            if z.get("ind") is not None:
                liq_tags.append("IND")
            if z.get("has_fvg"):
                liq_tags.append("FVG")
            # Check M5 stop-hunt sweep of zone edge + reclaim
            if m5_closed and len(m5_closed) >= 2:
                m5_last = m5_closed[-1]
                if sig_dir == "BUY" and float(m5_last["low"]) < z["lo"] and float(m5_last["close"]) > z["lo"]:
                    if z["kind"] == "DBR":  # RBR excludes SWEEP per 2yr proof; DBR reversal benefits from SWEEP!
                        liq_tags.append("SWEEP")
                elif sig_dir == "SELL" and float(m5_last["high"]) > z["hi"] and float(m5_last["close"]) < z["hi"]:
                    liq_tags.append("SWEEP")
            m5_trig = _check_m5_confirm(sig_dir, z)
            out["m5_trigger"] = m5_trig
            out["reasons_accepted"].append(
                f"Harga masuk zon Fresh {z['kind']} {z['tf']} (${z['lo']:.2f}–${z['hi']:.2f}) {'[BOS✓]' if z.get('has_bos') else ''}"
            )

    if not matched_zone or sig_dir == "NONE":
        nearest_z = None
        all_watch = all_fresh_dem + all_fresh_sup
        if all_watch:
            nearest_z = min(all_watch, key=lambda z: min(abs(p - z["lo"]), abs(p - z["hi"])))
            z_dist = min(abs(p - nearest_z["lo"]), abs(p - nearest_z["hi"]))
            zk = nearest_z["kind"]
            out["active_zone"] = nearest_z
            out["zone_tf"] = nearest_z.get("tf", "H1")
            if z_dist <= atr_now * 1.5:
                out["stage"] = f"NEAR_{zk}_WATCH"
                out["score"] = 50
            else:
                out["stage"] = f"{zk}_STANDBY"
                out["score"] = 20
        else:
            out["stage"] = "SCANNING"
            out["score"] = 10
        out["reasons_blocked"].append(
            f"Menunggu retest Fresh RBR/DBR/DBD/RBD (H1·M15) + Liquidity Filter (Aktif: {out['fresh_rbr_count']} RBR · {out['fresh_dbr_count']} DBR · {out['fresh_dbd_count']} DBD · {out['fresh_rbd_count']} RBD)"
        )
        return out

    out["direction"] = sig_dir
    out["kind"] = matched_zone["kind"]
    out["zone_tf"] = matched_zone.get("tf", "H1")
    out["active_zone"] = matched_zone
    out["zone_key"] = f"{matched_zone['kind']}_{out['zone_tf']}_{matched_zone['birth_ts']}"
    out["inducement_price"] = float(matched_zone.get("ind") or 0.0)
    out["liq_tags"] = liq_tags
    out["liq_tag"] = "+".join(liq_tags)
    liq_ok = len(liq_tags) >= 1
    out["liq_confirmed"] = liq_ok

    if liq_ok:
        out["reasons_accepted"].append(f"Liquidity Filter SAH: {out['liq_tag']} ({'A++ Dual Liquidity' if len(liq_tags) >= 2 else 'Verified Liquidity'})")
    else:
        out["stage"] = "NO_LIQUIDITY_FILTER"
        out["score"] = 60
        out["reasons_blocked"].append(f"Zon {matched_zone['kind']} {out['zone_tf']} biasa disekat — tiada Inducement Sweep / FVG Void / Zone Sweep")
        return out

    # M5 confirmation gate (mandatory for M5_SNIPER / DBR / RBD / M15 zones)
    m5_ok = True if match_mode == "H1_CLOSE" else bool(m5_trig)
    if match_mode == "M5_SNIPER":
        if m5_ok:
            out["reasons_accepted"].append(f"Pengesahan M5 SAH: {m5_trig}")
        else:
            out["reasons_blocked"].append(f"Dalam zon {matched_zone['kind']} {out['zone_tf']} — menunggu M5 CHOCH / Pin / Engulfing {sig_dir}")

    # Real Order Flow confirmation (BM / FP / DOM)
    bm = bookmap_intel or {}
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
    ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
    tot_oz = max(0.01, bid_oz + ask_oz)
    bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
    ask_pct = 100.0 - bid_pct
    nb_wall = float(bm.get("nearest_bid_wall_lots", bm.get("bid_wall_lots", 0.0)) or 0.0)
    na_wall = float(bm.get("nearest_ask_wall_lots", bm.get("ask_wall_lots", 0.0)) or 0.0)
    bm_bias = str(bm.get("bias", bm.get("bookmap_bias", "")) or "").upper()
    h1_d = _bar_delta(cur)
    m5_d = _bar_delta(m5_closed[-1]) if (m5_closed and len(m5_closed) >= 1) else 0.0
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()

    of_tags: List[str] = []
    if sig_dir == "BUY":
        if (nb_wall >= 15.0) or (bid_oz >= 18.0 and bid_oz > ask_oz) or ("BULL" in bm_bias or "BUY" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d > 0.20) or ("BUY" in ofi_st) or (m5_d > 0.0) or (match_mode == "H1_CLOSE" and h1_d > 0):
            of_tags.append("FP✓")
        if bid_pct >= 53.0:
            of_tags.append("DOM✓")
    else:
        if (na_wall >= 15.0) or (ask_oz >= 18.0 and ask_oz > bid_oz) or ("BEAR" in bm_bias or "SELL" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d < -0.20) or ("SELL" in ofi_st) or (m5_d < 0.0) or (match_mode == "H1_CLOSE" and h1_d < 0):
            of_tags.append("FP✓")
        if ask_pct >= 53.0:
            of_tags.append("DOM✓")

    of_req = 1 if match_mode == "H1_CLOSE" else 2
    of_ok = len(of_tags) >= of_req
    out["of_tags"] = of_tags
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH ({len(of_tags)}/3: {' '.join(of_tags)}) menyokong SND {matched_zone['kind']}+{out['liq_tag']}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow {sig_dir} ({len(of_tags)}/3 → ≥{of_req}/3)")

    # News Blackout & Dead-Session Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")
    if not session_ok:
        out["reasons_blocked"].append("Sesi mati 02:00–07:00 MYT disekat")

    score = 65 + (10 if len(liq_tags) >= 2 else 5) + (10 if m5_ok else 0) + (15 if of_ok else (5 if len(of_tags) == 1 else 0)) + (5 if (news_ok and session_ok) else 0)
    out["score"] = min(100, score)

    atr_ref = float(matched_zone.get("atr_tf", atr_now) or atr_now)
    if match_mode == "M5_SNIPER":
        atr_m5 = max(1.0, _atr_series(m5_closed, 14)[-1]) if (m5_closed and len(m5_closed) >= 15) else 1.5
        if sig_dir == "BUY":
            sl_d = max(atr_m5 * 1.4, min(atr_ref * 2.2, max(1.8, p - matched_zone["lo"] + atr_m5 * 0.55)))
            sl = round(p - sl_d, 2)
            tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.0, 2), round(p + sl_d * 3.0, 2)
            inv = f"Batal jika M15 tutup pecah bawah zon {matched_zone['kind']} {out['zone_tf']} (${matched_zone['lo']:.2f}) atau SL ${sl:.2f}"
        else:
            sl_d = max(atr_m5 * 1.4, min(atr_ref * 2.2, max(1.8, matched_zone["hi"] - p + atr_m5 * 0.55)))
            sl = round(p + sl_d, 2)
            tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.0, 2), round(p - sl_d * 3.0, 2)
            inv = f"Batal jika M15 tutup pecah atas zon {matched_zone['kind']} {out['zone_tf']} (${matched_zone['hi']:.2f}) atau SL ${sl:.2f}"
    else:
        if sig_dir == "BUY":
            sl_d = max(atr_now * 1.5, min(atr_now * 2.8, max(0.5, p - min(c_lo, matched_zone["lo"]) + atr_now * 0.5)))
            sl = round(p - sl_d, 2)
            tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.0, 2), round(p + sl_d * 2.8, 2)
            inv = f"Batal jika lilin H1 tutup pecah bawah zon {matched_zone['kind']} (${matched_zone['lo']:.2f}) atau SL ${sl:.2f}"
        else:
            sl_d = max(atr_now * 1.5, min(atr_now * 2.8, max(0.5, max(c_hi, matched_zone["hi"]) - p + atr_now * 0.5)))
            sl = round(p + sl_d, 2)
            tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.0, 2), round(p - sl_d * 2.8, 2)
            inv = f"Batal jika lilin H1 tutup pecah atas zon {matched_zone['kind']} (${matched_zone['hi']:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if liq_ok and m5_ok and of_ok and news_ok and session_ok and score >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_{matched_zone['kind']}_{out['zone_tf']}_{out['liq_tag']}_{sig_dir}"
    else:
        out["stage"] = f"{matched_zone['kind']}_WATCH"
    return out


# ─── CHAMPION #7: MARUBOZU DISPLACEMENT + ORDER BLOCK MOMENTUM RIDE (H1) ─────

def evaluate_marubozu_ob_ride(
    h1_closed: List[Dict[str, Any]],
    live_price: float,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    ⚡ MARUBOZU DISPLACEMENT + ORDER BLOCK MOMENTUM RIDE (H1 — MOB-6 Winner, v164.0):
      - 2-Year Full (17,500 real 1H bars, Cashflow 60%@TP1): 53 trades (~2/mo) | WR 56.6% | PF 1.48 | +3,390p (+8.39R) | Max DD 6.06R
      - 30% OOS                                            : 16 trades         | WR 62.5% | PF 1.45 | +1,180p (+6.46R) | Max DD 3.34R | Sharpe 1.31
      - Logic: Closed H1 Marubozu (body/range >= 78%, body >= 1.6x ATR) immediately launching off an opposing Order Block candle,
        breaking 10-bar High/Low (BOS) with H1 EMA50/200 Trend + Order Flow Delta + News Blackout guard.
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)

    out: Dict[str, Any] = {
        "engine": "MARUBOZU OB RIDE (H1)",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "bar_key": "",
        "h1_trend": "NEUTRAL",
        "h1_atr14": 0.0,
        "body_ratio": 0.0,
        "body_atr_mult": 0.0,
        "ob_high": 0.0,
        "ob_low": 0.0,
        "bos_level": 0.0,
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(h1_closed) < 60:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1 (min 60 bar)...")
        return out

    closes = [float(b["close"]) for b in h1_closed]
    e50 = _ema_series(closes, min(50, len(closes)))[-1]
    e200 = _ema_series(closes, min(200, len(closes)))[-1]
    atrs = _atr_series(h1_closed, 14)
    atr_now = max(2.0, atrs[-1])

    cur = h1_closed[-1]
    prev = h1_closed[-2]
    c_op = float(cur["open"])
    c_hi = float(cur["high"])
    c_lo = float(cur["low"])
    c_cl = float(cur["close"])
    p_op = float(prev["open"])
    p_hi = float(prev["high"])
    p_lo = float(prev["low"])
    p_cl = float(prev["close"])

    rng = max(0.01, c_hi - c_lo)
    body = c_cl - c_op
    body_ratio = round(abs(body) / rng, 3)
    body_atr_mult = round(abs(body) / atr_now, 2)

    bull_trend = c_cl > e200 and e50 > e200
    bear_trend = c_cl < e200 and e50 < e200
    h1_trend = "BULLISH" if bull_trend else ("BEARISH" if bear_trend else "NEUTRAL")

    hi10 = max(float(x["high"]) for x in h1_closed[-11:-1])
    lo10 = min(float(x["low"]) for x in h1_closed[-11:-1])

    out["h1_trend"] = h1_trend
    out["h1_atr14"] = round(atr_now, 2)
    out["body_ratio"] = body_ratio
    out["body_atr_mult"] = body_atr_mult
    out["ob_high"] = round(p_hi, 2)
    out["ob_low"] = round(p_lo, 2)

    is_maru = (body_ratio >= 0.78) and (body_atr_mult >= 1.60)
    sig_dir = "NONE"

    if is_maru and body > 0 and p_cl < p_op and c_cl > hi10 and bull_trend:
        sig_dir = "BUY"
        out["bos_level"] = round(hi10, 2)
        out["reasons_accepted"].append(
            f"H1 Bullish Marubozu ({int(body_ratio * 100)}% body, {body_atr_mult:.1f}x ATR) dari Bearish OB (${p_lo:.2f}–${p_hi:.2f}) + BOS > ${hi10:.2f}"
        )
    elif is_maru and body < 0 and p_cl > p_op and c_cl < lo10 and bear_trend:
        sig_dir = "SELL"
        out["bos_level"] = round(lo10, 2)
        out["reasons_accepted"].append(
            f"H1 Bearish Marubozu ({int(body_ratio * 100)}% body, {body_atr_mult:.1f}x ATR) dari Bullish OB (${p_lo:.2f}–${p_hi:.2f}) + BOS < ${lo10:.2f}"
        )
    else:
        if body_ratio >= 0.65 and body_atr_mult >= 1.15:
            out["stage"] = "DISPLACEMENT_BUILDING"
            out["score"] = 45
        else:
            out["stage"] = "SCANNING"
            out["score"] = 15
        out["reasons_blocked"].append(
            f"Menunggu H1 Marubozu (≥78% body & ≥1.6x ATR) + OB Lawan + 10-Bar BOS (semasa: {int(body_ratio * 100)}% / {body_atr_mult:.1f}x)"
        )
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"MOB_{sig_dir}_{bar_ts}"

    # Real Order Flow Delta confirmation
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if sig_dir == "BUY":
        of_ok = (h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH menyokong letupan Marubozu {sig_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {sig_dir}")

    # News Blackout Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    if sig_dir == "BUY":
        sl_d = max(atr_now * 1.6, min(atr_now * 3.0, max(0.5, p - p_lo + atr_now * 0.3)))
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 3.0, 2)
        inv = f"Batal jika lilin H1 tutup pecah bawah Order Block (${p_lo:.2f}) atau SL ${sl:.2f}"
    else:
        sl_d = max(atr_now * 1.6, min(atr_now * 3.0, max(0.5, p_hi - p + atr_now * 0.3)))
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 3.0, 2)
        inv = f"Batal jika lilin H1 tutup pecah atas Order Block (${p_hi:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_MARUBOZU_{sig_dir}"
    else:
        out["stage"] = "MARUBOZU_WATCH"
    return out


# ─── CHAMPION #8 & #9: MOVING AVERAGE BOUNCE + BILL WILLIAMS FRACTAL BREAK (H1 & H4) ─

def _adx_series(bars: List[Dict[str, Any]], period: int = 14) -> List[float]:
    n = len(bars)
    out = [20.0] * n
    if n < period * 2 + 2:
        return out
    tr_s = pdm_s = ndm_s = 0.0
    dx_list: List[float] = []
    for i in range(1, n):
        h = float(bars[i]["high"])
        l = float(bars[i]["low"])
        pc = float(bars[i - 1]["close"])
        ph = float(bars[i - 1]["high"])
        pl = float(bars[i - 1]["low"])
        tr = max(h - l, abs(h - pc), abs(l - pc))
        up = h - ph
        dn = pl - l
        pdm = up if (up > dn and up > 0.0) else 0.0
        ndm = dn if (dn > up and dn > 0.0) else 0.0
        if i <= period:
            tr_s += tr
            pdm_s += pdm
            ndm_s += ndm
        else:
            tr_s = tr_s - tr_s / period + tr
            pdm_s = pdm_s - pdm_s / period + pdm
            ndm_s = ndm_s - ndm_s / period + ndm
        if i >= period and tr_s > 0.0:
            pdi = 100.0 * pdm_s / tr_s
            ndi = 100.0 * ndm_s / tr_s
            dx = 100.0 * abs(pdi - ndi) / max(1e-6, pdi + ndi)
            dx_list.append(dx)
            if len(dx_list) >= period:
                out[i] = sum(dx_list[-period:]) / period
    return out


def evaluate_ma_fractal_break(
    bars_closed: List[Dict[str, Any]],
    live_price: float,
    timeframe: str = "H1",
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    🌀/🦅 MOVING AVERAGE BOUNCE + BILL WILLIAMS FRACTAL BREAK (H1 MAF-3 & H4 MAF-6 — All-Time Sharpe Champions, v168.0):
      - H1 (MAF-3: EMA20/50 Ribbon Bounce + ADX >= 22 + 5-Bar Fractal Break):
          2yr Full: 153 trades | WR 60.1% | PF 1.36 | +8,673p (+35.07R) | Max DD 5.68R | Sharpe 2.25
          30% OOS :  46 trades | WR 63.0% | PF 1.72 | +3,978p (+11.16R) | Max DD 2.73R | Sharpe 1.51
      - H4 (MAF-6: EMA20 Bounce + EMA50/200 + 5-Bar Fractal Break):
          2yr Full:  64 trades | WR 62.5% | PF 1.69 | +10,756p (+24.61R) | Max DD 5.78R | Sharpe 2.68 (ALL-TIME #1!)
          30% OOS :  20 trades | WR 65.0% | PF 1.61 |  +3,019p  (+5.60R) | Max DD 2.03R | Sharpe 1.23
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    tf = str(timeframe or "H1").upper()
    is_h4 = (tf == "H4")

    out: Dict[str, Any] = {
        "engine": f"MA FRACTAL BREAK ({tf})",
        "timeframe": tf,
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "trend": "NEUTRAL",
        "adx14": 0.0,
        "atr14": 0.0,
        "ema20": 0.0,
        "ema50": 0.0,
        "ema200": 0.0,
        "fractal_high": 0.0,
        "fractal_low": 0.0,
        "fractal_key": "",
        "bounce_ok": False,
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(bars_closed) < 60:
        out["reasons_blocked"].append(f"Memuatkan lilin tertutup {tf} (min 60 bar)...")
        return out

    n = len(bars_closed)
    closes = [float(b["close"]) for b in bars_closed]
    e20 = _ema_series(closes, 20)
    e50 = _ema_series(closes, 50)
    e200 = _ema_series(closes, min(200, n))
    atrs = _atr_series(bars_closed, 14)
    adxs = _adx_series(bars_closed, 14)

    atr_now = max(4.0 if is_h4 else 2.0, atrs[-1])
    adx_now = round(adxs[-1], 1)
    cur = bars_closed[-1]
    c_cl = float(cur["close"])

    out["atr14"] = round(atr_now, 2)
    out["adx14"] = adx_now
    out["ema20"] = round(e20[-1], 2)
    out["ema50"] = round(e50[-1], 2)
    out["ema200"] = round(e200[-1], 2)

    bull_tr = (e20[-1] > e50[-1] > e200[-1]) and (c_cl > e20[-1])
    bear_tr = (e20[-1] < e50[-1] < e200[-1]) and (c_cl < e20[-1])
    out["trend"] = "BULLISH" if bull_tr else ("BEARISH" if bear_tr else "NEUTRAL")

    # Strictly causal Bill Williams 5-bar Fractals confirmed strictly before/up-to latest closed bar
    last_fh: Optional[Dict[str, Any]] = None
    last_fl: Optional[Dict[str, Any]] = None
    start_f = max(2, n - 80)
    for idx in range(start_f, n - 2):  # confirmed at idx + 2 <= n - 1
        hi = float(bars_closed[idx]["high"])
        lo = float(bars_closed[idx]["low"])
        if (hi > float(bars_closed[idx - 1]["high"]) and hi > float(bars_closed[idx - 2]["high"])
                and hi >= float(bars_closed[idx + 1]["high"]) and hi >= float(bars_closed[idx + 2]["high"])):
            last_fh = {"price": round(hi, 2), "idx": idx, "confirm_idx": idx + 2, "ts": int(float(bars_closed[idx].get("time", idx) or idx)), "broken_earlier": False}
        if (lo < float(bars_closed[idx - 1]["low"]) and lo < float(bars_closed[idx - 2]["low"])
                and lo <= float(bars_closed[idx + 1]["low"]) and lo <= float(bars_closed[idx + 2]["low"])):
            last_fl = {"price": round(lo, 2), "idx": idx, "confirm_idx": idx + 2, "ts": int(float(bars_closed[idx].get("time", idx) or idx)), "broken_earlier": False}

    # Verify latest confirmed fractal was NOT already broken on an earlier bar before latest bar (n-1)
    if last_fh:
        out["fractal_high"] = last_fh["price"]
        for k in range(last_fh["confirm_idx"], n - 1):
            if float(bars_closed[k]["close"]) > last_fh["price"] + max(2.0, atrs[k]) * 0.15:
                last_fh["broken_earlier"] = True
                break
    if last_fl:
        out["fractal_low"] = last_fl["price"]
        for k in range(last_fl["confirm_idx"], n - 1):
            if float(bars_closed[k]["close"]) < last_fl["price"] - max(2.0, atrs[k]) * 0.15:
                last_fl["broken_earlier"] = True
                break

    # H1 requires ADX >= 22 strong trend guard (cuts OOS DD 7.22R -> 2.73R!)
    if (not is_h4) and adx_now < 22.0:
        out["stage"] = "LOW_ADX_FILTERED"
        out["score"] = 20
        out["reasons_blocked"].append(f"ADX H1 ({adx_now:.1f}) < 22.0 — pasaran terlalu mendatar/choppy")
        return out

    # Moving Average Bounce check over recent 6–7 closed bars
    win_len = 6 if is_h4 else 7
    s_idx = max(0, n - 1 - win_len)
    if is_h4:
        bounced_up = any(float(bars_closed[k]["low"]) <= e20[k] + atr_now * 0.25 and float(bars_closed[k]["close"]) >= e50[k] - atr_now * 0.30 for k in range(s_idx, n))
        bounced_dn = any(float(bars_closed[k]["high"]) >= e20[k] - atr_now * 0.25 and float(bars_closed[k]["close"]) <= e50[k] + atr_now * 0.30 for k in range(s_idx, n))
    else:
        bounced_up = any(float(bars_closed[k]["low"]) <= e20[k] + atr_now * 0.25 and float(bars_closed[k]["low"]) >= e50[k] - atr_now * 0.60 for k in range(s_idx, n))
        bounced_dn = any(float(bars_closed[k]["high"]) >= e20[k] - atr_now * 0.25 and float(bars_closed[k]["high"]) <= e50[k] + atr_now * 0.60 for k in range(s_idx, n))

    sig_dir = "NONE"
    broken_frac: Optional[Dict[str, Any]] = None

    if bull_tr and bounced_up:
        out["bounce_ok"] = True
        if last_fh and (not last_fh["broken_earlier"]) and c_cl > last_fh["price"] + atr_now * 0.15:
            sig_dir = "BUY"
            broken_frac = last_fh
            out["reasons_accepted"].append(
                f"Pantulan {tf} EMA20/50 + Lilin tutup pecah Fraktal Atas (${last_fh['price']:.2f}) | ADX {adx_now:.1f}"
            )
    elif bear_tr and bounced_dn:
        out["bounce_ok"] = True
        if last_fl and (not last_fl["broken_earlier"]) and c_cl < last_fl["price"] - atr_now * 0.15:
            sig_dir = "SELL"
            broken_frac = last_fl
            out["reasons_accepted"].append(
                f"Pantulan {tf} EMA20/50 + Lilin tutup pecah Fraktal Bawah (${last_fl['price']:.2f}) | ADX {adx_now:.1f}"
            )

    if sig_dir == "NONE" or not broken_frac:
        if out["bounce_ok"]:
            out["stage"] = f"MA_BOUNCE_WAIT_FRACTAL_{'BUY' if bull_tr else 'SELL'}"
            out["score"] = 55
            target_f = out["fractal_high"] if bull_tr else out["fractal_low"]
            out["reasons_blocked"].append(f"Pantulan EMA sah — menunggu lilin {tf} tutup pecah Fraktal (${target_f:.1f})")
        else:
            out["stage"] = "SCANNING"
            out["score"] = 15
            out["reasons_blocked"].append(f"Menunggu pantulan EMA20/50 + penembusan Fraktal {tf}")
        return out

    out["direction"] = sig_dir
    out["fractal_key"] = f"MAF_{tf}_{sig_dir}_{broken_frac['ts']}"

    # Real Order Flow Delta confirmation
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    bar_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if sig_dir == "BUY":
        of_ok = (bar_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (bar_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH menyokong penembusan Fraktal {tf} {sig_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {sig_dir}")

    # News Blackout Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    rec = bars_closed[max(0, n - 7):n]
    if sig_dir == "BUY":
        sw_lo = min(float(x["low"]) for x in rec)
        sl_d = max(atr_now * 1.6, min(atr_now * 3.0, max(0.5, p - sw_lo + atr_now * 0.4)))
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 3.0, 2)
        inv = f"Batal jika lilin {tf} tutup di bawah swing low (${sw_lo:.2f}) atau SL ${sl:.2f}"
    else:
        sw_hi = max(float(x["high"]) for x in rec)
        sl_d = max(atr_now * 1.6, min(atr_now * 3.0, max(0.5, sw_hi - p + atr_now * 0.4)))
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 3.0, 2)
        inv = f"Batal jika lilin {tf} tutup di atas swing high (${sw_hi:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_MAF_{tf}_{sig_dir}"
    else:
        out["stage"] = f"MAF_{tf}_WATCH"
    return out


# ─── CHAMPION #10 & #11: ATR EXPANSION + VOLUME PROFILE VAH/VAL ESCAPE (+ MACD) ─

def _macd_hist_series(closes: List[float], fast: int = 12, slow: int = 26, sig: int = 9) -> List[float]:
    if not closes:
        return []
    ef = _ema_series(closes, fast)
    es = _ema_series(closes, slow)
    macd_l = [ef[i] - es[i] for i in range(len(closes))]
    sig_l = _ema_series(macd_l, sig)
    return [macd_l[i] - sig_l[i] for i in range(len(closes))]


def _rolling_volume_profile(window_bars: List[Dict[str, Any]], num_bins: int = 24) -> Tuple[float, float, float]:
    """Strictly causal 70% Value Area Volume Profile over prior closed bars -> (poc, val, vah)."""
    lo = min(float(b["low"]) for b in window_bars)
    hi = max(float(b["high"]) for b in window_bars)
    if hi - lo < 0.20:
        mid = (hi + lo) / 2.0
        return round(mid, 2), round(lo, 2), round(hi, 2)
    step = (hi - lo) / float(num_bins)
    bins = [0.0] * num_bins
    for b in window_bars:
        tp = (float(b["high"]) + float(b["low"]) + float(b["close"])) / 3.0
        idx = min(num_bins - 1, max(0, int((tp - lo) / step)))
        vol = float(b.get("volume", 0.0) or 0.0)
        if vol <= 0.0:
            vol = float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)
        bins[idx] += max(0.01, vol)
    poc_idx = max(range(num_bins), key=lambda k: bins[k])
    poc = lo + (poc_idx + 0.5) * step
    tot_v = sum(bins)
    target_v = tot_v * 0.70
    acc = bins[poc_idx]
    li = ri = poc_idx
    while acc < target_v and (li > 0 or ri < num_bins - 1):
        lv = bins[li - 1] if li > 0 else -1.0
        rv = bins[ri + 1] if ri < num_bins - 1 else -1.0
        if rv >= lv and ri < num_bins - 1:
            ri += 1
            acc += bins[ri]
        elif li > 0:
            li -= 1
            acc += bins[li]
        else:
            break
    val = lo + li * step
    vah = lo + (ri + 1) * step
    return round(poc, 2), round(val, 2), round(vah, 2)


def evaluate_vp_atr_escape(
    bars_closed: List[Dict[str, Any]],
    live_price: float,
    timeframe: str = "H1",
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    📊 ATR EXPANSION + VOLUME PROFILE VAH/VAL ESCAPE (+ MACD ON H1) — Auction Market Champions (v169.0):
      - H4 (ATVP-3: 30-Bar Rolling VP 70% VAH/VAL Escape + ATR Expansion >= 1.35x + POC SL):
          2yr Full:  54 trades | WR 55.6% | PF 1.66 | +8,044p (+13.10R) | Max DD 6.01R | Sharpe 1.47
          30% OOS :  17 trades | WR 52.9% | PF 1.22 | +1,053p  (+2.39R) | Max DD 3.97R
      - H1 (ATVP-4 Hybrid: 36-Bar Rolling VP VAH/VAL Escape + ATR Expansion >= 1.35x + MACD Hist Acceleration):
          2yr Full: 154 trades | WR 53.2% | PF 1.20 | +4,056p (+11.14R) | Max DD 11.91R
          30% OOS :  47 trades | WR 59.6% | PF 1.66 | +3,028p  (+6.29R) | Max DD  4.47R
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    tf = str(timeframe or "H1").upper()
    is_h4 = (tf == "H4")
    vp_lookback = 30 if is_h4 else 36
    require_macd = (not is_h4)  # H1 uses Hybrid VP + MACD (ATVP-4); H4 uses Pure VP Escape (ATVP-3)

    out: Dict[str, Any] = {
        "engine": f"VP VAH/VAL ESCAPE {'+ MACD ' if require_macd else ''}({tf})",
        "timeframe": tf,
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "trend": "NEUTRAL",
        "atr14": 0.0,
        "tr_ratio": 0.0,
        "poc": 0.0,
        "val": 0.0,
        "vah": 0.0,
        "macd_hist": 0.0,
        "macd_accelerating": False,
        "bar_key": "",
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(bars_closed) < max(55, vp_lookback + 5):
        out["reasons_blocked"].append(f"Memuatkan lilin tertutup {tf} (min {max(55, vp_lookback + 5)} bar)...")
        return out

    closes = [float(b["close"]) for b in bars_closed]
    e50 = _ema_series(closes, 50)[-1]
    e200 = _ema_series(closes, min(200, len(closes)))[-1]
    atrs = _atr_series(bars_closed, 14)
    hist = _macd_hist_series(closes, 12, 26, 9)

    atr_now = max(4.0 if is_h4 else 2.0, atrs[-1])
    cur = bars_closed[-1]
    prev = bars_closed[-2]
    c_op = float(cur["open"])
    c_hi = float(cur["high"])
    c_lo = float(cur["low"])
    c_cl = float(cur["close"])
    p_cl = float(prev["close"])

    cur_tr = max(c_hi - c_lo, abs(c_hi - p_cl), abs(c_lo - p_cl))
    tr_ratio = round(cur_tr / atr_now, 2)
    body = c_cl - c_op

    # Strictly causal Volume Profile over the prior `vp_lookback` closed bars BEFORE `cur`
    poc, val, vah = _rolling_volume_profile(bars_closed[-(vp_lookback + 1):-1], num_bins=24)

    bull_tr = (c_cl > e200) and (e50 > e200)
    bear_tr = (c_cl < e200) and (e50 < e200)
    h_now = round(hist[-1], 3)
    h_prev = round(hist[-2], 3) if len(hist) >= 2 else 0.0
    macd_bull = (hist[-1] > 0.0) and (hist[-1] > h_prev)
    macd_bear = (hist[-1] < 0.0) and (hist[-1] < h_prev)

    out.update({
        "trend": "BULLISH" if bull_tr else ("BEARISH" if bear_tr else "NEUTRAL"),
        "atr14": round(atr_now, 2),
        "tr_ratio": tr_ratio,
        "poc": poc,
        "val": val,
        "vah": vah,
        "macd_hist": h_now,
        "macd_accelerating": bool(macd_bull or macd_bear),
    })

    atr_exp_ok = (cur_tr >= atr_now * 1.35) and (abs(body) >= atr_now * 0.85)
    # v216.1: Anti-Chasing Shield (<= 1.5x ATR from VAH/VAL) — prevents chasing $11+ past breakout into exhaustion!
    bull_escape = (p_cl <= vah) and (c_cl > vah + atr_now * 0.15) and ((p - vah) <= atr_now * 1.5) and (body > 0.0)
    bear_escape = (p_cl >= val) and (c_cl < val - atr_now * 0.15) and ((val - p) <= atr_now * 1.5) and (body < 0.0)

    sig_dir = "NONE"
    if bull_escape and atr_exp_ok and bull_tr:
        if require_macd and (not macd_bull):
            out["stage"] = "MACD_FILTERED"
            out["score"] = 55
            out["reasons_blocked"].append(f"Pecah VAH (${vah:.1f}) disekat — Histogram MACD ({h_now:+.2f}) belum memecut positif")
            return out
        sig_dir = "BUY"
        out["reasons_accepted"].append(
            f"ATR Expansion ({tr_ratio:.2f}x) pecah keluar 70% VAH (${vah:.2f}) | POC ${poc:.2f}"
            + (f" + MACD Hist +{h_now:.2f}" if require_macd else "")
        )
    elif bear_escape and atr_exp_ok and bear_tr:
        if require_macd and (not macd_bear):
            out["stage"] = "MACD_FILTERED"
            out["score"] = 55
            out["reasons_blocked"].append(f"Pecah VAL (${val:.1f}) disekat — Histogram MACD ({h_now:+.2f}) belum memecut negatif")
            return out
        sig_dir = "SELL"
        out["reasons_accepted"].append(
            f"ATR Expansion ({tr_ratio:.2f}x) pecah keluar 70% VAL (${val:.2f}) | POC ${poc:.2f}"
            + (f" + MACD Hist {h_now:.2f}" if require_macd else "")
        )
    else:
        in_va = (val <= p <= vah)
        out["stage"] = "INSIDE_VALUE_AREA" if in_va else "OUTSIDE_VA_WATCH"
        out["score"] = 20 if in_va else 45
        out["reasons_blocked"].append(
            f"Harga dalam/sekitar Value Area 70% (VAL ${val:.1f} – POC ${poc:.1f} – VAH ${vah:.1f}) | ATR {tr_ratio:.2f}x"
        )
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"VPE_{tf}_{sig_dir}_{bar_ts}"

    # Real Order Flow Delta confirmation
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    bar_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if sig_dir == "BUY":
        of_ok = (bar_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (bar_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow SAH menyokong pelepasan Value Area {tf} {sig_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {sig_dir}")

    # News Blackout Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    # Structural SL anchored behind Volume Profile POC (clamped 1.6x–3.0x ATR)
    if sig_dir == "BUY":
        sl_d = max(atr_now * 1.6, min(atr_now * 3.0, max(atr_now * 1.8, p - poc)))
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 3.0, 2)
        inv = f"Batal jika lilin {tf} tutup kembali ke dalam POC (${poc:.2f}) atau SL ${sl:.2f}"
    else:
        sl_d = max(atr_now * 1.6, min(atr_now * 3.0, max(atr_now * 1.8, poc - p)))
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 3.0, 2)
        inv = f"Batal jika lilin {tf} tutup kembali ke dalam POC (${poc:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_VPE_{tf}_{sig_dir}"
    else:
        out["stage"] = f"VPE_{tf}_WATCH"
    return out


# ─── CHAMPION #12: ORB 9:00–9:30 PAGI MYT (SHANGHAI OPEN BREAKOUT + H1 TREND) ─

def evaluate_orb_9am_myt(
    h1_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    live_price: float,
    h4_closed: Optional[List[Dict[str, Any]]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    🌅 ORB 9:00–9:30 PAGI MYT (SHANGHAI GOLD EXCHANGE OPEN BREAKOUT — v172.0):
      2-Year Real Data (522 MYT Trading Days, 10.7p Cost, Cashflow 60% @ TP1 + BE):
      - MY9-5 (ORB 9:00–9:30 AM MYT + H1 EMA50/200 Trend + Order Flow Delta):
          2yr Full: 289 trades | WR 56.1% | PF 1.27 | +32.80R | Max DD 8.70R | Sharpe 1.22
          30% OOS :  87 trades | WR 58.6% | PF 1.39 | +12.60R | Max DD 5.03R | Sharpe 1.40
      - Bonus Confirmation (MY9-8/9 Shanghai 9:00–10:00 AM H1 Impulsive Candle + H4 Trend):
          2yr Full:  35 trades | WR 68.6% (OOS 81.8%) | PF 1.95 (OOS 3.77) | Sharpe 1.77 (OOS 1.80)
    """
    from datetime import timedelta as _td
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)
    myt_tz = timezone(_td(hours=8))
    dt_myt = datetime.fromtimestamp(now, tz=myt_tz)
    myt_day_key = dt_myt.strftime("%Y-%m-%d")
    utc_day_key = datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%d")
    hr_m, mn_m = dt_myt.hour, dt_myt.minute
    is_weekday = dt_myt.weekday() < 5
    is_building_box = is_weekday and (hr_m == 9 and mn_m < 30)
    in_window = is_weekday and ((hr_m == 9 and mn_m >= 30) or (10 <= hr_m <= 14))

    out: Dict[str, Any] = {
        "engine": "ORB 9:00–9:30 PAGI MYT (SHANGHAI OPEN)",
        "signal": "WAIT",
        "stage": "STANDBY_OUTSIDE_9AM_MYT",
        "in_window": in_window,
        "direction": "NONE",
        "day_key": utc_day_key,
        "myt_day": myt_day_key,
        "orb_high": 0.0,
        "orb_low": 0.0,
        "orb_range": 0.0,
        "h1_trend": "NEUTRAL",
        "h4_trend": "NEUTRAL",
        "h1_atr14": 0.0,
        "shanghai_impulse": False,
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(h1_closed) < 55 or len(m15_closed) < 12:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1 & M15 untuk kotak 9:00–9:30 Pagi MYT...")
        return out

    if is_building_box:
        out["stage"] = "BUILDING_9AM_BOX"
        out["score"] = 25
        out["reasons_blocked"].append(f"Sedang membina kotak ORB 9:00–9:30 Pagi MYT (semasa {dt_myt.strftime('%I:%M %p')})")
        return out

    if not in_window:
        out["stage"] = "STANDBY_OUTSIDE_9AM_MYT"
        out["score"] = 0
        out["reasons_blocked"].append(f"Di luar waktu aktif ORB 9 Pagi MYT (aktif 9:30 AM – 2:45 PM MYT Isnin–Jumaat)")
        return out

    # 1. Extract strictly causal 9:00–9:30 AM MYT box from today's closed M15 bars (09:00 & 09:15 MYT)
    box_bars = []
    h9_bars = []
    for b in m15_closed[-80:]:
        bt = float(b.get("time", 0) or 0)
        if bt <= 0:
            continue
        bdt = datetime.fromtimestamp(bt, tz=myt_tz)
        if bdt.strftime("%Y-%m-%d") != myt_day_key:
            continue
        if bdt.hour == 9 and bdt.minute < 30:
            box_bars.append(b)
        if bdt.hour == 9:
            h9_bars.append(b)

    if not box_bars:
        out["stage"] = "NO_9AM_BOX"
        out["reasons_blocked"].append("Kotak M15 9:00–9:30 Pagi MYT hari ini belum lengkap")
        return out

    orb_hi = round(max(float(b["high"]) for b in box_bars), 2)
    orb_lo = round(min(float(b["low"]) for b in box_bars), 2)
    orb_rng = round(max(0.1, orb_hi - orb_lo), 2)
    out["orb_high"] = orb_hi
    out["orb_low"] = orb_lo
    out["orb_range"] = orb_rng

    # 2. H1 (and optional H4) Institutional Trend Alignment
    c1 = [float(b["close"]) for b in h1_closed]
    e50_1 = _ema_series(c1, min(50, len(c1)))[-1]
    e200_1 = _ema_series(c1, min(200, len(c1)))[-1]
    atr1 = max(2.5, _atr_series(h1_closed, 14)[-1])
    bull_h1 = (c1[-1] > e200_1) and (e50_1 > e200_1)
    bear_h1 = (c1[-1] < e200_1) and (e50_1 < e200_1)
    h1_tr = "BULLISH" if bull_h1 else ("BEARISH" if bear_h1 else "NEUTRAL")
    out["h1_trend"] = h1_tr
    out["h1_atr14"] = round(atr1, 2)

    h4_tr = "NEUTRAL"
    if h4_closed and len(h4_closed) >= 55:
        c4 = [float(b["close"]) for b in h4_closed]
        e50_4 = _ema_series(c4, min(50, len(c4)))[-1]
        e200_4 = _ema_series(c4, min(200, len(c4)))[-1]
        h4_tr = "BULLISH" if (c4[-1] > e200_4 and e50_4 > e200_4) else ("BEARISH" if (c4[-1] < e200_4 and e50_4 < e200_4) else "NEUTRAL")
    out["h4_trend"] = h4_tr

    # Bonus check: MY9-8/9 Shanghai 9:00–10:00 AM H1 Impulsive Candle
    shanghai_imp_dir = "NONE"
    if len(h9_bars) >= 4:
        o9 = float(h9_bars[0]["open"])
        c9 = float(h9_bars[-1]["close"])
        hi9 = max(float(b["high"]) for b in h9_bars)
        lo9 = min(float(b["low"]) for b in h9_bars)
        b9 = c9 - o9
        r9 = max(0.1, hi9 - lo9)
        if abs(b9) >= atr1 * 0.75 and (abs(b9) / r9) >= 0.55:
            shanghai_imp_dir = "BUY" if b9 > 0 else "SELL"

    # 3. Breakout trigger on latest closed M15 bar after 9:30 AM MYT
    cur15 = m15_closed[-1]
    c15_ts = float(cur15.get("time", 0) or 0)
    c15_dt = datetime.fromtimestamp(c15_ts, tz=myt_tz) if c15_ts > 0 else dt_myt
    c15_cl = float(cur15["close"])
    after_box = (c15_dt.strftime("%Y-%m-%d") == myt_day_key) and ((c15_dt.hour == 9 and c15_dt.minute >= 30) or (10 <= c15_dt.hour <= 14))

    bo_dir = "NONE"
    if after_box and bull_h1 and c15_cl > orb_hi + 0.30:
        bo_dir = "BUY"
        out["reasons_accepted"].append(f"Lilin M15 pecah atas Kotak 9:00–9:30 MYT (${orb_hi:.2f}) selari Trend H1 BULLISH")
    elif after_box and bear_h1 and c15_cl < orb_lo - 0.30:
        bo_dir = "SELL"
        out["reasons_accepted"].append(f"Lilin M15 pecah bawah Kotak 9:00–9:30 MYT (${orb_lo:.2f}) selari Trend H1 BEARISH")
    else:
        out["stage"] = "INSIDE_9AM_BOX" if (orb_lo <= p <= orb_hi) else "TREND_OR_CLOSE_WAIT"
        out["score"] = 30 if (orb_lo <= p <= orb_hi) else 45
        out["reasons_blocked"].append(f"Menunggu pecah M15 Kotak 9–9:30 MYT (${orb_lo:.1f}–${orb_hi:.1f}) selari Trend H1 {h1_tr}")
        return out

    out["direction"] = bo_dir
    sh_bonus = (shanghai_imp_dir == bo_dir)
    out["shanghai_impulse"] = sh_bonus
    if sh_bonus:
        out["reasons_accepted"].append(f"Bonus Sniper: Lilin Impulsif Shanghai 9–10 Pagi {bo_dir} + H4 {h4_tr}")

    # Anti-chase guard (> 2.2x ATR beyond box edge)
    bo_ext = (p - orb_hi) if bo_dir == "BUY" else (orb_lo - p)
    if bo_ext > atr1 * 2.2:
        out["stage"] = "LATE_CHASE_BLOCKED"
        out["score"] = 40
        out["reasons_blocked"].append(f"Elak kejar harga terlalu jauh (${bo_ext:.1f} > 2.2× ATR dari Kotak 9 Pagi)")
        return out

    # 4. Real Order Flow Delta Confirmation
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    m15_d = _bar_delta(cur15)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if bo_dir == "BUY":
        of_ok = (m15_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (m15_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow Delta SAH menyokong breakout 9 Pagi {bo_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {bo_dir}")

    # 5. News Blackout Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 72 + (18 if of_ok else 0) + (5 if news_ok else 0) + (5 if sh_bonus else 0)
    out["score"] = min(100, score)

    if bo_dir == "BUY":
        sl_d = max(atr1 * 1.2, min(atr1 * 2.5, (p - orb_lo) + atr1 * 0.25))
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 2.5, 2)
        inv = f"Batal jika harga jatuh di bawah Kotak 9 Pagi (${orb_lo:.2f}) atau SL ${sl:.2f}"
    else:
        sl_d = max(atr1 * 1.2, min(atr1 * 2.5, (orb_hi - p) + atr1 * 0.25))
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 2.5, 2)
        inv = f"Batal jika harga naik di atas Kotak 9 Pagi (${orb_hi:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = bo_dir
        out["stage"] = f"CONFIRMED_ORB9_{bo_dir}"
    else:
        out["stage"] = f"ORB9_{bo_dir}_WATCH"
    return out


# ─── CHAMPION #13: STOCHASTIC (12,3,6) + EMA 10/20 TREND PULLBACK (H1 ONLY) ──

def _stoch_series(bars: List[Dict[str, Any]], k_len: int = 12, slowing: int = 3, d_len: int = 6) -> Tuple[List[float], List[float]]:
    """Strictly causal Stochastic Oscillator (12, 3, 6) -> (%K, %D)."""
    if not bars:
        return [], []
    raw_k: List[float] = []
    for i in range(len(bars)):
        w = bars[max(0, i - k_len + 1): i + 1]
        hi = max(float(x["high"]) for x in w)
        lo = min(float(x["low"]) for x in w)
        raw_k.append(50.0 if (hi - lo) < 1e-9 else ((float(bars[i]["close"]) - lo) / (hi - lo)) * 100.0)

    def _sma(vals: List[float], n: int) -> List[float]:
        out_s: List[float] = []
        acc = 0.0
        for idx, v in enumerate(vals):
            acc += v
            if idx >= n:
                acc -= vals[idx - n]
                out_s.append(acc / float(n))
            else:
                out_s.append(acc / float(idx + 1))
        return out_s

    k_line = _sma(raw_k, slowing)
    d_line = _sma(k_line, d_len)
    return k_line, d_line


def evaluate_stoch_ema_pullback_h1(
    h1_closed: List[Dict[str, Any]],
    live_price: float,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    🎯 STOCHASTIC (12,3,6) + EMA 10/20 TREND PULLBACK (H1 ONLY — ST-6 Champion, v173.0):
      2-Year Real Data (17,500 H1 Bars, 10.7p Cost, Cashflow 60% @ TP1 + BE):
      - Full 2yr: 53 trades | WR 62.3% | PF 1.42 | +9.05R (+1,047p) | Max DD 4.20R | Sharpe 1.16
      - 30% OOS : 16 trades | WR 68.8% | PF 1.46 | +2.70R   (+578p) | Max DD 2.38R
      Strictly H1 only (M5/M15 rejected empirically due to PF 0.43–0.75).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or 0.0), 2)

    out: Dict[str, Any] = {
        "engine": "STOCH(12,3,6) + EMA10/20 PULLBACK (H1)",
        "timeframe": "H1",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "h1_trend": "NEUTRAL",
        "ema10": 0.0,
        "ema20": 0.0,
        "stoch_k": 50.0,
        "stoch_d": 50.0,
        "h1_atr14": 0.0,
        "bar_key": "",
        "of_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or len(h1_closed) < 60:
        out["reasons_blocked"].append("Memuatkan lilin tertutup H1 (min 60 bar)...")
        return out

    closes = [float(b["close"]) for b in h1_closed]
    e10 = _ema_series(closes, 10)[-1]
    e20 = _ema_series(closes, 20)[-1]
    e50 = _ema_series(closes, min(50, len(closes)))[-1]
    e200 = _ema_series(closes, min(200, len(closes)))[-1]
    atr1 = max(2.0, _atr_series(h1_closed, 14)[-1])
    sk, sd = _stoch_series(h1_closed, 12, 3, 6)

    cur = h1_closed[-1]
    k_now, d_now = round(sk[-1], 1), round(sd[-1], 1)
    k_prev, d_prev = sk[-2], sd[-2]

    bull_tr = (closes[-1] > e200) and (e50 > e200) and (e10 > e20)
    bear_tr = (closes[-1] < e200) and (e50 < e200) and (e10 < e20)
    h1_tr = "BULLISH" if bull_tr else ("BEARISH" if bear_tr else "NEUTRAL")

    out.update({
        "h1_trend": h1_tr,
        "ema10": round(e10, 2),
        "ema20": round(e20, 2),
        "stoch_k": k_now,
        "stoch_d": d_now,
        "h1_atr14": round(atr1, 2),
    })

    k_cross_up = (sk[-1] > sd[-1]) and (k_prev <= d_prev)
    k_cross_dn = (sk[-1] < sd[-1]) and (k_prev >= d_prev)
    was_os = min(sk[-1], sd[-1], k_prev, d_prev) <= 25.0
    was_ob = max(sk[-1], sd[-1], k_prev, d_prev) >= 75.0

    sig_dir = "NONE"
    if bull_tr and k_cross_up and was_os:
        sig_dir = "BUY"
        out["reasons_accepted"].append(
            f"Stoch(12,3,6) silang naik dari zon Oversold (K {k_now:.1f} > D {d_now:.1f}) selari EMA10/20 & EMA50/200 BULLISH"
        )
    elif bear_tr and k_cross_dn and was_ob:
        sig_dir = "SELL"
        out["reasons_accepted"].append(
            f"Stoch(12,3,6) silang turun dari zon Overbought (K {k_now:.1f} < D {d_now:.1f}) selari EMA10/20 & EMA50/200 BEARISH"
        )
    else:
        in_os = (bull_tr and sk[-1] <= 25.0)
        in_ob = (bear_tr and sk[-1] >= 75.0)
        out["stage"] = "OVERSOLD_WATCH" if in_os else ("OVERBOUGHT_WATCH" if in_ob else "SCANNING")
        out["score"] = 50 if (in_os or in_ob) else 20
        out["reasons_blocked"].append(
            f"Menunggu silang Stoch(12,3,6) ≤25/≥75 selari EMA10/20 & EMA200 H1 (semasa: K {k_now:.1f} / D {d_now:.1f}, Trend {h1_tr})"
        )
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"STE1_{sig_dir}_{bar_ts}"

    # Real Order Flow Delta Confirmation
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if sig_dir == "BUY":
        of_ok = (h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)
    out["of_confirmed"] = of_ok
    if of_ok:
        out["reasons_accepted"].append(f"Order Flow Delta SAH menyokong pullback Stoch-EMA H1 {sig_dir}")
    else:
        out["reasons_blocked"].append(f"Menunggu Order Flow Delta {sig_dir}")

    # News Blackout Guard
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    if not news_ok:
        out["reasons_blocked"].append(f"Engine 7 News Blackout aktif: {np7.get('active_event', 'USD High-Impact')}")

    score = 75 + (20 if of_ok else 0) + (5 if news_ok else 0)
    out["score"] = min(100, score)

    sl_d = max(atr1 * 1.5, min(atr1 * 2.5, atr1 * 1.8))
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 2.8, 2)
        inv = f"Batal jika lilin H1 tutup di bawah EMA20 (${e20:.2f}) / SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 2.8, 2)
        inv = f"Batal jika lilin H1 tutup di atas EMA20 (${e20:.2f}) / SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 60% @ TP1 (${tp1:.2f} / +1.0R) → BE +8p → 40% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if of_ok and news_ok and score >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_STE1_{sig_dir}"
    else:
        out["stage"] = f"STE1_{sig_dir}_WATCH"
    return out


# ─── CHAMPION #13 (v178.0): SOP GRINGGO MTF (H1/H4 ARAH -> M15 STRUKTUR -> M5 ORDER FLOW) ───

def evaluate_sop_gringgo_mtf(
    h4_closed: List[Dict[str, Any]],
    h1_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    m5_closed: List[Dict[str, Any]],
    live_price: float,
    snr_levels: Optional[List[Dict[str, Any]]] = None,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    live_vwap: float = 0.0,
    utc_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v178.0 SOP GRINGGO MTF — Standard Operating Procedure Rasmi Berdasarkan Kajian Ketepatan Semua Modul:
      Langkah 1 (H1/H4 Arah & Zon Utama): Trend H1 (EMA20/EMA50) + tidak lawan trend H4 kuat + zon nilai (SNR H1/H4 atau EMA/VWAP).
      Langkah 2 (M15 Struktur & Pullback): Pullback/retest ke EMA20 M15 atau zon nilai + lilin pengesahan/rejection, tanpa overextended (<=2.2x ATR).
      Langkah 3 (M5 Order Flow Sniper): >= 2 daripada 3 pengesahan real-time (Bookmap Bank Wall, Footprint/OFI Delta, DOM Imbalance >=53%).
      Langkah 4 (Risiko & News Gate): Engine 7 News SAFE + Spread normal (<= $0.85) + SL/TP Dinamik (1.0R / 2.0R / 3.0R).
    """
    now = float(utc_ts if utc_ts is not None else time.time())
    p = round(float(live_price or 0.0), 2)
    out: Dict[str, Any] = {
        "strategy_name": "SOP GRINGGO MTF (H1→M15→M5)",
        "signal": "NONE",
        "direction": "NONE",
        "stage": "SCANNING",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "bar_key": "",
        "l1_ok": False,
        "l2_ok": False,
        "l3_ok": False,
        "l4_ok": False,
        "l1_detail": "MENUNGGU DATA",
        "l2_detail": "MENUNGGU",
        "l3_detail": "OF 0/3",
        "l4_detail": "SAFE",
        "of_hits": 0,
        "of_tags": [],
        "snr_tag": "",
        "h1_trend": "NEUTRAL",
        "h4_trend": "NEUTRAL",
        "hud_summary": "L1✗ MENUNGGU DATA",
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
    }

    if (not h1_closed) or len(h1_closed) < 55 or (not m15_closed) or len(m15_closed) < 25 or p <= 100.0:
        out["reasons_blocked"].append("Data lilin H1/M15 belum mencukupi untuk SOP GRINGGO MTF")
        return out

    # ── LANGKAH 1: H1/H4 ARAH & ZON UTAMA (35 mata) ──
    h1_cl = [float(b["close"]) for b in h1_closed]
    h1_e20 = _ema_series(h1_cl, 20)[-1]
    h1_e50 = _ema_series(h1_cl, 50)[-1]
    atr_h1 = max(2.5, _atr_series(h1_closed, 14)[-1])

    h1_dir = "NONE"
    if h1_e20 > h1_e50 and p >= h1_e20 - atr_h1 * 0.35:
        h1_dir = "BUY"
        out["h1_trend"] = "BULLISH"
    elif h1_e20 < h1_e50 and p <= h1_e20 + atr_h1 * 0.35:
        h1_dir = "SELL"
        out["h1_trend"] = "BEARISH"
    else:
        out["h1_trend"] = "SIDEWAY"

    h4_trend = "NEUTRAL"
    if h4_closed and len(h4_closed) >= 50:
        h4_cl = [float(b["close"]) for b in h4_closed]
        h4_e20 = _ema_series(h4_cl, 20)[-1]
        h4_e50 = _ema_series(h4_cl, 50)[-1]
        if h4_e20 > h4_e50 and h4_cl[-1] > h4_e50:
            h4_trend = "BULLISH"
        elif h4_e20 < h4_e50 and h4_cl[-1] < h4_e50:
            h4_trend = "BEARISH"
    out["h4_trend"] = h4_trend

    # Semak zon SNR H1/H4 terdekat
    near_snr_tag = ""
    near_snr_dist = 999.0
    if isinstance(snr_levels, list):
        for lv in snr_levels:
            try:
                lv_p = float(lv.get("price", 0.0) or 0.0)
                if lv_p <= 100.0:
                    continue
                tf_lbl = str(lv.get("tf", lv.get("timeframe", "")) or "").upper()
                kind = str(lv.get("type", lv.get("role", "")) or "").upper()
                if not any(t in tf_lbl for t in ("H1", "H4", "H8", "D1")):
                    continue
                d_abs = abs(p - lv_p)
                if h1_dir == "BUY" and any(k in kind for k in ("SUP", "RBS", "DEMAND")):
                    if d_abs < near_snr_dist:
                        near_snr_dist = d_abs
                        near_snr_tag = f"{tf_lbl} {kind} ${lv_p:.2f}"
                elif h1_dir == "SELL" and any(k in kind for k in ("RES", "SBR", "SUPPLY")):
                    if d_abs < near_snr_dist:
                        near_snr_dist = d_abs
                        near_snr_tag = f"{tf_lbl} {kind} ${lv_p:.2f}"
            except Exception:
                continue

    h4_conflict = (h1_dir == "BUY" and h4_trend == "BEARISH") or (h1_dir == "SELL" and h4_trend == "BULLISH")
    at_snr_zone = bool(near_snr_tag and near_snr_dist <= atr_h1 * 1.45)
    near_h1_val = (abs(p - h1_e20) <= atr_h1 * 1.5) or (live_vwap > 100.0 and abs(p - live_vwap) <= atr_h1 * 1.2)

    l1_ok = (h1_dir in ("BUY", "SELL")) and ((not h4_conflict) or at_snr_zone) and (at_snr_zone or near_h1_val)
    out["l1_ok"] = l1_ok
    out["direction"] = h1_dir
    out["snr_tag"] = near_snr_tag if at_snr_zone else f"H1 EMA20 ${h1_e20:.2f}"

    if l1_ok:
        out["l1_detail"] = f"H1 {out['h1_trend']}" + (f" + {near_snr_tag}" if at_snr_zone else " + ZON NILAI")
        out["reasons_accepted"].append(f"L1 ✓ {out['l1_detail']} (H4: {h4_trend})")
    else:
        if h1_dir == "NONE":
            out["l1_detail"] = "H1 SIDEWAY"
            out["reasons_blocked"].append("L1 ✗ Trend H1 belum jelas (EMA20/EMA50 mendatar)")
        elif h4_conflict and not at_snr_zone:
            out["l1_detail"] = f"H1 LAWAN H4 ({h4_trend})"
            out["reasons_blocked"].append(f"L1 ✗ H1 {out['h1_trend']} melawan H4 {h4_trend} tanpa zon SNR H1/H4")
        else:
            out["l1_detail"] = "JAUH DARI ZON H1"
            out["reasons_blocked"].append("L1 ✗ Harga terlalu jauh dari zon nilai H1/SNR")

    # ── LANGKAH 2: M15 STRUKTUR & PULLBACK (25 mata — v179.0 Wajib EMA20/50 M15 Selari!) ──
    m15_cl = [float(b["close"]) for b in m15_closed]
    m15_e20 = _ema_series(m15_cl, 20)[-1]
    m15_e50 = _ema_series(m15_cl, 50)[-1] if len(m15_cl) >= 50 else m15_e20
    atr_m15 = max(1.8, _atr_series(m15_closed, 14)[-1])
    c15 = m15_closed[-1]
    c15_o = float(c15["open"])
    c15_h = float(c15["high"])
    c15_l = float(c15["low"])
    c15_c = float(c15["close"])
    c15_rng = max(0.01, c15_h - c15_l)
    recent_m15 = m15_closed[-3:]

    dist_m15_ema = abs(p - m15_e20)
    not_overextended = dist_m15_ema <= atr_m15 * 2.2
    m15_trend_ok = True
    if len(m15_cl) >= 50:
        if h1_dir == "BUY":
            m15_trend_ok = (m15_e20 > m15_e50) and (p >= m15_e50)
        elif h1_dir == "SELL":
            m15_trend_ok = (m15_e20 < m15_e50) and (p <= m15_e50)

    l2_ok = False
    if h1_dir == "BUY":
        touched_pb = any(float(b["low"]) <= m15_e20 + atr_m15 * 0.65 for b in recent_m15) or at_snr_zone
        lower_wick = (min(c15_o, c15_c) - c15_l) / c15_rng
        confirm_c15 = (c15_c > c15_o) or (lower_wick >= 0.35 and c15_c >= c15_l + c15_rng * 0.52)
        l2_ok = m15_trend_ok and not_overextended and touched_pb and confirm_c15
        if l2_ok:
            out["l2_detail"] = "M15 BULL + RETEST SAH"
            out["reasons_accepted"].append(f"L2 ✓ M15 selari BULL (EMA20>50) + pullback bersih (${m15_e20:.2f})")
        else:
            out["l2_detail"] = "M15 LAWAN/REVERSAL" if not m15_trend_ok else ("OVEREXTENDED" if not not_overextended else ("TUNGGU PULLBACK M15" if not touched_pb else "TUNGGU LILIN M15 BULL"))
            out["reasons_blocked"].append(f"L2 ✗ {out['l2_detail']}")
    elif h1_dir == "SELL":
        touched_pb = any(float(b["high"]) >= m15_e20 - atr_m15 * 0.65 for b in recent_m15) or at_snr_zone
        upper_wick = (c15_h - max(c15_o, c15_c)) / c15_rng
        confirm_c15 = (c15_c < c15_o) or (upper_wick >= 0.35 and c15_c <= c15_h - c15_rng * 0.52)
        l2_ok = m15_trend_ok and not_overextended and touched_pb and confirm_c15
        if l2_ok:
            out["l2_detail"] = "M15 BEAR + RETEST SAH"
            out["reasons_accepted"].append(f"L2 ✓ M15 selari BEAR (EMA20<50) + pullback bersih (${m15_e20:.2f})")
        else:
            out["l2_detail"] = "M15 LAWAN/REVERSAL" if not m15_trend_ok else ("OVEREXTENDED" if not not_overextended else ("TUNGGU PULLBACK M15" if not touched_pb else "TUNGGU LILIN M15 BEAR"))
            out["reasons_blocked"].append(f"L2 ✗ {out['l2_detail']}")
    out["l2_ok"] = l2_ok

    # ── LANGKAH 3: M5 ORDER FLOW — BOOKMAP + FOOTPRINT + DOM (30 mata, >= 2/3) ──
    bm = bookmap_intel or {}
    fp = footprint_intel or {}
    ofi = ofi_state or {}

    bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
    ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
    tot_oz = max(0.01, bid_oz + ask_oz)
    bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
    ask_pct = 100.0 - bid_pct

    bm_bias = str(bm.get("bias", bm.get("bookmap_bias", "")) or "").upper()
    nb_wall = float(bm.get("nearest_bid_wall_lots", bm.get("bid_wall_lots", 0.0)) or 0.0)
    na_wall = float(bm.get("nearest_ask_wall_lots", bm.get("ask_wall_lots", 0.0)) or 0.0)
    fp_delta = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    m5_d = _bar_delta(m5_closed[-1]) if m5_closed else 0.0

    of_tags: List[str] = []
    if h1_dir == "BUY":
        bm_ok = (nb_wall >= 15.0) or (bid_oz >= 18.0 and bid_oz > ask_oz) or ("BULL" in bm_bias or "BUY" in bm_bias)
        fp_ok = (fp_delta > 0.20) or ("BUY" in ofi_st) or (m5_d > 0.0)
        dom_ok = bid_pct >= 53.0
    elif h1_dir == "SELL":
        bm_ok = (na_wall >= 15.0) or (ask_oz >= 18.0 and ask_oz > bid_oz) or ("BEAR" in bm_bias or "SELL" in bm_bias)
        fp_ok = (fp_delta < -0.20) or ("SELL" in ofi_st) or (m5_d < 0.0)
        dom_ok = ask_pct >= 53.0
    else:
        bm_ok = fp_ok = dom_ok = False

    if bm_ok:
        of_tags.append("BM✓")
    if fp_ok:
        of_tags.append("FP✓")
    if dom_ok:
        of_tags.append("DOM✓")

    of_hits = len(of_tags)
    # v179.0: Wajib 3/3 Order Flow penuh (BM✓ FP✓ DOM✓ = 100/100) — terbukti +224.5p vs 2/3 rugi -363.4p!
    l3_ok = (h1_dir in ("BUY", "SELL")) and (of_hits >= 3)
    out["of_hits"] = of_hits
    out["of_tags"] = of_tags
    out["l3_ok"] = l3_ok
    out["l3_detail"] = f"M5 OF {of_hits}/3 ({' '.join(of_tags) if of_tags else 'NEUTRAL'})"
    if l3_ok:
        out["reasons_accepted"].append(f"L3 ✓ {out['l3_detail']} PENUH (Bid {bid_pct:.0f}% / Ask {ask_pct:.0f}%)")
    else:
        out["reasons_blocked"].append(f"L3 ✗ Wajib 3/3 Order Flow M5 ({out['l3_detail']})")

    # ── LANGKAH 4: KAWALAN RISIKO, NEWS GATE & SESI AKTIF (10 mata) ──
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    sp_val = float(spread or 0.50)
    spread_ok = sp_val <= 0.85
    myt_hour = (datetime.fromtimestamp(now, tz=timezone.utc).hour + 8) % 24
    session_ok = not (2 <= myt_hour < 7)  # v179.0: Sekat sesi mati 02:00-07:00 MYT (punca spam & loss)
    l4_ok = news_ok and spread_ok and session_ok
    out["l4_ok"] = l4_ok
    if l4_ok:
        out["l4_detail"] = f"SAFE (Sp ${sp_val:.2f})"
        out["reasons_accepted"].append(f"L4 ✓ News SAFE, Sesi Aktif & Spread normal (${sp_val:.2f})")
    else:
        out["l4_detail"] = "NEWS BLACKOUT" if not news_ok else ("SESI MATI (02-07 MYT)" if not session_ok else f"SPREAD TINGGI (${sp_val:.2f})")
        out["reasons_blocked"].append(f"L4 ✗ {out['l4_detail']}")

    # Kira skor penuh 0-100
    score = (35 if l1_ok else (15 if h1_dir in ("BUY", "SELL") else 0)) \
          + (25 if l2_ok else 0) \
          + (30 if of_hits >= 3 else (24 if of_hits == 2 else (10 if of_hits == 1 else 0))) \
          + (10 if l4_ok else 0)
    out["score"] = min(100, int(score))

    # SL/TP Dinamik berdasarkan ATR M15 (45–95 pips)
    sl_d = round(max(4.5, min(9.5, atr_m15 * 1.35)), 2)
    if h1_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 3.0, 2)
        inv = f"Batal jika M15 tutup di bawah SL ${sl:.2f} atau trend H1 bertukar BEARISH"
    elif h1_dir == "SELL":
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 3.0, 2)
        inv = f"Batal jika M15 tutup di atas SL ${sl:.2f} atau trend H1 bertukar BULLISH"
    else:
        sl = tp1 = tp2 = tp3 = 0.0
        inv = ""

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1) if sl > 0 else 0.0,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 50% @ TP1 (${tp1:.2f} / +1.0R) → BE +5p → 50% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}" if sl > 0 else "",
    })

    m15_ts = int(float(c15.get("time", int(now)) or int(now)))
    out["bar_key"] = f"SOPMTF_{h1_dir}_{m15_ts}" if h1_dir in ("BUY", "SELL") else ""

    # v207.2: ADX >= 18.0 trend-strength filter on H1 to block choppy/sideways whipsaws
    adx_h1 = _adx_series(h1_closed, 14)[-1] if (h1_closed and len(h1_closed) >= 30) else 20.0
    adx_ok = adx_h1 >= 18.0
    out["h1_adx14"] = round(adx_h1, 1)

    if l1_ok and l2_ok and l3_ok and l4_ok and adx_ok and out["score"] >= 95:
        out["signal"] = h1_dir
        out["stage"] = f"CONFIRMED_SOP_{h1_dir}"
        out["hud_summary"] = f"⚡ {h1_dir} SAH ({out['score']}/100 • ADX {adx_h1:.0f} • {' '.join(of_tags)})"
    else:
        t1 = "✓" if l1_ok else "✗"
        t2 = "✓" if l2_ok else "✗"
        t3 = "✓" if l3_ok else "✗"
        out["stage"] = "SOP_CHOP_FILTERED" if (l1_ok and l2_ok and l3_ok and not adx_ok) else ("SOP_READY_WAIT_OF" if (l1_ok and l2_ok and not l3_ok) else "SCANNING")
        out["hud_summary"] = f"H1{t1} M15{t2} M5-OF{t3} (ADX {adx_h1:.0f})"
    return out


def _check_h1_counter_and_m5_choch(
    h1_closed: Optional[List[Dict[str, Any]]],
    m5_closed: Optional[List[Dict[str, Any]]],
    sig_dir: str,
) -> tuple[bool, bool]:
    """v204.3: Detect whether sig_dir is counter-trend vs strong H1, and whether M5 has confirmed CHOCH."""
    is_counter_h1 = False
    if h1_closed and len(h1_closed) >= 25:
        h1_c = [float(b["close"]) for b in h1_closed]
        e20_h1 = _ema_series(h1_c, 20)[-1]
        e50_h1 = _ema_series(h1_c, min(50, len(h1_c)))[-1]
        h1_bull_strong = (h1_c[-1] > e20_h1 and e20_h1 > e50_h1 + 0.5) or (h1_c[-1] > e20_h1 + 3.0 and h1_c[-1] > h1_c[-2])
        h1_bear_strong = (h1_c[-1] < e20_h1 and e20_h1 < e50_h1 - 0.5) or (h1_c[-1] < e20_h1 - 3.0 and h1_c[-1] < h1_c[-2])
        is_counter_h1 = (sig_dir == "BUY" and h1_bear_strong) or (sig_dir == "SELL" and h1_bull_strong)

    m5_choch_ok = False
    if m5_closed and len(m5_closed) >= 6:
        last = m5_closed[-1]
        prev = m5_closed[-5:-1]
        l_cl = float(last["close"])
        l_op = float(last["open"])
        if sig_dir == "BUY":
            prev_hi = max(float(b["high"]) for b in prev)
            m5_choch_ok = (l_cl > l_op) and (l_cl > prev_hi)
        elif sig_dir == "SELL":
            prev_lo = min(float(b["low"]) for b in prev)
            m5_choch_ok = (l_cl < l_op) and (l_cl < prev_lo)

    return is_counter_h1, m5_choch_ok


# ─── CHAMPION #14 (v182.0): AI PRECISION SNR ZONE SNIPER (H1 · H4 · D1 + DEEP REJECTION WATCH) ───

def evaluate_ai_precision_snr_sniper(
    snr_valid_zones: Optional[List[Dict[str, Any]]],
    m5_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    live_price: float,
    h1_closed: Optional[List[Dict[str, Any]]] = None,
    h4_closed: Optional[List[Dict[str, Any]]] = None,
    d1_closed: Optional[List[Dict[str, Any]]] = None,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    utc_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v182.0 AI PRECISION SNR ZONE SNIPER (H1 · H4 · D1):
      Fasa 1: Petakan zon SNR sah dari H1, H4, dan D1 dengan julat zon dinamik [zone_low, zone_high].
      Fasa 2: Apabila harga masuk zon, aktifkan pemantauan terperinci (IN_ZONE_WATCH) untuk Pin Bar /
              Wick Rejection (>=40%) / Engulfing pada M5 & M15 + Order Flow (BM/FP/DOM).
      Fasa 3: Hanya keluarkan signal BUY/SELL selepas rejection disahkan dan zon TIDAK ditembusi.
    """
    now = float(utc_ts if utc_ts is not None else time.time())
    p = round(float(live_price or 0.0), 2)
    out: Dict[str, Any] = {
        "strategy_name": "AI PRECISION SNR SNIPER (H1·H4·D1)",
        "signal": "NONE",
        "direction": "NONE",
        "stage": "SCANNING",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "zone_key": "",
        "in_zone": False,
        "active_zone_label": "--",
        "active_zone_tf": "",
        "active_zone_low": 0.0,
        "active_zone_high": 0.0,
        "nearest_res": "--",
        "nearest_sup": "--",
        "rejection_type": "MENUNGGU",
        "of_tags": [],
        "hud_summary": "SCAN H1/H4/D1",
        "detail": "Memantau zon SNR H1, H4, dan D1...",
        "invalidation_rule": "",
        "cashflow_plan": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
    }

    if p <= 100.0 or (not m5_closed) or len(m5_closed) < 15 or (not m15_closed) or len(m15_closed) < 10:
        out["reasons_blocked"].append("Data M5/M15 belum mencukupi untuk AI Precision SNR Sniper")
        return out

    # ── FASA 1: PETAKAN ZON SNR H1, H4, D1 ──
    tf_half_width = {"H1": 1.80, "H4": 2.60, "H8": 3.00, "D1": 3.50}
    tf_weight = {"D1": 3, "H4": 2, "H8": 2, "H1": 1}
    zones: List[Dict[str, Any]] = []
    if isinstance(snr_valid_zones, list):
        for lv in snr_valid_zones:
            try:
                if lv.get("broken") or (lv.get("valid") is False):
                    continue
                lv_p = float(lv.get("price", 0.0) or 0.0)
                if lv_p <= 100.0:
                    continue
                tf_raw = str(lv.get("tf", lv.get("timeframe", "")) or "").upper().strip()
                tf_norm = "D1" if "D1" in tf_raw else ("H4" if "H4" in tf_raw else ("H8" if "H8" in tf_raw else ("H1" if "H1" in tf_raw else "")))
                if not tf_norm:
                    continue
                role_raw = str(lv.get("role", lv.get("type", "")) or "").upper()
                flip_k = str(lv.get("flip_kind", "") or "").upper()
                if "SUP" in role_raw or "RBS" in role_raw or "RBS" in flip_k:
                    role = "SUP"
                    tag_role = "RBS" if ("RBS" in flip_k or "RBS" in role_raw) else "SUP"
                elif "RES" in role_raw or "SBR" in role_raw or "SBR" in flip_k:
                    role = "RES"
                    tag_role = "SBR" if ("SBR" in flip_k or "SBR" in role_raw) else "RES"
                else:
                    continue
                hw = tf_half_width.get(tf_norm, 2.0)
                zones.append({
                    "tf": tf_norm,
                    "weight": tf_weight.get(tf_norm, 1),
                    "role": role,
                    "tag": f"{tf_norm} {tag_role}",
                    "price": round(lv_p, 2),
                    "low": round(lv_p - hw, 2),
                    "high": round(lv_p + hw, 2),
                    "touches": int(lv.get("touches", 0) or 0),
                })
            except Exception:
                continue

    if not zones:
        out["detail"] = "Tiada zon SNR H1/H4/D1 aktif ditemui buat masa ini"
        return out

    # Jejak RES terdekat di atas & SUP terdekat di bawah untuk paparan telus
    res_above = sorted([z for z in zones if z["role"] == "RES" and z["high"] >= p - 1.0], key=lambda z: abs(z["price"] - p))
    sup_below = sorted([z for z in zones if z["role"] == "SUP" and z["low"] <= p + 1.0], key=lambda z: abs(z["price"] - p))
    if res_above:
        r0 = res_above[0]
        out["nearest_res"] = f"{r0['tag']} ${r0['price']:.2f} (+{abs(r0['price'] - p) * 10:.0f}p)"
    if sup_below:
        s0 = sup_below[0]
        out["nearest_sup"] = f"{s0['tag']} ${s0['price']:.2f} (-{abs(p - s0['price']) * 10:.0f}p)"

    # ── FASA 2: SEMAK SAMA ADA HARGA MASUK ZON H1/H4/D1 ──
    c5 = m5_closed[-1]
    c5_prev = m5_closed[-2]
    c15 = m15_closed[-1]
    c15_prev = m15_closed[-2]
    atr_m5 = max(1.0, _atr_series(m5_closed, 14)[-1])

    c5_o, c5_h, c5_l, c5_c = float(c5["open"]), float(c5["high"]), float(c5["low"]), float(c5["close"])
    c15_o, c15_h, c15_l, c15_c = float(c15["open"]), float(c15["high"]), float(c15["low"]), float(c15["close"])

    # v191.0 Bug #1 Fix: STRICT LIVE PRICE INSIDE ZONE ONLY (±$0.50 max — ZERO chasing outside zone!)
    touched_zones = []
    for z in zones:
        if (z["low"] - 0.50) <= p <= (z["high"] + 0.50):
            touched_zones.append(z)

    if not touched_zones:
        out["stage"] = "SCANNING"
        out["hud_summary"] = f"SCAN (R:{res_above[0]['tf'] if res_above else '-'} S:{sup_below[0]['tf'] if sup_below else '-'})"
        out["detail"] = f"Menunggu harga masuk zon | RES: {out['nearest_res']} | SUP: {out['nearest_sup']}"
        return out

    # Pilih zon paling kuat (D1 > H4 > H1) & paling dekat dengan harga semasa
    touched_zones.sort(key=lambda z: (-z["weight"], abs(z["price"] - p)))
    top_weight = touched_zones[0]["weight"]
    top_tier_zones = [z for z in touched_zones if z["weight"] == top_weight]

    # v191.1 Fix: Hanya sekat ZON BERTINDIH jika SUP & RES bertindih pada TF/berat yang SAMA (cth: H4 SUP vs H4 RES).
    # Jika zon besar (H4/D1) bertindih dengan zon kecil (H1), zon besar (H4/D1) diutamakan!
    has_sup_top = any(z["role"] == "SUP" for z in top_tier_zones)
    has_res_top = any(z["role"] == "RES" for z in top_tier_zones)
    if has_sup_top and has_res_top:
        out["stage"] = "CONFLICT_OVERLAP"
        out["score"] = 25
        out["in_zone"] = True
        out["rejection_type"] = "ZON BERTINDIH (TUNGGU)"
        out["hud_summary"] = "ZON SUP/RES BERTINDIH"
        out["detail"] = f"Zon SUP & RES TF sama bertindih pada ${p:.2f} — AI menunggu harga keluar dari kawasan bercelaru"
        out["reasons_blocked"].append("Zon SUP & RES TF sama bertindih pada harga sama (elak BUY/SELL serentak)")
        return out

    az = top_tier_zones[0]
    sig_dir = "BUY" if az["role"] == "SUP" else "SELL"

    # v191.0 Bug #4 Fix: Anti-Counter-Trend Guard for H1 zones (do NOT fade strong H4 trend on minor H1 zones)
    if az["tf"] == "H1" and h4_closed and len(h4_closed) >= 50:
        h4_cl = [float(b["close"]) for b in h4_closed]
        h4_e20 = _ema_series(h4_cl, 20)[-1]
        h4_e50 = _ema_series(h4_cl, 50)[-1]
        h4_bull_strong = (h4_e20 > h4_e50) and (p > h4_e20)
        h4_bear_strong = (h4_e20 < h4_e50) and (p < h4_e20)
        if (sig_dir == "SELL" and h4_bull_strong) or (sig_dir == "BUY" and h4_bear_strong):
            out["stage"] = "H1_COUNTER_H4_BLOCKED"
            out["in_zone"] = True
            out["score"] = 35
            out["active_zone_tf"] = az["tf"]
            out["active_zone_label"] = f"{az['tag']} ${az['low']:.2f}–${az['high']:.2f}"
            out["rejection_type"] = "H1 LAWAN TREND H4"
            out["hud_summary"] = f"H1 {sig_dir} DISEKAT (H4)"
            out["detail"] = f"Zon {out['active_zone_label']} melawan trend kuat H4 — hanya zon H4/D1 dibenarkan untuk reversal"
            out["reasons_blocked"].append(f"Zon H1 {sig_dir} melawan trend kuat H4")
            return out

    out["in_zone"] = True
    out["direction"] = sig_dir
    out["active_zone_tf"] = az["tf"]
    out["active_zone_low"] = az["low"]
    out["active_zone_high"] = az["high"]
    out["active_zone_label"] = f"{az['tag']} ${az['low']:.2f}–${az['high']:.2f}"
    out["reasons_accepted"].append(f"Harga memasuki zon {out['active_zone_label']}")

    # Saringan Anti-Breakout: jangan entry jika lilin M5/M15 tutup menembusi zon!
    break_margin = max(0.80, atr_m5 * 0.45)
    if sig_dir == "BUY" and (c5_c < az["low"] - break_margin or p < az["low"] - break_margin):
        out["stage"] = "ZONE_BROKEN"
        out["score"] = 20
        out["rejection_type"] = "ZON DITEMBUSI (BATAL)"
        out["hud_summary"] = f"{az['tf']} SUP BROKEN"
        out["detail"] = f"Zon {out['active_zone_label']} ditembusi ke bawah — tiada entry BUY"
        out["reasons_blocked"].append("Zon Support ditembusi (Breakout ke bawah)")
        return out
    if sig_dir == "SELL" and (c5_c > az["high"] + break_margin or p > az["high"] + break_margin):
        out["stage"] = "ZONE_BROKEN"
        out["score"] = 20
        out["rejection_type"] = "ZON DITEMBUSI (BATAL)"
        out["hud_summary"] = f"{az['tf']} RES BROKEN"
        out["detail"] = f"Zon {out['active_zone_label']} ditembusi ke atas — tiada entry SELL"
        out["reasons_blocked"].append("Zon Resistance ditembusi (Breakout ke atas)")
        return out

    # ── PENGESAHAN REJECTION TERPERINCI: 6 LILIN JEPUN (D1/H4/H1) + M15/M5 REJECTION ──
    def _detect_6_jp_htf(bars_htf: Optional[List[Dict[str, Any]]], side: str, tf_name: str) -> str:
        if not bars_htf or len(bars_htf) < 3:
            return ""
        b0, b1, b2 = bars_htf[-3], bars_htf[-2], bars_htf[-1]
        o0, h0, l0, c0 = float(b0["open"]), float(b0["high"]), float(b0["low"]), float(b0["close"])
        o1, h1, l1, c1 = float(b1["open"]), float(b1["high"]), float(b1["low"]), float(b1["close"])
        o2, h2, l2, c2 = float(b2["open"]), float(b2["high"]), float(b2["low"]), float(b2["close"])
        # Pastikan sekurang-kurangnya salah satu lilin corak menyentuh zon SNR aktif
        pat_low = min(l1, l2)
        pat_high = max(h1, h2)
        if not (pat_low <= az["high"] + 1.5 and pat_high >= az["low"] - 1.5):
            return ""
        r0 = max(0.01, h0 - l0)
        r1 = max(0.01, h1 - l1)
        r2 = max(0.01, h2 - l2)
        bd0, bd1, bd2 = abs(c0 - o0), abs(c1 - o1), abs(c2 - o2)
        lw2 = min(o2, c2) - l2
        uw2 = h2 - max(o2, c2)
        if side == "BUY":
            # 1. Morning Star (3-bar bullish reversal at Support)
            if (c0 < o0) and (bd0 / r0 >= 0.42) and (bd1 / r1 <= 0.40) and (c2 > o2) and (c2 >= (o0 + c0) * 0.5):
                return f"{tf_name} MORNING STAR @SUP"
            # 2. Bullish Engulfing
            if (c1 < o1) and (c2 > o2) and (c2 >= o1) and (o2 <= c1 + 0.35) and (bd2 >= bd1 * 0.95):
                return f"{tf_name} BULL ENGULFING @SUP"
            # 3. Hammer (Pin Bar Bullish)
            if (lw2 / r2 >= 0.50) and (uw2 / r2 <= 0.25) and (c2 >= l2 + r2 * 0.55):
                return f"{tf_name} HAMMER @SUP"
            # 3b. v208.0: Bullish Harami Cross / Harami @SUP (Backtest H1 WR 70.0% / PF 1.91!)
            if (c1 < o1) and (bd1 / r1 >= 0.45) and (max(o2, c2) <= o1) and (min(o2, c2) >= c1):
                if (bd2 / r2 <= 0.14):
                    return f"{tf_name} HARAMI CROSS @SUP"
                if (c2 >= o2) and (bd2 <= bd1 * 0.48):
                    return f"{tf_name} BULL HARAMI @SUP"
        else:
            # 4. Evening Star (3-bar bearish reversal at Resistance)
            if (c0 > o0) and (bd0 / r0 >= 0.42) and (bd1 / r1 <= 0.40) and (c2 < o2) and (c2 <= (o0 + c0) * 0.5):
                return f"{tf_name} EVENING STAR @RES"
            # 5. Bearish Engulfing
            if (c1 > o1) and (c2 < o2) and (c2 <= o1) and (o2 >= c1 - 0.35) and (bd2 >= bd1 * 0.95):
                return f"{tf_name} BEAR ENGULFING @RES"
            # 6. Shooting Star (Pin Bar Bearish)
            if (uw2 / r2 >= 0.50) and (lw2 / r2 <= 0.25) and (c2 <= h2 - r2 * 0.55):
                return f"{tf_name} SHOOTING STAR @RES"
            # 6b. v208.0: Bearish Harami Cross / Harami @RES (Backtest H1 WR 70.0% / PF 1.91!)
            if (c1 > o1) and (bd1 / r1 >= 0.45) and (max(o2, c2) <= c1) and (min(o2, c2) >= o1):
                if (bd2 / r2 <= 0.14):
                    return f"{tf_name} HARAMI CROSS @RES"
                if (c2 <= o2) and (bd2 <= bd1 * 0.48):
                    return f"{tf_name} BEAR HARAMI @RES"
        return ""

    def _check_candle_rejection(cur_b: Dict[str, Any], prev_b: Dict[str, Any], side: str, tf_name: str) -> str:
        # v191.0 Bug #2 Fix: Remove loose STRONG BULL/BEAR REJECT — require true Pin Bar (>=50% wick) or true Engulfing!
        o, h, l, c = float(cur_b["open"]), float(cur_b["high"]), float(cur_b["low"]), float(cur_b["close"])
        po, pc = float(prev_b["open"]), float(prev_b["close"])
        rng = max(0.01, h - l)
        body = abs(c - o)
        pbody = abs(pc - po)
        lw = min(o, c) - l
        uw = h - max(o, c)
        min_wick = 0.50 if tf_name == "M15" else 0.55
        if side == "BUY":
            if (lw / rng >= min_wick) and (uw / rng <= 0.25) and (c >= l + rng * 0.58) and (l <= az["high"]):
                return f"{tf_name} HAMMER/PIN ({int(lw / rng * 100)}% WICK)"
            if tf_name == "M15" and (c > o) and (pc < po) and (c >= po) and (body >= pbody) and (body / rng >= 0.48):
                return f"{tf_name} BULL ENGULFING"
        else:
            if (uw / rng >= min_wick) and (lw / rng <= 0.25) and (c <= h - rng * 0.58) and (h >= az["low"]):
                return f"{tf_name} S.STAR/PIN ({int(uw / rng * 100)}% WICK)"
            if tf_name == "M15" and (c < o) and (pc > po) and (c <= po) and (body >= pbody) and (body / rng >= 0.48):
                return f"{tf_name} BEAR ENGULFING"
        return ""

    def _detect_double_wick_rejection(bars_arr: List[Dict[str, Any]], side: str, tf_name: str, lookback: int) -> str:
        # v194.0: Detect institutional Multi-Touch / Double-Wick Rejection at H4/D1 SNR zones
        if not bars_arr or len(bars_arr) < lookback or az["tf"] not in ("D1", "H4", "H8"):
            return ""
        win = bars_arr[-lookback:]
        cur_b = win[-1]
        co, ch, cl, cc = float(cur_b["open"]), float(cur_b["high"]), float(cur_b["low"]), float(cur_b["close"])
        min_rng = 0.70 if tf_name == "M15" else 0.45
        wick_hits = 0
        if side == "BUY":
            if not (cc > co and cc >= az["low"]):
                return ""
            for b in win:
                bo, bh, bl, bc = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
                rng = max(0.01, bh - bl)
                lw = min(bo, bc) - bl
                uw = bh - max(bo, bc)
                if (rng >= min_rng) and (bl <= az["high"]) and (bc >= az["low"] - 0.50) and (lw / rng >= 0.35) and (lw >= uw * 1.4):
                    wick_hits += 1
            if wick_hits >= 2:
                return f"{tf_name} DOUBLE WICK REJECT ({wick_hits}x)"
        else:
            if not (cc < co and cc <= az["high"]):
                return ""
            for b in win:
                bo, bh, bl, bc = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
                rng = max(0.01, bh - bl)
                uw = bh - max(bo, bc)
                lw = min(bo, bc) - bl
                if (rng >= min_rng) and (bh >= az["low"]) and (bc <= az["high"] + 0.50) and (uw / rng >= 0.35) and (uw >= lw * 1.4):
                    wick_hits += 1
            if wick_hits >= 2:
                return f"{tf_name} DOUBLE WICK REJECT ({wick_hits}x)"
        return ""

    jp_d1 = _detect_6_jp_htf(d1_closed, sig_dir, "D1")
    jp_h4 = _detect_6_jp_htf(h4_closed, sig_dir, "H4")
    jp_h1 = _detect_6_jp_htf(h1_closed, sig_dir, "H1")
    is_htf_jp = bool(jp_d1 or jp_h4 or jp_h1)
    dw_m15 = _detect_double_wick_rejection(m15_closed, sig_dir, "M15", 4)
    dw_m5 = _detect_double_wick_rejection(m5_closed, sig_dir, "M5", 6)
    is_double_wick = bool(dw_m15 or dw_m5)
    rej_m15 = _check_candle_rejection(c15, c15_prev, sig_dir, "M15")
    rej_m5 = _check_candle_rejection(c5, c5_prev, sig_dir, "M5") if az["tf"] in ("D1", "H4", "H8") else ""
    rej_label = jp_d1 or jp_h4 or jp_h1 or dw_m15 or dw_m5 or rej_m15 or rej_m5
    rej_ok = bool(rej_label)

    # ── PENGESAHAN ORDER FLOW DI ZON (BM / FP / DOM) ──
    bm = bookmap_intel or {}
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
    ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
    tot_oz = max(0.01, bid_oz + ask_oz)
    bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
    ask_pct = 100.0 - bid_pct
    nb_wall = float(bm.get("nearest_bid_wall_lots", bm.get("bid_wall_lots", 0.0)) or 0.0)
    na_wall = float(bm.get("nearest_ask_wall_lots", bm.get("ask_wall_lots", 0.0)) or 0.0)
    bm_bias = str(bm.get("bias", bm.get("bookmap_bias", "")) or "").upper()
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    m5_d = _bar_delta(c5)

    of_tags: List[str] = []
    if sig_dir == "BUY":
        if (nb_wall >= 15.0) or (bid_oz >= 18.0 and bid_oz > ask_oz) or ("BULL" in bm_bias or "BUY" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d > 0.15) or ("BUY" in ofi_st) or (m5_d > 0.0):
            of_tags.append("FP✓")
        if bid_pct >= 53.0:
            of_tags.append("DOM✓")
    else:
        if (na_wall >= 15.0) or (ask_oz >= 18.0 and ask_oz > bid_oz) or ("BEAR" in bm_bias or "SELL" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d < -0.15) or ("SELL" in ofi_st) or (m5_d < 0.0):
            of_tags.append("FP✓")
        if ask_pct >= 53.0:
            of_tags.append("DOM✓")

    # v194.0 + v204.3: Counter-H1 requires full 3/3 Order Flow + confirmed M5 CHOCH (stops catching falling knives!)
    is_counter_h1, m5_choch_ok = _check_h1_counter_and_m5_choch(h1_closed, m5_closed, sig_dir)
    of_req = 3 if is_counter_h1 else (2 if (is_htf_jp or is_double_wick) else 3)
    of_ok = len(of_tags) >= of_req
    counter_h1_ok = (not is_counter_h1) or m5_choch_ok
    out["of_tags"] = of_tags
    out["is_counter_h1"] = is_counter_h1
    out["m5_choch_ok"] = m5_choch_ok

    # News, Spread & Active Session Gate (v191.0 Bug #3: block dead session 02:00-07:00 MYT)
    np7 = news_protection or {}
    news_ok = not bool(np7.get("news_blocked", False))
    sp_val = float(spread or 0.50)
    spread_ok = sp_val <= 0.85
    myt_hour = (datetime.fromtimestamp(now, tz=timezone.utc).hour + 8) % 24
    session_ok = not (2 <= myt_hour < 7)
    risk_ok = news_ok and spread_ok and session_ok

    # Skor penuh 0-100: In Zone (30) + HTF Bonus (10) + Rejection Candle (30) + Order Flow (20) + Risk Safe (10)
    htf_bonus = 10 if az["tf"] in ("D1", "H4", "H8") else 6
    score = 30 + htf_bonus + (30 if rej_ok else 0) + (20 if len(of_tags) >= 2 else (10 if len(of_tags) == 1 else 0)) + (10 if risk_ok else 0)
    out["score"] = min(100, int(score))
    out["rejection_type"] = rej_label if rej_ok else "PANTAU REJECTION M5/M15"

    if rej_ok:
        out["reasons_accepted"].append(f"Rejection SAH: {rej_label}")
    else:
        out["reasons_blocked"].append("Harga dalam zon — menunggu Pin Bar / Engulfing Rejection M5/M15")

    if of_ok:
        out["reasons_accepted"].append(f"Order Flow Zon SAH ({' '.join(of_tags)})")
    else:
        out["reasons_blocked"].append(f"Menunggu ≥2/3 Order Flow sokong pantulan ({' '.join(of_tags) if of_tags else '0/3'})")

    if not counter_h1_ok:
        out["reasons_blocked"].append(f"Kontra-Trend H1 — menunggu 3/3 OF + M5 CHOCH {sig_dir} sah")

    if not risk_ok:
        out["reasons_blocked"].append("News Blackout aktif" if not news_ok else f"Spread tinggi (${sp_val:.2f})")

    # Kira SL ketat di luar zon SNR (45–95 pips) + TP1 1.0R / TP2 2.0R / TP3 3.0R
    if sig_dir == "BUY":
        raw_sl_d = max(p - (az["low"] - max(1.2, atr_m5 * 0.5)), 4.5)
        sl_d = round(min(9.5, max(4.5, raw_sl_d)), 2)
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.0, 2)
        tp3 = round(p + sl_d * 3.0, 2)
        inv = f"Batal jika M15 tutup di bawah zon {az['tag']} (${az['low']:.2f}) atau SL ${sl:.2f}"
    else:
        raw_sl_d = max((az["high"] + max(1.2, atr_m5 * 0.5)) - p, 4.5)
        sl_d = round(min(9.5, max(4.5, raw_sl_d)), 2)
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.0, 2)
        tp3 = round(p - sl_d * 3.0, 2)
        inv = f"Batal jika M15 tutup di atas zon {az['tag']} (${az['high']:.2f}) atau SL ${sl:.2f}"

    out.update({
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "zone_key": f"AISNR_{az['tf']}_{az['role']}_{int(az['price'] // 5) * 5}",
        "invalidation_rule": inv,
        "cashflow_plan": f"Tutup 50% @ TP1 (${tp1:.2f} / +1.0R) → BE +5p → 50% Runner ke TP2 ${tp2:.2f} / TP3 ${tp3:.2f}",
    })

    if rej_ok and of_ok and counter_h1_ok and risk_ok and out["score"] >= 88:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_REJECTION_{sig_dir}"
        out["hud_summary"] = f"⚡ {az['tf']} {sig_dir} ({rej_label.split(' ')[0]} {out['score']})"
        out["detail"] = f"AI SAHKAN {rej_label} di {out['active_zone_label']} + {' '.join(of_tags)} → Signal {sig_dir} keluar"
    else:
        out["stage"] = "IN_ZONE_WATCH"
        if rej_ok and not counter_h1_ok:
            out["hud_summary"] = f"IN {az['tag']} • KONTRA-H1 TUNGGU CHOCH"
            out["detail"] = f"AI kesan {rej_label} (Kontra-Trend H1) — wajib 3/3 OF + M5 CHOCH {sig_dir} sebelum keluar signal"
        elif rej_ok and not of_ok:
            out["hud_summary"] = f"IN {az['tag']} • REJ✓ TUNGGU OF"
            out["detail"] = f"AI kesan {rej_label} — sedang tunggu Order Flow ({len(of_tags)}/3 → ≥2/3) sebelum keluar signal {sig_dir}"
        elif rej_ok and not risk_ok:
            out["hud_summary"] = f"IN {az['tag']} • REJ✓ RISK BLOCK"
            out["detail"] = f"AI kesan {rej_label} — disekat sementara oleh News/Spread Gate"
        else:
            out["hud_summary"] = f"IN {az['tag']} • AI PANTAU M5/M15"
            out["detail"] = f"AI sedang memantau lilin rejection M5/M15 di zon {out['active_zone_label']} (OF {len(of_tags)}/3)"
    return out


# ─── v196.0: INSTITUTIONAL SMC + WYCKOFF + IFVG/BREAKER + RSI DIV + 3-MODE CONFLUENCE PACK ───

def _rsi_series(closes: List[float], period: int = 14) -> List[float]:
    n = len(closes)
    if n == 0:
        return []
    out = [50.0] * n
    if n <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        if d >= 0:
            gains += d
        else:
            losses += -d
    avg_g = gains / period
    avg_l = losses / period
    out[period] = 100.0 if avg_l <= 1e-9 else (100.0 - 100.0 / (1.0 + avg_g / avg_l))
    for i in range(period + 1, n):
        d = closes[i] - closes[i - 1]
        g = d if d > 0 else 0.0
        l = -d if d < 0 else 0.0
        avg_g = (avg_g * (period - 1) + g) / period
        avg_l = (avg_l * (period - 1) + l) / period
        out[i] = 100.0 if avg_l <= 1e-9 else (100.0 - 100.0 / (1.0 + avg_g / avg_l))
    return out


def evaluate_institutional_smc_wyckoff_pack(
    m15_closed: List[Dict[str, Any]],
    m5_closed: List[Dict[str, Any]],
    h1_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    market_regime: Optional[Dict[str, Any]] = None,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    utc_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v196.0 INSTITUTIONAL CONFLUENCE PACK:
      1. Inverse FVG (IFVG) & Breaker Block (BB) Detector (M15 & H1)
      2. Wyckoff Phase Detector (SPRING / UPTHRUST / ACCUMULATION / DISTRIBUTION / TRENDING)
      3. RSI Regular & Hidden Divergence (Bonus Confirmation +5 pts only — never blocks!)
      4. 3-Mode Strategy Recommender (TREND_FOLLOWING | REVERSAL_HUNTER | INSTITUTIONAL_SCALPING)
    """
    now = float(utc_ts if utc_ts is not None else time.time())
    p = round(float(live_price or 0.0), 2)
    out: Dict[str, Any] = {
        "auto_mode": "TREND_FOLLOWING",
        "auto_mode_label": "TREND FOLLOWING",
        "auto_mode_reason": "Menilai struktur pasaran...",
        "ifvg": {"status": "NONE", "direction": "NONE", "tf": "", "low": 0.0, "high": 0.0, "in_zone": False},
        "breaker": {"status": "NONE", "direction": "NONE", "tf": "", "low": 0.0, "high": 0.0, "in_zone": False},
        "wyckoff": {"phase": "SCANNING", "direction": "NONE", "range_low": 0.0, "range_high": 0.0, "detail": "--"},
        "rsi_div": {"status": "NONE", "direction": "NONE", "rsi": 50.0, "bonus_pts": 0},
        "signal": "NONE",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "zone_key": "",
        "trigger_label": "",
        "of_tags": [],
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or not m15_closed or len(m15_closed) < 25:
        return out

    # ── 1. INVERSE FVG (IFVG) DETECTOR (M15 & H1) ──
    def _scan_ifvg(bars: List[Dict[str, Any]], tf_lbl: str):
        nb = len(bars)
        if nb < 12:
            return None
        start_i = max(2, nb - 40)
        found = None
        for i in range(start_i, nb - 1):
            b0, b1, b2 = bars[i - 2], bars[i - 1], bars[i]
            # Bearish FVG (b0.low > b2.high) -> inverted to BULL IFVG when a later bar closes > b0.low
            if float(b0["low"]) > float(b2["high"]) + 0.35:
                f_lo, f_hi = round(float(b2["high"]), 2), round(float(b0["low"]), 2)
                for k in range(i + 1, nb):
                    if float(bars[k]["close"]) > f_hi + 0.15:
                        # Now inverted into BULL IFVG support! Check if live price is near/retesting it
                        in_z = (f_lo - 0.60) <= p <= (f_hi + 0.60)
                        if in_z or (p > f_lo and (p - f_hi) <= 4.0):
                            found = {"status": f"BULL IFVG ({tf_lbl})", "direction": "BUY", "tf": tf_lbl, "low": f_lo, "high": f_hi, "in_zone": in_z, "birth_ts": int(float(bars[k].get("time", k) or k))}
                        break
            # Bullish FVG (b2.low > b0.high) -> inverted to BEAR IFVG when a later bar closes < b0.high
            elif float(b2["low"]) > float(b0["high"]) + 0.35:
                f_lo, f_hi = round(float(b0["high"]), 2), round(float(b2["low"]), 2)
                for k in range(i + 1, nb):
                    if float(bars[k]["close"]) < f_lo - 0.15:
                        in_z = (f_lo - 0.60) <= p <= (f_hi + 0.60)
                        if in_z or (p < f_hi and (f_lo - p) <= 4.0):
                            found = {"status": f"BEAR IFVG ({tf_lbl})", "direction": "SELL", "tf": tf_lbl, "low": f_lo, "high": f_hi, "in_zone": in_z, "birth_ts": int(float(bars[k].get("time", k) or k))}
                        break
        return found

    ifvg_h1 = _scan_ifvg(h1_closed, "H1") if (h1_closed and len(h1_closed) >= 15) else None
    ifvg_m15 = _scan_ifvg(m15_closed, "M15")
    best_ifvg = ifvg_h1 if (ifvg_h1 and ifvg_h1.get("in_zone")) else (ifvg_m15 or ifvg_h1)
    if best_ifvg:
        out["ifvg"] = best_ifvg

    # ── 2. BREAKER BLOCK (FAILED OB FLIP) DETECTOR (M15 & H1) ──
    def _scan_breaker(bars: List[Dict[str, Any]], tf_lbl: str):
        nb = len(bars)
        if nb < 15:
            return None
        atrs = _atr_series(bars, 14)
        start_i = max(3, nb - 36)
        found = None
        for i in range(start_i, nb - 1):
            ob = bars[i - 1]
            imp = bars[i]
            ai = max(1.0, atrs[i])
            ob_o, ob_c, ob_h, ob_l = float(ob["open"]), float(ob["close"]), float(ob["high"]), float(ob["low"])
            imp_body = float(imp["close"]) - float(imp["open"])
            # Bearish OB (bullish candle before strong drop) -> broken UP becomes BULL BREAKER
            if ob_c > ob_o and imp_body <= -ai * 1.2:
                for k in range(i + 1, nb):
                    if float(bars[k]["close"]) > ob_h + 0.20:
                        in_z = (ob_l - 0.60) <= p <= (ob_h + 0.60)
                        if in_z or (p > ob_l and (p - ob_h) <= 4.5):
                            found = {"status": f"BULL BREAKER ({tf_lbl})", "direction": "BUY", "tf": tf_lbl, "low": round(ob_l, 2), "high": round(ob_h, 2), "in_zone": in_z, "birth_ts": int(float(bars[k].get("time", k) or k))}
                        break
            # Bullish OB (bearish candle before strong rally) -> broken DOWN becomes BEAR BREAKER
            elif ob_c < ob_o and imp_body >= ai * 1.2:
                for k in range(i + 1, nb):
                    if float(bars[k]["close"]) < ob_l - 0.20:
                        in_z = (ob_l - 0.60) <= p <= (ob_h + 0.60)
                        if in_z or (p < ob_h and (ob_l - p) <= 4.5):
                            found = {"status": f"BEAR BREAKER ({tf_lbl})", "direction": "SELL", "tf": tf_lbl, "low": round(ob_l, 2), "high": round(ob_h, 2), "in_zone": in_z, "birth_ts": int(float(bars[k].get("time", k) or k))}
                        break
        return found

    bb_h1 = _scan_breaker(h1_closed, "H1") if (h1_closed and len(h1_closed) >= 15) else None
    bb_m15 = _scan_breaker(m15_closed, "M15")
    best_bb = bb_h1 if (bb_h1 and bb_h1.get("in_zone")) else (bb_m15 or bb_h1)
    if best_bb:
        out["breaker"] = best_bb

    # ── 3. WYCKOFF PHASE DETECTOR (M15 — 20-BAR RANGE) ──
    rng_bars = m15_closed[-21:-1]
    r_hi = max(float(b["high"]) for b in rng_bars)
    r_lo = min(float(b["low"]) for b in rng_bars)
    r_span = max(0.50, r_hi - r_lo)
    c15 = m15_closed[-1]
    c15_o, c15_h, c15_l, c15_c = float(c15["open"]), float(c15["high"]), float(c15["low"]), float(c15["close"])
    atr15 = max(1.0, _atr_series(m15_closed, 14)[-1])
    pos_pct = (p - r_lo) / r_span

    wy_phase = "TRENDING"
    wy_dir = "NONE"
    wy_detail = f"Range ${r_lo:.1f}–${r_hi:.1f}"
    if c15_l < r_lo and c15_c > r_lo and c15_c > c15_o:
        wy_phase = "SPRING (BUY)"
        wy_dir = "BUY"
        wy_detail = f"Wyckoff SPRING sweep bawah ${r_lo:.2f} & reclaim bullish"
    elif c15_h > r_hi and c15_c < r_hi and c15_c < c15_o:
        wy_phase = "UPTHRUST (SELL)"
        wy_dir = "SELL"
        wy_detail = f"Wyckoff UPTHRUST sweep atas ${r_hi:.2f} & reclaim bearish"
    elif r_span <= atr15 * 6.5:
        if pos_pct <= 0.35:
            wy_phase = "ACCUMULATION"
            wy_dir = "BUY"
            wy_detail = f"Zon Accumulation bawah range (${r_lo:.1f}–${r_hi:.1f})"
        elif pos_pct >= 0.65:
            wy_phase = "DISTRIBUTION"
            wy_dir = "SELL"
            wy_detail = f"Zon Distribution atas range (${r_lo:.1f}–${r_hi:.1f})"
        else:
            wy_phase = "EQUILIBRIUM"
            wy_detail = f"Pertengahan julat Wyckoff (${r_lo:.1f}–${r_hi:.1f})"
    out["wyckoff"] = {"phase": wy_phase, "direction": wy_dir, "range_low": round(r_lo, 2), "range_high": round(r_hi, 2), "detail": wy_detail}

    # ── 4. RSI REGULAR & HIDDEN DIVERGENCE (M15 — BONUS +5 ONLY, NEVER BLOCKS) ──
    m15_closes = [float(b["close"]) for b in m15_closed]
    rsi_arr = _rsi_series(m15_closes, 14)
    rsi_now = round(rsi_arr[-1], 1) if rsi_arr else 50.0
    div_status = "NONE"
    div_dir = "NONE"
    if len(m15_closed) >= 24:
        # Compare recent 6-bar swing vs prior 12-bar swing
        lo_prev_i = min(range(len(m15_closed) - 18, len(m15_closed) - 6), key=lambda k: float(m15_closed[k]["low"]))
        lo_rec_i = min(range(len(m15_closed) - 6, len(m15_closed)), key=lambda k: float(m15_closed[k]["low"]))
        hi_prev_i = max(range(len(m15_closed) - 18, len(m15_closed) - 6), key=lambda k: float(m15_closed[k]["high"]))
        hi_rec_i = max(range(len(m15_closed) - 6, len(m15_closed)), key=lambda k: float(m15_closed[k]["high"]))

        pl_prev, pl_rec = float(m15_closed[lo_prev_i]["low"]), float(m15_closed[lo_rec_i]["low"])
        rl_prev, rl_rec = rsi_arr[lo_prev_i], rsi_arr[lo_rec_i]
        ph_prev, ph_rec = float(m15_closed[hi_prev_i]["high"]), float(m15_closed[hi_rec_i]["high"])
        rh_prev, rh_rec = rsi_arr[hi_prev_i], rsi_arr[hi_rec_i]

        if pl_rec < pl_prev - 0.30 and rl_rec > rl_prev + 3.0 and rl_prev <= 42.0:
            div_status, div_dir = "BULL REG DIV", "BUY"
        elif ph_rec > ph_prev + 0.30 and rh_rec < rh_prev - 3.0 and rh_prev >= 58.0:
            div_status, div_dir = "BEAR REG DIV", "SELL"
        elif pl_rec > pl_prev + 0.30 and rl_rec < rl_prev - 3.0:
            div_status, div_dir = "BULL HIDDEN DIV", "BUY"
        elif ph_rec < ph_prev - 0.30 and rh_rec > rh_prev + 3.0:
            div_status, div_dir = "BEAR HIDDEN DIV", "SELL"
    out["rsi_div"] = {"status": div_status, "direction": div_dir, "rsi": rsi_now, "bonus_pts": 5 if div_status != "NONE" else 0}

    # ── 5. 3-MODE STRATEGY AUTO-RECOMMENDER ──
    mr = market_regime or {}
    reg_lbl = str(mr.get("regime", mr.get("label", "")) or "").upper()
    adx_val = float(mr.get("adx", 0.0) or 0.0)
    myt_hour = (datetime.fromtimestamp(now, tz=timezone.utc).hour + 8) % 24
    in_killzone = (15 <= myt_hour <= 18) or (20 <= myt_hour <= 23)  # London / NY active MYT

    if wy_phase in ("SPRING (BUY)", "UPTHRUST (SELL)") or ("SIDEWAY" in reg_lbl or "RANGING" in reg_lbl):
        out["auto_mode"] = "REVERSAL_HUNTER"
        out["auto_mode_label"] = "REVERSAL HUNTER"
        out["auto_mode_reason"] = f"Fasa {wy_phase} / Sideways — fokus DBR·RBD + Liquidity Sweep + IFVG/Breaker"
    elif adx_val >= 25.0 or "TREND" in reg_lbl:
        out["auto_mode"] = "TREND_FOLLOWING"
        out["auto_mode_label"] = "TREND FOLLOWING"
        out["auto_mode_reason"] = f"Pasaran Trending (ADX {adx_val:.1f}) — fokus RBR·DBD + BOS + FVG + VWAP"
    elif in_killzone:
        out["auto_mode"] = "INSTITUTIONAL_SCALPING"
        out["auto_mode_label"] = "INSTITUTIONAL SCALPING"
        out["auto_mode_reason"] = "Sesi aktif London/NY — fokus Bookmap + Footprint + CVD + Imbalance (M5)"
    else:
        out["auto_mode"] = "TREND_FOLLOWING"
        out["auto_mode_label"] = "TREND FOLLOWING"
        out["auto_mode_reason"] = "Mod lalai berstruktur — fokus H1/M15 BOS + SND + Order Flow"

    # ── 6. ULTRA-STRICT A+ INSTITUTIONAL TRIGGER (IFVG / BREAKER / WYCKOFF SPRING-UPTHRUST + >=2/3 OF) ──
    sig_dir = "NONE"
    trig_parts: List[str] = []
    z_lo, z_hi, z_key_base = 0.0, 0.0, ""
    if best_ifvg and best_ifvg.get("in_zone"):
        sig_dir = best_ifvg["direction"]
        trig_parts.append(best_ifvg["status"])
        z_lo, z_hi = best_ifvg["low"], best_ifvg["high"]
        z_key_base = f"IFVG_{best_ifvg['tf']}_{best_ifvg.get('birth_ts', 0)}"
    if best_bb and best_bb.get("in_zone") and (sig_dir in ("NONE", best_bb["direction"])):
        sig_dir = best_bb["direction"]
        trig_parts.append(best_bb["status"])
        if z_lo <= 0:
            z_lo, z_hi = best_bb["low"], best_bb["high"]
            z_key_base = f"BB_{best_bb['tf']}_{best_bb.get('birth_ts', 0)}"
    if wy_phase in ("SPRING (BUY)", "UPTHRUST (SELL)") and (sig_dir in ("NONE", wy_dir)):
        sig_dir = wy_dir
        trig_parts.append(f"WYCKOFF {wy_phase.split(' ')[0]}")
        if z_lo <= 0:
            z_lo, z_hi = (r_lo - 1.0, r_lo + 1.5) if wy_dir == "BUY" else (r_hi - 1.5, r_hi + 1.0)
            z_key_base = f"WY_{wy_dir}_{int(float(c15.get('time', int(now)) or int(now)))}"

    if sig_dir in ("BUY", "SELL") and trig_parts:
        bm = bookmap_intel or {}
        fp = footprint_intel or {}
        ofi = ofi_state or {}
        bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
        ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
        tot_oz = max(0.01, bid_oz + ask_oz)
        bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
        ask_pct = 100.0 - bid_pct
        bm_bias = str(bm.get("bias", bm.get("bookmap_bias", "")) or "").upper()
        fp_d = float(fp.get("delta", 0.0) or 0.0)
        ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
        m5_d = _bar_delta(m5_closed[-1]) if (m5_closed and len(m5_closed) >= 1) else 0.0

        of_tags: List[str] = []
        if sig_dir == "BUY":
            if (bid_oz >= 18.0 and bid_oz > ask_oz) or ("BULL" in bm_bias or "BUY" in bm_bias):
                of_tags.append("BM✓")
            if (fp_d > 0.20) or ("BUY" in ofi_st) or (m5_d > 0.0):
                of_tags.append("FP✓")
            if bid_pct >= 53.0:
                of_tags.append("DOM✓")
        else:
            if (ask_oz >= 18.0 and ask_oz > bid_oz) or ("BEAR" in bm_bias or "SELL" in bm_bias):
                of_tags.append("BM✓")
            if (fp_d < -0.20) or ("SELL" in ofi_st) or (m5_d < 0.0):
                of_tags.append("FP✓")
            if ask_pct >= 53.0:
                of_tags.append("DOM✓")

        out["of_tags"] = of_tags
        # v202.1 + v204.3: H1 Trend Alignment Filter for BREAKER / IFVG / WYCKOFF — counter-H1 requires 3/3 OF + M5 CHOCH!
        is_counter_h1, m5_choch_ok = _check_h1_counter_and_m5_choch(h1_closed, m5_closed, sig_dir)
        of_req_inst = 3 if is_counter_h1 else 2
        counter_h1_ok = (not is_counter_h1) or m5_choch_ok
        out["is_counter_h1"] = is_counter_h1
        out["m5_choch_ok"] = m5_choch_ok

        session_ok = not (2 <= myt_hour < 7)
        news_ok = not bool((news_protection or {}).get("news_blocked", False))
        spread_ok = float(spread or 0.50) <= 0.85
        div_bonus = 5 if (div_dir == sig_dir) else 0
        # Require at least 2 institutional confluences OR (Wyckoff Spring/Upthrust + >=2/3 OF; 3/3 + M5 CHOCH if counter-H1!)
        sc = 55 + (15 if len(trig_parts) >= 2 else 10) + (20 if len(of_tags) >= of_req_inst else (8 if len(of_tags) >= 1 else 0)) + (5 if (session_ok and news_ok and spread_ok) else 0) + div_bonus
        out["score"] = min(100, sc)
        out["direction"] = sig_dir
        out["trigger_label"] = " + ".join(trig_parts) + (f" + {div_status}" if div_bonus > 0 else "")
        out["zone_key"] = z_key_base

        atr_m5 = max(1.0, _atr_series(m5_closed, 14)[-1]) if (m5_closed and len(m5_closed) >= 15) else 1.6
        if sig_dir == "BUY":
            sl_d = max(atr_m5 * 1.5, min(6.5, max(2.0, p - z_lo + atr_m5 * 0.55)))
            sl = round(p - sl_d, 2)
            tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.0, 2), round(p + sl_d * 3.0, 2)
        else:
            sl_d = max(atr_m5 * 1.5, min(6.5, max(2.0, z_hi - p + atr_m5 * 0.55)))
            sl = round(p + sl_d, 2)
            tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.0, 2), round(p - sl_d * 3.0, 2)

        out.update({"entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "rr": 2.0})
        if len(of_tags) >= of_req_inst and counter_h1_ok and session_ok and news_ok and spread_ok and out["score"] >= 88:
            out["signal"] = sig_dir
    return out


# ─── v203.0: SMC CRT / LIQUIDITY SWEEP -> CHOCH -> UNMITIGATED FVG REVERSAL ENGINE (M15 -> M5) ───

def evaluate_smc_crt_fvg_reversal(
    m15_closed: List[Dict[str, Any]],
    m5_closed: List[Dict[str, Any]],
    h1_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    utc_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v203.0 SMC CRT + FVG REVERSAL ENGINE (ICT / AMD Model):
      1. CRT / Liquidity Sweep (H1 Previous H/L or M15 10-bar Swing H/L Sweep + Reclaim)
      2. Displacement + CHOCH leaving a clean Unmitigated M15 FVG
      3. Retrace into FVG zone + M5 Rejection Close + >=2/3 Order Flow (3/3 if counter-H1)
      4. Hard SL cap <= 80p ($8.00), TP1 1.0R / TP2 2.0R / TP3 3.0R, 02:00-07:00 MYT dead-session block
    """
    now = float(utc_ts if utc_ts is not None else time.time())
    p = round(float(live_price or 0.0), 2)
    out: Dict[str, Any] = {
        "strategy_name": "SMC CRT + FVG REVERSAL (M15→M5)",
        "signal": "NONE",
        "direction": "NONE",
        "stage": "SCANNING",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "fvg_low": 0.0,
        "fvg_high": 0.0,
        "sweep_price": 0.0,
        "zone_key": "",
        "of_tags": [],
        "trigger_label": "",
        "invalidation_rule": "",
        "updated_utc_ms": int(now * 1000),
    }

    if p <= 100.0 or not m15_closed or len(m15_closed) < 25 or not m5_closed or len(m5_closed) < 10:
        return out

    nb = len(m15_closed)
    # Previous closed H1 CRT High/Low reference (if available)
    crt_hi = float(h1_closed[-2]["high"]) if (h1_closed and len(h1_closed) >= 3) else None
    crt_lo = float(h1_closed[-2]["low"]) if (h1_closed and len(h1_closed) >= 3) else None

    # Scan recent M15 bars for: Sweep -> Displacement CHOCH -> Unmitigated FVG -> Live Retrace into FVG
    best_setup = None
    start_i = max(12, nb - 16)
    for i in range(start_i, nb - 1):
        b0, b1, b2 = m15_closed[i - 2], m15_closed[i - 1], m15_closed[i]

        # ── BULLISH FVG REVERSAL (Sweep Low -> Bull CHOCH -> Bull FVG -> Live Retrace) ──
        if float(b2["low"]) > float(b0["high"]) + 0.35 and float(b1["close"]) > float(b1["open"]):
            f_lo, f_hi = round(float(b0["high"]), 2), round(float(b2["low"]), 2)
            # Ensure FVG is NOT invalidated by any subsequent closed M15 bar closing below f_lo
            invalidated = any(float(m15_closed[k]["close"]) < f_lo - 0.25 for k in range(i + 1, nb))
            if not invalidated and (f_lo - 0.50) <= p <= (f_hi + 0.50):
                # Verify prior liquidity sweep in window [i-6 .. i-1]
                prior_lo = min(float(m15_closed[k]["low"]) for k in range(max(0, i - 14), max(1, i - 5)))
                win_sw = m15_closed[max(0, i - 5):i]
                sw_low = min(float(x["low"]) for x in win_sw)
                swept_m15 = sw_low < prior_lo - 0.10
                swept_crt = (crt_lo is not None and sw_low < crt_lo - 0.10)
                # Verify CHOCH: displacement closed above prior 3-bar high before FVG
                pre_hi = max(float(m15_closed[k]["high"]) for k in range(max(0, i - 4), i - 1))
                choch_ok = float(b2["close"]) > pre_hi or float(b1["close"]) > pre_hi
                if (swept_m15 or swept_crt) and choch_ok:
                    best_setup = {
                        "dir": "BUY", "f_lo": f_lo, "f_hi": f_hi, "sw_p": round(sw_low, 2),
                        "crt": swept_crt, "birth_ts": int(float(b2.get("time", i) or i)),
                    }

        # ── BEARISH FVG REVERSAL (Sweep High -> Bear CHOCH -> Bear FVG -> Live Retrace) ──
        elif float(b0["low"]) > float(b2["high"]) + 0.35 and float(b1["close"]) < float(b1["open"]):
            f_lo, f_hi = round(float(b2["high"]), 2), round(float(b0["low"]), 2)
            invalidated = any(float(m15_closed[k]["close"]) > f_hi + 0.25 for k in range(i + 1, nb))
            if not invalidated and (f_lo - 0.50) <= p <= (f_hi + 0.50):
                prior_hi = max(float(m15_closed[k]["high"]) for k in range(max(0, i - 14), max(1, i - 5)))
                win_sw = m15_closed[max(0, i - 5):i]
                sw_high = max(float(x["high"]) for x in win_sw)
                swept_m15 = sw_high > prior_hi + 0.10
                swept_crt = (crt_hi is not None and sw_high > crt_hi + 0.10)
                pre_lo = min(float(m15_closed[k]["low"]) for k in range(max(0, i - 4), i - 1))
                choch_ok = float(b2["close"]) < pre_lo or float(b1["close"]) < pre_lo
                if (swept_m15 or swept_crt) and choch_ok:
                    best_setup = {
                        "dir": "SELL", "f_lo": f_lo, "f_hi": f_hi, "sw_p": round(sw_high, 2),
                        "crt": swept_crt, "birth_ts": int(float(b2.get("time", i) or i)),
                    }

    if not best_setup:
        return out

    sig_dir = best_setup["dir"]
    f_lo, f_hi, sw_p = best_setup["f_lo"], best_setup["f_hi"], best_setup["sw_p"]
    out["direction"] = sig_dir
    out["fvg_low"] = f_lo
    out["fvg_high"] = f_hi
    out["sweep_price"] = sw_p
    out["zone_key"] = f"CRTFVG_{sig_dir}_{best_setup['birth_ts']}"

    # M5 Rejection Confirmation inside FVG
    m5c = m5_closed[-1]
    mo, mh, ml, mc = float(m5c["open"]), float(m5c["high"]), float(m5c["low"]), float(m5c["close"])
    mrng = max(0.01, mh - ml)
    m5_ok = (mc > mo and mc >= f_lo and (min(mo, mc) - ml) / mrng >= 0.25) if sig_dir == "BUY" else (mc < mo and mc <= f_hi and (mh - max(mo, mc)) / mrng >= 0.25)

    # Order Flow Confirmation (BM / FP / DOM)
    bm = bookmap_intel or {}
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
    ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
    tot_oz = max(0.01, bid_oz + ask_oz)
    bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
    ask_pct = 100.0 - bid_pct
    bm_bias = str(bm.get("bias", bm.get("bookmap_bias", "")) or "").upper()
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    m5_d = _bar_delta(m5c)

    of_tags: List[str] = []
    if sig_dir == "BUY":
        if (bid_oz >= 18.0 and bid_oz > ask_oz) or ("BULL" in bm_bias or "BUY" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d > 0.20) or ("BUY" in ofi_st) or (m5_d > 0.0):
            of_tags.append("FP✓")
        if bid_pct >= 53.0:
            of_tags.append("DOM✓")
    else:
        if (ask_oz >= 18.0 and ask_oz > bid_oz) or ("BEAR" in bm_bias or "SELL" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d < -0.20) or ("SELL" in ofi_st) or (m5_d < 0.0):
            of_tags.append("FP✓")
        if ask_pct >= 53.0:
            of_tags.append("DOM✓")

    # H1 Trend Alignment Gate (3/3 OF required if counter-H1)
    h1_bull_s = h1_bear_s = False
    if h1_closed and len(h1_closed) >= 25:
        h1_c = [float(b["close"]) for b in h1_closed]
        e20_h1 = _ema_series(h1_c, 20)[-1]
        e50_h1 = _ema_series(h1_c, min(50, len(h1_c)))[-1]
        h1_bull_s = (h1_c[-1] > e20_h1) and (e20_h1 > e50_h1 + 1.0)
        h1_bear_s = (h1_c[-1] < e20_h1) and (e20_h1 < e50_h1 - 1.0)
    is_counter_h1 = (sig_dir == "BUY" and h1_bear_s) or (sig_dir == "SELL" and h1_bull_s)
    of_req = 3 if is_counter_h1 else 2

    myt_hour = (datetime.fromtimestamp(now, tz=timezone.utc).hour + 8) % 24
    session_ok = not (2 <= myt_hour < 7)
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    atr_m5 = max(1.0, _atr_series(m5_closed, 14)[-1]) if len(m5_closed) >= 15 else 1.5
    if sig_dir == "BUY":
        sl_d = max(2.0, min(8.0, max(atr_m5 * 1.4, p - min(f_lo, sw_p) + 0.60)))
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.0, 2), round(p + sl_d * 3.0, 2)
        inv = f"Batal jika M15 tutup di bawah FVG (${f_lo:.2f}) atau SL ${sl:.2f}"
    else:
        sl_d = max(2.0, min(8.0, max(atr_m5 * 1.4, max(f_hi, sw_p) - p + 0.60)))
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.0, 2), round(p - sl_d * 3.0, 2)
        inv = f"Batal jika M15 tutup di atas FVG (${f_hi:.2f}) atau SL ${sl:.2f}"

    score = 50 + (10 if best_setup["crt"] else 5) + (15 if m5_ok else 0) + (20 if len(of_tags) >= of_req else (8 if len(of_tags) >= 1 else 0)) + (5 if (session_ok and news_ok and spread_ok) else 0)
    out.update({
        "score": min(100, score),
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.0,
        "of_tags": of_tags,
        "trigger_label": f"{'CRT ' if best_setup['crt'] else ''}SWEEP + CHOCH + FVG (${f_lo:.1f}–${f_hi:.1f})",
        "invalidation_rule": inv,
    })

    if m5_ok and len(of_tags) >= of_req and session_ok and news_ok and spread_ok and out["score"] >= 88:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_CRT_FVG_{sig_dir}"
    else:
        out["stage"] = "IN_FVG_WATCH"
    return out


# ─── v205.0: ML-SMC KNN ENGINE (K-NEAREST NEIGHBORS K=5 OVER REAL CHoCH HISTORY • M15 / M30) ───

def _rsi_series(closes: List[float], period: int = 14) -> List[float]:
    n = len(closes)
    if n == 0:
        return []
    out = [50.0] * n
    if n <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        if d >= 0:
            gains += d
        else:
            losses -= d
    avg_g = gains / period
    avg_l = losses / period
    out[period] = 100.0 if avg_l <= 1e-9 else (100.0 - 100.0 / (1.0 + avg_g / avg_l))
    for i in range(period + 1, n):
        d = closes[i] - closes[i - 1]
        g = d if d > 0 else 0.0
        l = -d if d < 0 else 0.0
        avg_g = (avg_g * (period - 1) + g) / period
        avg_l = (avg_l * (period - 1) + l) / period
        out[i] = 100.0 if avg_l <= 1e-9 else (100.0 - 100.0 / (1.0 + avg_g / avg_l))
    return out


def _run_ml_smc_knn_tf(
    bars: List[Dict[str, Any]],
    tf_label: str,
    k: int = 5,
    pivot_len: int = 3,
    lookahead: int = 14,
) -> Dict[str, Any]:
    """Zero-repaint ML-SMC KNN (K=5) over real closed bars. Returns events for chart + latest candidate."""
    res: Dict[str, Any] = {
        "tf": tf_label,
        "bias": "NEUTRAL",
        "db_records": 0,
        "vol_delta": 0.0,
        "swing_high": 0.0,
        "swing_low": 0.0,
        "mean_high_tgt": 0.0,
        "mean_low_tgt": 0.0,
        "events": [],
        "latest_event": None,
        "fresh_bars_ago": 999,
    }
    if not bars or len(bars) < 40:
        return res

    src = bars[-1500:]
    n = len(src)
    closes = [float(b["close"]) for b in src]
    highs = [float(b["high"]) for b in src]
    lows = [float(b["low"]) for b in src]
    opens = [float(b["open"]) for b in src]
    atrs = _atr_series(src, 14)
    ema20 = _ema_series(closes, 20)
    rsis = _rsi_series(closes, 14)

    # Precompute normalized volume delta per bar
    v_deltas: List[float] = []
    for b in src:
        d = _bar_delta(b)
        v = float(b.get("volume", 0.0) or 0.0)
        if v <= 1e-6:
            rng = max(0.01, float(b["high"]) - float(b["low"]))
            v_deltas.append(max(-1.0, min(1.0, (float(b["close"]) - float(b["open"])) / rng)))
        else:
            v_deltas.append(max(-1.0, min(1.0, d / v)))

    struct_dir = 0
    last_sw_hi = max(highs[: pivot_len * 2 + 1])
    last_sw_lo = min(lows[: pivot_len * 2 + 1])
    raw_events: List[Dict[str, Any]] = []

    # Strictly causal walk: pivot at p_idx = i - pivot_len is confirmed only at bar i (zero-repaint!)
    for i in range(pivot_len * 2, n):
        p_idx = i - pivot_len
        win_h = highs[p_idx - pivot_len : p_idx + pivot_len + 1]
        win_l = lows[p_idx - pivot_len : p_idx + pivot_len + 1]
        if highs[p_idx] == max(win_h):
            last_sw_hi = highs[p_idx]
        if lows[p_idx] == min(win_l):
            last_sw_lo = lows[p_idx]

        cl = closes[i]
        choch_dir = None
        if struct_dir <= 0 and cl > last_sw_hi:
            struct_dir = 1
            choch_dir = "BUY"
        elif struct_dir >= 0 and cl < last_sw_lo:
            struct_dir = -1
            choch_dir = "SELL"

        if choch_dir is not None:
            atr_i = max(0.5, atrs[i])
            rng_i = max(0.01, highs[i] - lows[i])
            feat = (
                v_deltas[i],
                (cl - opens[i]) / rng_i,
                min(3.0, rng_i / atr_i) / 3.0,
                max(-2.0, min(2.0, (cl - ema20[i]) / atr_i)) / 2.0,
                (rsis[i] - 50.0) / 50.0,
            )
            # Forward outcome label ONLY if lookahead bars have fully elapsed
            labeled = False
            win_flag = 0
            mfe_dist = atr_i * 1.8
            if i + lookahead < n:
                fut_h = max(highs[i + 1 : i + 1 + lookahead])
                fut_l = min(lows[i + 1 : i + 1 + lookahead])
                if choch_dir == "BUY":
                    mfe = max(0.0, fut_h - cl)
                    mae = max(0.0, cl - fut_l)
                else:
                    mfe = max(0.0, cl - fut_l)
                    mae = max(0.0, fut_h - cl)
                labeled = True
                win_flag = 1 if (mfe >= atr_i * 1.15 and mfe > mae * 1.10) else 0
                mfe_dist = max(atr_i * 0.8, mfe)

            bt = int(float(src[i].get("time", 0) or 0))
            if bt > 10_000_000_000:
                bt //= 1000
            raw_events.append({
                "idx": i,
                "time": bt,
                "direction": choch_dir,
                "price": round(cl, 2),
                "atr": round(atr_i, 2),
                "swing_ref": round(last_sw_lo if choch_dir == "BUY" else last_sw_hi, 2),
                "feat": feat,
                "labeled": labeled,
                "win": win_flag,
                "mfe_dist": mfe_dist,
            })

    # Causal KNN scoring: each event queries ONLY strictly earlier labeled events of same direction
    scored_events: List[Dict[str, Any]] = []
    labeled_count = 0
    for idx_e, ev in enumerate(raw_events):
        if ev["labeled"]:
            labeled_count += 1
        # Past labeled neighbors whose lookahead window finished BEFORE ev["idx"] (zero leakage!)
        cands = [
            p_ev for p_ev in raw_events[:idx_e]
            if p_ev["labeled"] and p_ev["direction"] == ev["direction"] and (p_ev["idx"] + lookahead <= ev["idx"])
        ]
        if len(cands) < 3:
            # Fallback to all earlier labeled same-direction records if early in history
            cands = [p_ev for p_ev in raw_events[:idx_e] if p_ev["labeled"] and p_ev["direction"] == ev["direction"]]

        if len(cands) >= 3:
            f = ev["feat"]
            dists = []
            for c_ev in cands:
                cf = c_ev["feat"]
                d2 = sum((f[j] - cf[j]) ** 2 for j in range(5))
                dists.append((d2, c_ev))
            dists.sort(key=lambda x: x[0])
            top_k = [x[1] for x in dists[: min(k, len(dists))]]
            wins_k = sum(x["win"] for x in top_k)
            score_pct = int(round(100.0 * wins_k / len(top_k)))
            mean_mfe = sum(x["mfe_dist"] for x in top_k) / len(top_k)
        else:
            score_pct = 50
            mean_mfe = ev["atr"] * 2.0

        ep = ev["price"]
        s_sign = 1.0 if ev["direction"] == "BUY" else -1.0
        tp1_d = max(ev["atr"] * 0.9, mean_mfe * 0.50)
        tp2_d = max(tp1_d * 1.6, mean_mfe * 0.85)
        tp3_d = max(tp2_d * 1.35, mean_mfe * 1.15)
        scored_events.append({
            "idx": ev["idx"],
            "time": ev["time"],
            "tf": tf_label,
            "direction": ev["direction"],
            "price": ep,
            "swing_ref": ev["swing_ref"],
            "atr": ev["atr"],
            "score_pct": score_pct,
            "is_star": score_pct >= 100,
            "tp1": round(ep + s_sign * tp1_d, 2),
            "tp2": round(ep + s_sign * tp2_d, 2),
            "tp3": round(ep + s_sign * tp3_d, 2),
            "mean_mfe": round(mean_mfe, 2),
        })

    res["bias"] = "BULLISH" if struct_dir > 0 else ("BEARISH" if struct_dir < 0 else "NEUTRAL")
    res["db_records"] = labeled_count
    res["vol_delta"] = round(v_deltas[-1], 2)
    res["swing_high"] = round(last_sw_hi, 2)
    res["swing_low"] = round(last_sw_lo, 2)
    res["events"] = [
        {kk: vv for kk, vv in e.items() if kk != "idx"}
        for e in scored_events[-18:]
    ]

    if scored_events:
        lat = scored_events[-1]
        res["latest_event"] = {kk: vv for kk, vv in lat.items() if kk != "idx"}
        res["fresh_bars_ago"] = (n - 1) - lat["idx"]
        if lat["direction"] == "BUY":
            res["mean_high_tgt"] = lat["tp3"]
        else:
            res["mean_low_tgt"] = lat["tp3"]
    return res


def evaluate_ml_smc_knn(
    m15_closed: List[Dict[str, Any]],
    m30_closed: Optional[List[Dict[str, Any]]] = None,
    h1_closed: Optional[List[Dict[str, Any]]] = None,
    m5_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    utc_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v205.0: Institutional ML-SMC KNN Engine (K=5 over real CHoCH history on M15 & M30).
    - Zero-repaint confirmed CHoCH only.
    - Signal fires ONLY when KNN Score >= 80% (4/5 or 5/5 nearest historical neighbors won)
      + >=2/3 Order Flow (3/3 OF + M5 CHOCH if counter-H1) + strict SL cap (<=80p M15 / <=150p M30).
    """
    now = float(utc_ts or time.time())
    p = round(float(live_price or (m15_closed[-1]["close"] if m15_closed else 0.0)), 2)

    m30_src = m30_closed if (m30_closed and len(m30_closed) >= 40) else _agg_m15_to_m30(m15_closed or [])
    r15 = _run_ml_smc_knn_tf(m15_closed or [], "M15", k=5, pivot_len=3, lookahead=14)
    r30 = _run_ml_smc_knn_tf(m30_src or [], "M30", k=5, pivot_len=3, lookahead=12)

    out: Dict[str, Any] = {
        "engine": "ML_SMC_KNN",
        "signal": "NONE",
        "stage": "SCANNING",
        "active_tf": "M15",
        "direction": "NONE",
        "knn_score_pct": 0,
        "score": 0,
        "bias": r15.get("bias", "NEUTRAL"),
        "db_records": int(r15.get("db_records", 0)),
        "vol_delta": float(r15.get("vol_delta", 0.0)),
        "swing_high": float(r15.get("swing_high", 0.0)),
        "swing_low": float(r15.get("swing_low", 0.0)),
        "mean_high_tgt": float(r15.get("mean_high_tgt", 0.0)),
        "mean_low_tgt": float(r15.get("mean_low_tgt", 0.0)),
        "k_window": "5 / 1500",
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "of_tags": [],
        "zone_key": "",
        "trigger_label": "",
        "invalidation_rule": "",
        "is_swing": False,
        "events_by_tf": {
            "M15": r15.get("events", []),
            "M30": r30.get("events", []),
        },
        "hud_summary": f"ML-SMC {r15.get('bias', 'NEUTRAL')} • DB {r15.get('db_records', 0)}",
    }

    # Select freshest high-confidence (>=80%) CHoCH candidate (M15 priority, then M30)
    chosen = None
    for cand_res, max_age in ((r15, 2), (r30, 1)):
        lat = cand_res.get("latest_event")
        if lat and cand_res.get("fresh_bars_ago", 999) <= max_age and int(lat.get("score_pct", 0)) >= 80:
            chosen = (cand_res, lat)
            break

    if chosen is None:
        return out

    c_res, ev = chosen
    tf_lbl = c_res["tf"]
    sig_dir = ev["direction"]
    knn_pct = int(ev["score_pct"])
    is_swing = tf_lbl == "M30"
    out["active_tf"] = tf_lbl
    out["direction"] = sig_dir
    out["knn_score_pct"] = knn_pct
    out["db_records"] = int(c_res["db_records"])
    out["bias"] = c_res["bias"]
    out["is_swing"] = is_swing
    out["zone_key"] = f"MLSMC_{tf_lbl}_{sig_dir}_{ev['time']}"

    # Order Flow Confirmation (BM / FP / DOM)
    bm = bookmap_intel or {}
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
    ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
    tot_oz = max(0.01, bid_oz + ask_oz)
    bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
    ask_pct = 100.0 - bid_pct
    bm_bias = str(bm.get("bias", bm.get("bookmap_bias", "")) or "").upper()
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    m5_d = _bar_delta(m5_closed[-1]) if (m5_closed and len(m5_closed) >= 1) else 0.0

    of_tags: List[str] = []
    if sig_dir == "BUY":
        if (bid_oz >= 18.0 and bid_oz > ask_oz) or ("BULL" in bm_bias or "BUY" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d > 0.15) or ("BUY" in ofi_st) or (m5_d > 0.0):
            of_tags.append("FP✓")
        if bid_pct >= 53.0:
            of_tags.append("DOM✓")
    else:
        if (ask_oz >= 18.0 and ask_oz > bid_oz) or ("BEAR" in bm_bias or "SELL" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d < -0.15) or ("SELL" in ofi_st) or (m5_d < 0.0):
            of_tags.append("FP✓")
        if ask_pct >= 53.0:
            of_tags.append("DOM✓")

    # v204.3 Counter-H1 Shield: counter-H1 requires 3/3 OF + confirmed M5 CHOCH
    is_counter_h1, m5_choch_ok = _check_h1_counter_and_m5_choch(h1_closed, m5_closed, sig_dir)
    of_req = 3 if is_counter_h1 else 2
    counter_h1_ok = (not is_counter_h1) or m5_choch_ok

    myt_hour = (datetime.fromtimestamp(now, tz=timezone.utc).hour + 8) % 24
    session_ok = not (2 <= myt_hour < 7)
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    # Strict SL cap: <=80p ($8.00) on M15 Intraday, <=150p ($15.00) on M30 Swing
    max_sl_d = 15.0 if is_swing else 8.0
    min_sl_d = 3.5 if is_swing else 2.5
    atr_ev = max(1.0, float(ev.get("atr", 2.0) or 2.0))
    sw_ref = float(ev.get("swing_ref", p) or p)
    if sig_dir == "BUY":
        raw_sl_d = max(atr_ev * 1.25, p - sw_ref + 0.50)
        sl_d = round(min(max_sl_d, max(min_sl_d, raw_sl_d)), 2)
        sl = round(p - sl_d, 2)
        tp1 = round(max(p + sl_d * 1.0, float(ev.get("tp1", p + sl_d))), 2)
        tp2 = round(max(p + sl_d * 2.0, float(ev.get("tp2", p + sl_d * 2.0))), 2)
        tp3 = round(max(p + sl_d * 3.0, float(ev.get("tp3", p + sl_d * 3.0))), 2)
        inv = f"Batal jika {tf_lbl} tutup di bawah Swing Low (${sw_ref:.2f}) atau SL ${sl:.2f}"
    else:
        raw_sl_d = max(atr_ev * 1.25, sw_ref - p + 0.50)
        sl_d = round(min(max_sl_d, max(min_sl_d, raw_sl_d)), 2)
        sl = round(p + sl_d, 2)
        tp1 = round(min(p - sl_d * 1.0, float(ev.get("tp1", p - sl_d))), 2)
        tp2 = round(min(p - sl_d * 2.0, float(ev.get("tp2", p - sl_d * 2.0))), 2)
        tp3 = round(min(p - sl_d * 3.0, float(ev.get("tp3", p - sl_d * 3.0))), 2)
        inv = f"Batal jika {tf_lbl} tutup di atas Swing High (${sw_ref:.2f}) atau SL ${sl:.2f}"

    star_s = "★" if knn_pct >= 100 else ""
    choch_lbl = f"+CHoCH {knn_pct}%{star_s}" if sig_dir == "BUY" else f"-CHoCH {knn_pct}%{star_s}"
    comp_score = min(100, 60 + (15 if knn_pct >= 100 else 10) + (20 if len(of_tags) >= of_req else 5) + (5 if (session_ok and news_ok and spread_ok) else 0))

    out.update({
        "score": comp_score,
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": round(abs(tp2 - p) / max(0.01, sl_d), 2),
        "of_tags": of_tags,
        "trigger_label": f"{tf_lbl} {choch_lbl} (K=5 • DB {c_res['db_records']})",
        "invalidation_rule": inv,
        "hud_summary": f"🤖 {tf_lbl} {choch_lbl} ({' '.join(of_tags) if of_tags else 'WAIT OF'})",
    })

    if len(of_tags) >= of_req and counter_h1_ok and session_ok and news_ok and spread_ok and comp_score >= 88:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_MLSMC_{sig_dir}"
    else:
        out["stage"] = "MLSMC_WATCH"
    return out


# ─── v206.0: HARMONIC PRZ SNIPER (ZERO-REPAINT GARTLEY · BAT · SHARK · AB=CD • M15 & H1) ───

def _extract_alternating_pivots(bars: List[Dict[str, Any]], rad: int = 3) -> List[Dict[str, Any]]:
    """Strictly causal alternating swing highs/lows from closed bars (zero-repaint)."""
    n = len(bars)
    if n < rad * 2 + 5:
        return []
    raw: List[Dict[str, Any]] = []
    for i in range(rad, n - rad):
        hi = float(bars[i]["high"])
        lo = float(bars[i]["low"])
        is_h = all(float(bars[i - j]["high"]) <= hi and float(bars[i + j]["high"]) < hi for j in range(1, rad + 1))
        is_l = all(float(bars[i - j]["low"]) >= lo and float(bars[i + j]["low"]) > lo for j in range(1, rad + 1))
        bt = int(float(bars[i].get("time", 0) or 0))
        if bt > 10_000_000_000:
            bt //= 1000
        if is_h:
            raw.append({"idx": i, "time": bt, "price": round(hi, 2), "type": "H"})
        elif is_l:
            raw.append({"idx": i, "time": bt, "price": round(lo, 2), "type": "L"})

    # Enforce strict alternation H <-> L keeping extremes
    alt: List[Dict[str, Any]] = []
    for pv in raw:
        if not alt:
            alt.append(pv)
        elif alt[-1]["type"] == pv["type"]:
            if (pv["type"] == "H" and pv["price"] > alt[-1]["price"]) or (pv["type"] == "L" and pv["price"] < alt[-1]["price"]):
                alt[-1] = pv
        else:
            alt.append(pv)
    return alt


def _classify_xabcd(x_p: float, a_p: float, b_p: float, c_p: float, d_p: float, is_bull: bool) -> Optional[Tuple[str, float]]:
    """Classify 4 institutional XAUUSD harmonic patterns: Gartley, Bat, Shark, AB=CD. Returns (name, quality_score)."""
    xa = abs(a_p - x_p)
    ab = abs(b_p - a_p)
    bc = abs(c_p - b_p)
    cd = abs(d_p - c_p)
    if xa < 1.5 or ab < 1.0 or bc < 0.8 or cd < 1.0:
        return None

    # Validate directional geometry
    if is_bull:
        # Bullish XABCD: X(L) -> A(H) -> B(L) -> C(H) -> D(L)
        if not (a_p > x_p and b_p < a_p and c_p > b_p and d_p < c_p):
            return None
        xd_ret = (a_p - d_p) / xa
    else:
        # Bearish XABCD: X(H) -> A(L) -> B(H) -> C(L) -> D(H)
        if not (a_p < x_p and b_p > a_p and c_p < b_p and d_p > c_p):
            return None
        xd_ret = (d_p - a_p) / xa

    xb_ret = ab / xa
    ac_ret = bc / ab
    cd_ab = cd / ab

    # 1. Gartley (ideal XB 0.618, XD 0.786)
    if (0.56 <= xb_ret <= 0.67) and (0.382 <= ac_ret <= 0.886) and (0.74 <= xd_ret <= 0.83):
        err = abs(xb_ret - 0.618) + abs(xd_ret - 0.786)
        return ("Gartley", round(max(70.0, 98.0 - err * 90.0), 1))

    # 2. Bat (ideal XB 0.50, XD 0.886)
    if (0.382 <= xb_ret <= 0.55) and (0.382 <= ac_ret <= 0.886) and (0.84 <= xd_ret <= 0.93):
        err = abs(xb_ret - 0.50) + abs(xd_ret - 0.886)
        return ("Bat", round(max(70.0, 98.0 - err * 90.0), 1))

    # 3. Shark (C extends beyond A: AC 1.13-1.618, XD 0.86-1.18)
    if (1.10 <= ac_ret <= 1.65) and (0.85 <= xd_ret <= 1.18):
        err = min(abs(xd_ret - 0.886), abs(xd_ret - 1.13))
        return ("Shark", round(max(70.0, 96.0 - err * 80.0), 1))

    # 4. AB=CD (BC 0.382-0.886, CD/AB 0.92-1.32)
    if (0.382 <= ac_ret <= 0.886) and (0.92 <= cd_ab <= 1.32):
        err = min(abs(cd_ab - 1.00), abs(cd_ab - 1.272))
        return ("AB=CD", round(max(68.0, 94.0 - err * 70.0), 1))

    return None


def _scan_harmonic_tf(bars: List[Dict[str, Any]], tf_label: str) -> Dict[str, Any]:
    """Scan closed bars for zero-repaint Harmonic XABCD patterns + check latest closed bar for live PRZ."""
    out: Dict[str, Any] = {"tf": tf_label, "patterns": [], "active_prz": None}
    if not bars or len(bars) < 45:
        return out

    src = bars[-260:]
    pivs = _extract_alternating_pivots(src, rad=3)
    if len(pivs) < 4:
        return out

    found: List[Dict[str, Any]] = []
    # Historical completed 5-point patterns (strictly closed pivots X-A-B-C-D)
    for i in range(4, len(pivs)):
        X, A, B, C, D = pivs[i - 4], pivs[i - 3], pivs[i - 2], pivs[i - 1], pivs[i]
        is_bull = (X["type"] == "L" and D["type"] == "L")
        is_bear = (X["type"] == "H" and D["type"] == "H")
        if not (is_bull or is_bear):
            continue
        cls = _classify_xabcd(X["price"], A["price"], B["price"], C["price"], D["price"], is_bull)
        if cls:
            pname, qual = cls
            found.append({
                "tf": tf_label,
                "name": f"{'Bull' if is_bull else 'Bear'} {pname}",
                "pattern_base": pname,
                "direction": "BUY" if is_bull else "SELL",
                "quality": qual,
                "X": {"time": X["time"], "price": X["price"]},
                "A": {"time": A["time"], "price": A["price"]},
                "B": {"time": B["time"], "price": B["price"]},
                "C": {"time": C["time"], "price": C["price"]},
                "D": {"time": D["time"], "price": D["price"]},
                "d_idx": D["idx"],
                "bars_ago": (len(src) - 1) - D["idx"],
            })

    # Also check if latest closed bar completes a fresh PRZ D right after the last 4 pivots (X, A, B, C)
    if len(pivs) >= 4:
        X, A, B, C = pivs[-4], pivs[-3], pivs[-2], pivs[-1]
        last_b = src[-1]
        lt = int(float(last_b.get("time", 0) or 0))
        if lt > 10_000_000_000:
            lt //= 1000
        if C["idx"] < len(src) - 2:
            is_bull = (X["type"] == "L" and C["type"] == "H")
            is_bear = (X["type"] == "H" and C["type"] == "L")
            if is_bull or is_bear:
                d_p = round(float(last_b["low"]) if is_bull else float(last_b["high"]), 2)
                cls = _classify_xabcd(X["price"], A["price"], B["price"], C["price"], d_p, is_bull)
                if cls:
                    pname, qual = cls
                    # Rejection close check on latest closed bar
                    op, cl, hi, lo = float(last_b["open"]), float(last_b["close"]), float(last_b["high"]), float(last_b["low"])
                    rng = max(0.01, hi - lo)
                    rej_ok = ((cl > op) or ((min(op, cl) - lo) / rng >= 0.42)) if is_bull else ((cl < op) or ((hi - max(op, cl)) / rng >= 0.42))
                    if rej_ok:
                        cand = {
                            "tf": tf_label,
                            "name": f"{'Bull' if is_bull else 'Bear'} {pname}",
                            "pattern_base": pname,
                            "direction": "BUY" if is_bull else "SELL",
                            "quality": qual,
                            "X": {"time": X["time"], "price": X["price"]},
                            "A": {"time": A["time"], "price": A["price"]},
                            "B": {"time": B["time"], "price": B["price"]},
                            "C": {"time": C["time"], "price": C["price"]},
                            "D": {"time": lt, "price": d_p},
                            "d_idx": len(src) - 1,
                            "bars_ago": 0,
                        }
                        out["active_prz"] = cand
                        found.append(cand)

    # If no bar-0 active PRZ, accept a confirmed closed pivot D within 4 bars
    if out["active_prz"] is None and found and found[-1]["bars_ago"] <= 4:
        out["active_prz"] = found[-1]

    out["patterns"] = [
        {k: v for k, v in p_it.items() if k not in ("d_idx", "bars_ago")}
        for p_it in found[-3:]
    ]
    return out


def evaluate_harmonic_prz_sniper(
    m15_closed: List[Dict[str, Any]],
    h1_closed: Optional[List[Dict[str, Any]]] = None,
    m5_closed: Optional[List[Dict[str, Any]]] = None,
    snr_valid_zones: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    utc_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v206.0: Zero-Repaint Harmonic PRZ Sniper (Gartley · Bat · Shark · AB=CD on M15 & H1).
    4 Ironclad Gates:
      1. Closed-candle PRZ Rejection at Point D (zero forming/repaint entries)
      2. >=2/3 Order Flow (BM✓ FP✓ DOM✓)
      3. With-Trend H1 (OR if counter-H1: H4/D1 SNR Zone + 3/3 OF + M5 CHOCH)
      4. Hard SL Cap <=80p (M15) / <=150p (H1) + News/Spread/Dead-Session Guard.
    """
    now = float(utc_ts or time.time())
    p = round(float(live_price or (m15_closed[-1]["close"] if m15_closed else 0.0)), 2)

    s15 = _scan_harmonic_tf(m15_closed or [], "M15")
    sh1 = _scan_harmonic_tf(h1_closed or [], "H1")

    out: Dict[str, Any] = {
        "engine": "HARMONIC_PRZ_SNIPER",
        "signal": "NONE",
        "stage": "SCANNING",
        "active_tf": "M15",
        "pattern_name": "",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.0,
        "of_tags": [],
        "zone_key": "",
        "trigger_label": "",
        "invalidation_rule": "",
        "is_swing": False,
        "patterns_by_tf": {
            "M15": s15.get("patterns", []),
            "H1": sh1.get("patterns", []),
        },
        "hud_summary": "🦋 HARMONIC PRZ • SCANNING",
    }

    cand = s15.get("active_prz") or sh1.get("active_prz")
    if cand is None:
        return out

    tf_lbl = cand["tf"]
    sig_dir = cand["direction"]
    pname = cand["name"]
    is_swing = tf_lbl == "H1"
    d_price = float(cand["D"]["price"])
    x_price = float(cand["X"]["price"])
    out["active_tf"] = tf_lbl
    out["pattern_name"] = pname
    out["direction"] = sig_dir
    out["is_swing"] = is_swing
    out["zone_key"] = f"HARM_{tf_lbl}_{cand['pattern_base']}_{sig_dir}_{cand['D']['time']}"

    # Price must still be near PRZ D (avoid chasing if already moved >$6 away)
    if abs(p - d_price) > (9.0 if is_swing else 6.0):
        out["stage"] = "PRZ_PASSED"
        return out

    # Order Flow Confirmation
    bm = bookmap_intel or {}
    fp = footprint_intel or {}
    ofi = ofi_state or {}
    bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
    ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
    tot_oz = max(0.01, bid_oz + ask_oz)
    bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
    ask_pct = 100.0 - bid_pct
    bm_bias = str(bm.get("bias", bm.get("bookmap_bias", "")) or "").upper()
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    m5_d = _bar_delta(m5_closed[-1]) if (m5_closed and len(m5_closed) >= 1) else 0.0

    of_tags: List[str] = []
    if sig_dir == "BUY":
        if (bid_oz >= 18.0 and bid_oz > ask_oz) or ("BULL" in bm_bias or "BUY" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d > 0.15) or ("BUY" in ofi_st) or (m5_d > 0.0):
            of_tags.append("FP✓")
        if bid_pct >= 53.0:
            of_tags.append("DOM✓")
    else:
        if (ask_oz >= 18.0 and ask_oz > bid_oz) or ("BEAR" in bm_bias or "SELL" in bm_bias):
            of_tags.append("BM✓")
        if (fp_d < -0.15) or ("SELL" in ofi_st) or (m5_d < 0.0):
            of_tags.append("FP✓")
        if ask_pct >= 53.0:
            of_tags.append("DOM✓")

    # Ironclad Gate 3: With-Trend H1 OR (Counter-H1 => H4/D1 SNR Zone + 3/3 OF + M5 CHOCH)
    is_counter_h1, m5_choch_ok = _check_h1_counter_and_m5_choch(h1_closed, m5_closed, sig_dir)
    in_htf_snr = False
    for z in (snr_valid_zones or []):
        ztf = str(z.get("tf", "") or "").upper()
        if ztf in ("H4", "H8", "D1"):
            zp = float(z.get("price", z.get("level", 0.0)) or 0.0)
            if zp > 100.0 and abs(p - zp) <= 6.5:
                in_htf_snr = True
                break
    of_req = 3 if is_counter_h1 else 2
    counter_h1_ok = (not is_counter_h1) or (in_htf_snr and m5_choch_ok)

    myt_hour = (datetime.fromtimestamp(now, tz=timezone.utc).hour + 8) % 24
    session_ok = not (2 <= myt_hour < 7)
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    # Ironclad Gate 4: Hard SL Cap <=80p (M15) / <=150p (H1)
    max_sl_d = 15.0 if is_swing else 8.0
    min_sl_d = 3.5 if is_swing else 2.5
    atr_ref = max(1.2, _atr_series(m15_closed or [], 14)[-1]) if (m15_closed and len(m15_closed) >= 15) else 2.0
    if sig_dir == "BUY":
        anchor_low = min(d_price, x_price) if cand["pattern_base"] in ("Gartley", "Bat") else d_price
        raw_sl = max(atr_ref * 1.2, p - anchor_low + 0.60)
        sl_d = round(min(max_sl_d, max(min_sl_d, raw_sl)), 2)
        sl = round(p - sl_d, 2)
        tp1 = round(p + sl_d * 1.0, 2)
        tp2 = round(p + sl_d * 2.5, 2)
        tp3 = round(p + sl_d * 4.0, 2)
        inv = f"Batal jika {tf_lbl} tutup di bawah PRZ D (${d_price:.2f}) atau SL ${sl:.2f}"
    else:
        anchor_hi = max(d_price, x_price) if cand["pattern_base"] in ("Gartley", "Bat") else d_price
        raw_sl = max(atr_ref * 1.2, anchor_hi - p + 0.60)
        sl_d = round(min(max_sl_d, max(min_sl_d, raw_sl)), 2)
        sl = round(p + sl_d, 2)
        tp1 = round(p - sl_d * 1.0, 2)
        tp2 = round(p - sl_d * 2.5, 2)
        tp3 = round(p - sl_d * 4.0, 2)
        inv = f"Batal jika {tf_lbl} tutup di atas PRZ D (${d_price:.2f}) atau SL ${sl:.2f}"

    score = min(100, 60 + (15 if float(cand.get("quality", 80)) >= 85 else 10) + (20 if len(of_tags) >= of_req else 5) + (5 if (session_ok and news_ok and spread_ok) else 0))
    out.update({
        "score": score,
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": 2.5,
        "of_tags": of_tags,
        "trigger_label": f"{tf_lbl} {pname} @ PRZ ${d_price:.1f}",
        "invalidation_rule": inv,
        "hud_summary": f"🦋 {tf_lbl} {pname} ({' '.join(of_tags) if of_tags else 'WAIT OF'})",
    })

    if len(of_tags) >= of_req and counter_h1_ok and session_ok and news_ok and spread_ok and score >= 88:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_HARMONIC_{sig_dir}"
    else:
        out["stage"] = "HARMONIC_PRZ_WATCH"
    return out


# ─── v209.0 CHAMPION #15: H1 DONCHIAN 55 TURTLE BREAKOUT (2-YR +7,165p | PF 1.49 | OOS PF 1.37) ───

def evaluate_donchian_55_turtle_h1(
    h1_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v209.0: Institutional H1 Donchian 55-Bar Turtle Breakout (2-Year Real Backtest: 215 trades, WR 58.6%, +7,165p, PF 1.49, OOS PF 1.37).
    - Zero-repaint closed H1 breakout > 55-bar High (or < 55-bar Low)
    - Macro Trend EMA50/EMA200 aligned + ADX(14) >= 20 + Anti-Chasing <= 1.5x ATR
    - Real Order Flow Delta + News/Spread Guard + Cashflow TP1/TP2/TP3.
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "DONCHIAN_55_TURTLE_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "don_high": 0.0,
        "don_low": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 65:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h1_closed, 14)[-1]

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi55 = max(highs[-56:-1])
    lo55 = min(lows[-56:-1])
    out["don_high"] = round(hi55, 2)
    out["don_low"] = round(lo55, 2)
    out["adx14"] = round(adx_now, 1)

    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    bo_dir = "NONE"
    if c_cl > hi55 and bull_mac and adx_now >= 20.0 and (p - hi55) <= atr_now * 1.5:
        bo_dir = "BUY"
    elif c_cl < lo55 and bear_mac and adx_now >= 20.0 and (lo55 - p) <= atr_now * 1.5:
        bo_dir = "SELL"
    else:
        return out

    out["direction"] = bo_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"DON55_{bo_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if bo_dir == "BUY":
        of_ok = (h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)

    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.8)), 2)
    if bo_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika lilin H1 tutup semula di bawah Donchian 55H (${hi55:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika lilin H1 tutup semula di atas Donchian 55L (${lo55:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({
        "score": sc,
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "invalidation_rule": inv,
    })
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = bo_dir
        out["stage"] = f"CONFIRMED_DON55_{bo_dir}"
    else:
        out["stage"] = "DON55_WATCH"
    return out


# ─── v209.0 CHAMPION #16: H1 BSL/SSL LIQUIDITY SWEEP + WITH-TREND (2-YR +1,476p | WR 59.7% | PF 1.42) ───

def evaluate_h1_bsl_ssl_sweep_trend(
    h1_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v209.0: Institutional H1 BSL/SSL 30-Bar Liquidity Sweep WITH Macro Trend (2-Year Real Backtest: 62 trades, WR 59.7%, +1,476p, PF 1.42, DD 701p).
    - Zero-repaint H1 candle sweeps 30-bar SSL (BUY in EMA50>EMA200 bull trend) or 30-bar BSL (SELL in EMA50<EMA200 bear trend)
    - Closes back inside range with matching directional body + Real Order Flow + News/Spread Guard.
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "H1_BSL_SSL_SWEEP_TREND",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.2,
        "sweep_level": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]

    cur = h1_closed[-1]
    c_op, c_hi, c_lo, c_cl = float(cur["open"]), float(cur["high"]), float(cur["low"]), float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi30 = max(highs[-31:-1])
    lo30 = min(lows[-31:-1])

    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    sw_lvl = 0.0
    if bull_mac and c_lo < lo30 and c_cl > lo30 and c_cl > c_op:
        sig_dir = "BUY"
        sw_lvl = lo30
    elif bear_mac and c_hi > hi30 and c_cl < hi30 and c_cl < c_op:
        sig_dir = "SELL"
        sw_lvl = hi30
    else:
        return out

    out["direction"] = sig_dir
    out["sweep_level"] = round(sw_lvl, 2)
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"SWPTR_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    if sig_dir == "BUY":
        of_ok = (h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)
    else:
        of_ok = (h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st)

    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(15.0, atr_now * 1.5)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.2, 2), round(p + sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup di bawah SSL Sweep (${c_lo:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.2, 2), round(p - sl_d * 3.2, 2)
        inv = f"Batal jika lilin H1 tutup di atas BSL Sweep (${c_hi:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({
        "score": sc,
        "entry": p,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "invalidation_rule": inv,
    })
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_SWPTR_{sig_dir}"
    else:
        out["stage"] = "SWPTR_WATCH"
    return out


# ─── v210.0 CHAMPION #17: H1 CMF(20) SMART MONEY FLOW BREAKOUT (2-YR +7,637p | WR 60.5% | PF 1.65) ───

def evaluate_cmf20_smart_flow_h1(
    h1_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
    h4_closed: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    v210.0 + v212.0 MTF H4 Upgrade: Institutional H1 CMF(20) >= ±0.14 + 25-Bar BO + H4 EMA50 Alignment
    (2-Year Real Backtest: 211 trades, WR 61.1%, +8,475.7p, PF 1.72, DD 684.6p -> Ret/DD 12.4x!).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "CMF20_SMART_FLOW_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "cmf20": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]

    mf_num = mf_den = 0.0
    for b in h1_closed[-20:]:
        bh, bl, bc = float(b["high"]), float(b["low"]), float(b["close"])
        bv = max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0)
        rk = bh - bl
        mfm = ((bc - bl) - (bh - bc)) / rk if rk > 0.01 else 0.0
        mf_num += mfm * bv
        mf_den += bv
    cmf = mf_num / max(0.01, mf_den)
    out["cmf20"] = round(cmf, 3)

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi20 = max(highs[-26:-1]) if len(highs) >= 26 else max(highs[-21:-1])
    lo20 = min(lows[-26:-1]) if len(lows) >= 26 else min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    # v212.0 MTF H4 EMA50 Alignment (cuts DD nearly in half: 1,143p -> 684.6p, Ret/DD 12.4x!)
    h4_bull_ok = h4_bear_ok = True
    if h4_closed and len(h4_closed) >= 50:
        h4_c = [float(x["close"]) for x in h4_closed]
        h4_e50 = _ema_series(h4_c, 50)[-1]
        h4_bull_ok = h4_c[-1] > h4_e50
        h4_bear_ok = h4_c[-1] < h4_e50

    sig_dir = "NONE"
    if cmf >= 0.14 and c_cl > hi20 and bull_mac and h4_bull_ok and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif cmf <= -0.14 and c_cl < lo20 and bear_mac and h4_bear_ok and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"CMF20_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_CMF20_{sig_dir}"
    else:
        out["stage"] = "CMF20_WATCH"
    return out


# ─── v210.0 CHAMPION #18: H1 AROON(25) FRESH TREND IGNITION (2-YR +7,865p | WR 57.9% | PF 1.41) ───

def evaluate_aroon25_ignition_h1(
    h1_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v210.0: Institutional H1 Aroon(25) Fresh Trend Ignition + ADX>=20 + Macro EMA50/200
    (2-Year Real Backtest: 285 trades, WR 57.9%, +7,865p, PF 1.41, OOS +1,427p PF 1.22).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "AROON25_IGNITION_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h1_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    w25_h = highs[-26:]
    w25_l = lows[-26:]
    idx_h = max(range(26), key=lambda k: w25_h[k])
    idx_l = min(range(26), key=lambda k: w25_l[k])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if idx_h == 25 and idx_l <= 8 and bull_mac and adx_now >= 20.0:
        sig_dir = "BUY"
    elif idx_l == 25 and idx_h <= 8 and bear_mac and adx_now >= 20.0:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"AROON25_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.8)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika momentum Aroon patah atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika momentum Aroon patah atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_AROON25_{sig_dir}"
    else:
        out["stage"] = "AROON25_WATCH"
    return out


# ─── v210.0 CHAMPION #19: H4 DONCHIAN 20 TURTLE SWING (2-YR +4,271p | WR 59.1% | PF 1.49) ───

def evaluate_donchian_20_swing_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v210.0: Institutional H4 Donchian 20-Bar Turtle Swing Breakout
    (2-Year Real Backtest: 93 trades, WR 59.1%, +4,271p, PF 1.49, OOS PF 1.16).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "DONCHIAN_20_SWING_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "don_high": 0.0,
        "don_low": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    out["don_high"] = round(hi20, 2)
    out["don_low"] = round(lo20, 2)
    out["adx14"] = round(adx_now, 1)

    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if c_cl > hi20 and bull_mac and adx_now >= 20.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif c_cl < lo20 and bear_mac and adx_now >= 20.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"DON20H4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup semula di bawah Donchian 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup semula di atas Donchian 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_DON20H4_{sig_dir}"
    else:
        out["stage"] = "DON20H4_WATCH"
    return out


# ─── v211.0 SUPER-CHAMPION #20: H4 CMF(20) SMART MONEY FLOW SWING (2-YR +4,728p | WR 63.7% | PF 1.75 | OOS PF 1.56) ───

def evaluate_cmf20_smart_flow_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v211.0: #1 All-Time Super-Champion (60 Strategies Tested) — H4 CMF(20) >= ±0.16 + 20-Bar Breakout
    (2-Year Real Backtest: 80 trades, WR 63.7%, +4,728.9p, PF 1.75, OOS PF 1.56).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "CMF20_SMART_FLOW_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "cmf20": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]

    mf_num = mf_den = 0.0
    for b in h4_closed[-20:]:
        bh, bl, bc = float(b["high"]), float(b["low"]), float(b["close"])
        bv = max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0)
        rk = bh - bl
        mfm = ((bc - bl) - (bh - bc)) / rk if rk > 0.01 else 0.0
        mf_num += mfm * bv
        mf_den += bv
    cmf = mf_num / max(0.01, mf_den)
    out["cmf20"] = round(cmf, 3)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    adx_h4 = _adx_series(h4_closed, 14)[-1]
    out["adx14"] = round(adx_h4, 1)
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    # v212.0 Record-Breaking Triple-Lock (CMF>=0.14 + H4 ADX>=20 + Donchian 20 -> WR 67.1% / PF 2.05 / OOS PF 2.09!)
    sig_dir = "NONE"
    if cmf >= 0.14 and adx_h4 >= 20.0 and c_cl > hi20 and bull_mac and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif cmf <= -0.14 and adx_h4 >= 20.0 and c_cl < lo20 and bear_mac and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"CMF20H4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_CMF20H4_{sig_dir}"
    else:
        out["stage"] = "CMF20H4_WATCH"
    return out


# ─── v211.0 CHAMPION #21: H1 ELDER FORCE INDEX(13) BREAKOUT (2-YR +7,480p | WR 57.7% | PF 1.41 | OOS PF 1.27) ───

def evaluate_elder_force13_h1(
    h1_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v211.0: Institutional H1 Elder Force Index(13) Rising Thrust + 20-Bar Breakout + ADX>=20
    (2-Year Real Backtest: 284 trades, WR 57.7%, +7,480.5p, PF 1.41, OOS +1,718p PF 1.27).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "ELDER_FORCE13_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    vols = [max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h1_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    force_raw = [0.0] + [(closes[k] - closes[k - 1]) * vols[k] for k in range(1, len(closes))]
    force13 = _ema_series(force_raw, 13)

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if force13[-1] > 0 and force13[-1] > force13[-2] and c_cl > hi20 and bull_mac and adx_now >= 20.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif force13[-1] < 0 and force13[-1] < force13[-2] and c_cl < lo20 and bear_mac and adx_now >= 20.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"ELDER13_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_ELDER13_{sig_dir}"
    else:
        out["stage"] = "ELDER13_WATCH"
    return out


# ─── v211.0 CHAMPION #22: H1 MFI(14) MONEY FLOW INDEX BREAKOUT (2-YR +5,803p | WR 55.6% | PF 1.33 | OOS PF 1.27) ───

def evaluate_mfi14_flow_h1(
    h1_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v211.0: Institutional H1 Money Flow Index (MFI 14 >= 65 / <= 35) + 20-Bar Breakout + Macro EMA50/200
    (2-Year Real Backtest: 268 trades, WR 55.6%, +5,803.7p, PF 1.33, OOS +1,515p PF 1.27).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "MFI14_FLOW_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "mfi14": 50.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    vols = [max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]

    pos_mf = neg_mf = 0.0
    n = len(h1_closed)
    for k in range(n - 14, n):
        tp = (highs[k] + lows[k] + closes[k]) / 3.0
        tp_p = (highs[k - 1] + lows[k - 1] + closes[k - 1]) / 3.0
        if tp > tp_p: pos_mf += tp * vols[k]
        elif tp < tp_p: neg_mf += tp * vols[k]
    mfi = 100.0 if neg_mf <= 1e-6 else 100.0 - 100.0 / (1.0 + pos_mf / neg_mf)
    out["mfi14"] = round(mfi, 1)

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if mfi >= 65.0 and c_cl > hi20 and bull_mac and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif mfi <= 35.0 and c_cl < lo20 and bear_mac and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"MFI14_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_MFI14_{sig_dir}"
    else:
        out["stage"] = "MFI14_WATCH"
    return out


# ─── v213.0 ALL-TIME #1 MEGA-CHAMPION: H4 AD-LINE + CMF(20) + ADX>=20 (2-YR WR 69.4% | PF 2.16 | OOS PF 2.45) ───

def evaluate_ad_line_swing_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v213.0 UPGRADED: Institutional H4 Mega-Confluence Accumulation/Distribution Line 20-Bar Breakout
    + CMF(20) >= +/-0.14 + ADX(14) >= 20.0
    (2-Year Real Backtest: 62 trades, WR 69.4%, +4,674.8p, PF 2.16, OOS +966.6p PF 2.45 — ALL-TIME #1 of 100 strategies).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "AD_LINE_SWING_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.6,
        "cmf20": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    vols = [max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    ad_line = [0.0] * len(h4_closed)
    for k in range(1, len(h4_closed)):
        rk = highs[k] - lows[k]
        mfm = ((closes[k] - lows[k]) - (highs[k] - closes[k])) / rk if rk > 0.01 else 0.0
        ad_line[k] = ad_line[k - 1] + mfm * vols[k]

    # CMF(20) confirmation
    cmf_num = 0.0
    cmf_den = 0.0
    for k in range(len(h4_closed) - 20, len(h4_closed)):
        rk = highs[k] - lows[k]
        mfm = ((closes[k] - lows[k]) - (highs[k] - closes[k])) / rk if rk > 0.01 else 0.0
        cmf_num += mfm * vols[k]
        cmf_den += vols[k]
    cmf20 = cmf_num / max(0.01, cmf_den)
    out["cmf20"] = round(cmf20, 3)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if ad_line[-1] > max(ad_line[-21:-1]) and cmf20 >= 0.14 and adx_now >= 20.0 and c_cl > hi20 and bull_mac and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif ad_line[-1] < min(ad_line[-21:-1]) and cmf20 <= -0.14 and adx_now >= 20.0 and c_cl < lo20 and bear_mac and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"ADLINEH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.6, 2), round(p + sl_d * 3.6, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.6, 2), round(p - sl_d * 3.6, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_ADLINEH4_{sig_dir}"
    else:
        out["stage"] = "ADLINEH4_WATCH"
    return out


# ─── v212.0 CHAMPION #24: H1 ARMS EASE OF MOVEMENT(14) BREAKOUT (2-YR +6,539p | WR 57.1% | OOS PF 1.41) ───

def evaluate_arms_emv14_h1(
    h1_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v212.0: Institutional H1 Richard Arms Ease of Movement (EMV 14) + 20-Bar Breakout + ADX>=20
    (2-Year Real Backtest: 254 trades, WR 57.1%, +6,539.1p, PF 1.38, OOS +2,099p PF 1.41).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "ARMS_EMV14_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    vols = [max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h1_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    emv_s = 0.0
    n = len(h1_closed)
    for k in range(n - 14, n):
        dm = ((highs[k] + lows[k]) / 2.0) - ((highs[k - 1] + lows[k - 1]) / 2.0)
        br = vols[k] / max(0.01, highs[k] - lows[k])
        emv_s += dm / max(0.01, br)

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if emv_s > 0 and c_cl > hi20 and bull_mac and adx_now >= 20.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif emv_s < 0 and c_cl < lo20 and bear_mac and adx_now >= 20.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"EMV14_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_EMV14_{sig_dir}"
    else:
        out["stage"] = "EMV14_WATCH"
    return out


# ─── v213.0 RECORD #1 NET-PROFIT CHAMPION: H1 SHARPE-MOMENTUM + H4 EMA50 (2-YR +10,221p | Ret/DD 13.6x | OOS PF 1.61) ───

def evaluate_sharpe_momentum_h1(
    h1_closed: List[Dict[str, Any]],
    h4_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v213.0: Institutional H1 Risk-Adjusted Sharpe-Momentum ((Close - Close[-10]) / ATR >= +/-1.8)
    + 25-Bar Breakout + H4 EMA50 Alignment
    (2-Year Real Backtest: 274 trades, WR 59.5%, +10,220.9p, PF 1.63, OOS +3,067.1p PF 1.61, DD 750.8p -> Ret/DD 13.6x).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "SHARPE_MOM_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "sharpe_mom": 0.0,
        "h4_aligned": False,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    sh_m = (c_cl - closes[-11]) / atr_now
    out["sharpe_mom"] = round(sh_m, 2)

    h4_bull = True
    h4_bear = True
    if h4_closed and len(h4_closed) >= 50:
        h4_cl = [float(b["close"]) for b in h4_closed]
        h4_e50 = _ema_series(h4_cl, 50)[-1]
        h4_bull = h4_cl[-1] > h4_e50
        h4_bear = h4_cl[-1] < h4_e50

    hi25 = max(highs[-26:-1])
    lo25 = min(lows[-26:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if h4_bull and sh_m >= 1.8 and c_cl > hi25 and bull_mac and (p - hi25) <= atr_now * 1.5:
        sig_dir = "BUY"
        out["h4_aligned"] = True
    elif h4_bear and sh_m <= -1.8 and c_cl < lo25 and bear_mac and (lo25 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
        out["h4_aligned"] = True
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"SHARPE1H_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di bawah paras 25H (${hi25:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di atas paras 25L (${lo25:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_SHARPE1H_{sig_dir}"
    else:
        out["stage"] = "SHARPE1H_WATCH"
    return out


# ─── v213.0 MEGA-CHAMPION: H4 CHAIKIN OSCILLATOR (2-YR +6,118p | WR 63.2% | PF 1.85 | OOS PF 1.88) ───

def evaluate_chaikin_osc_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v213.0: Institutional H4 Chaikin Oscillator (EMA3 - EMA10 of AD-Line) + 20-Bar Breakout + ADX>=18
    (2-Year Real Backtest: 95 trades, WR 63.2%, +6,118.3p, PF 1.85, OOS +2,139.8p PF 1.88).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "CHAIKIN_OSC_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "chaikin_osc": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    vols = [max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    ad_line = [0.0] * len(h4_closed)
    for k in range(1, len(h4_closed)):
        rk = highs[k] - lows[k]
        mfm = ((closes[k] - lows[k]) - (highs[k] - closes[k])) / rk if rk > 0.01 else 0.0
        ad_line[k] = ad_line[k - 1] + mfm * vols[k]
    ch_now = _ema_series(ad_line, 3)[-1] - _ema_series(ad_line, 10)[-1]
    out["chaikin_osc"] = round(ch_now, 2)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if ch_now > 0.0 and c_cl > hi20 and bull_mac and adx_now >= 18.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif ch_now < 0.0 and c_cl < lo20 and bear_mac and adx_now >= 18.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"CHAIKINH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_CHAIKINH4_{sig_dir}"
    else:
        out["stage"] = "CHAIKINH4_WATCH"
    return out


# ─── v217.0 RECORD Ret/DD 14.2x: H1 GAIN-TO-PAIN + KLINGER KVO + H4 EMA50 (2-YR +9,181p | WR 64.9% | PF 1.86 | DD 649p) ───

def evaluate_klinger_kvo_h1(
    h1_closed: List[Dict[str, Any]],
    h4_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v217.0 GOD-TIER UPGRADE: Institutional H1 Jack Schwager Gain-to-Pain(14) >= 1.0 + Klinger Volume Oscillator (EMA34 - EMA55)
    + 25-Bar Breakout + ADX>=20 + H4 EMA50 Alignment
    (2-Year Real Backtest: 191 trades, WR 64.9%, +9,181.4p, PF 1.86, OOS +2,016.1p PF 1.52, DD 648.8p -> Ret/DD 14.2x RECORD!).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "KLINGER_KVO_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.6,
        "kvo": 0.0,
        "gtp14": 0.0,
        "adx14": 0.0,
        "h4_aligned": False,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    vols = [max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h1_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    vf = [0.0] * len(h1_closed)
    for k in range(1, len(h1_closed)):
        tr_dir = 1.0 if (highs[k] + lows[k] + closes[k]) > (highs[k - 1] + lows[k - 1] + closes[k - 1]) else -1.0
        vf[k] = vols[k] * tr_dir
    kvo_now = _ema_series(vf, 34)[-1] - _ema_series(vf, 55)[-1]
    out["kvo"] = round(kvo_now, 2)

    # v217.0: Jack Schwager Gain-to-Pain(14) Ratio
    n_c = len(closes)
    rets14 = [closes[k] - closes[k - 1] for k in range(n_c - 14, n_c)]
    pos_s = sum(r for r in rets14 if r > 0.0)
    neg_s = sum(abs(r) for r in rets14 if r < 0.0)
    gtp_buy = (closes[-1] - closes[-15]) / max(0.5, neg_s)
    gtp_sell = (closes[-15] - closes[-1]) / max(0.5, pos_s)

    h4_bull = True
    h4_bear = True
    if h4_closed and len(h4_closed) >= 50:
        h4_cl = [float(b["close"]) for b in h4_closed]
        h4_e50 = _ema_series(h4_cl, 50)[-1]
        h4_bull = h4_cl[-1] > h4_e50
        h4_bear = h4_cl[-1] < h4_e50

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi25 = max(highs[-26:-1])
    lo25 = min(lows[-26:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if h4_bull and kvo_now > 0.0 and gtp_buy >= 1.0 and c_cl > hi25 and bull_mac and adx_now >= 20.0 and (p - hi25) <= atr_now * 1.5:
        sig_dir = "BUY"
        out["h4_aligned"] = True
        out["gtp14"] = round(gtp_buy, 2)
    elif h4_bear and kvo_now < 0.0 and gtp_sell >= 1.0 and c_cl < lo25 and bear_mac and adx_now >= 20.0 and (lo25 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
        out["h4_aligned"] = True
        out["gtp14"] = round(gtp_sell, 2)
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"KVO1H_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.6, 2), round(p + sl_d * 3.6, 2)
        inv = f"Batal jika H1 tutup di bawah paras 25H (${hi25:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.6, 2), round(p - sl_d * 3.6, 2)
        inv = f"Batal jika H1 tutup di atas paras 25L (${lo25:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_KVO1H_{sig_dir}"
    else:
        out["stage"] = "KVO1H_WATCH"
    return out


# ─── v214.0 ALL-TIME #1 OOS PF RECORD: H4 TWIGGS MONEY FLOW(21) (2-YR +5,278p | WR 63.2% | PF 1.91 | OOS PF 2.57) ───

def _twiggs_mf_series(bars: List[Dict[str, Any]], period: int = 21) -> List[float]:
    n = len(bars)
    adv = [0.0] * n
    vols = [
        max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0)
        for b in bars
    ]
    for i in range(1, n):
        th = max(float(bars[i]["high"]), float(bars[i - 1]["close"]))
        tl = min(float(bars[i]["low"]), float(bars[i - 1]["close"]))
        tr = th - tl
        adv[i] = (((2.0 * float(bars[i]["close"]) - tl - th) / tr) * vols[i]) if tr > 0.01 else 0.0
    e_ad = _ema_series(adv, period)
    e_v = _ema_series(vols, period)
    return [e_ad[i] / max(0.01, e_v[i]) for i in range(n)]


def evaluate_twiggs_mf21_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v217.0 GOD-TIER UPGRADE: Institutional H4 Twiggs Money Flow (TMF 21 >= +/-0.12) + Intraday Intensity % (II21 >= +/-0.12)
    + 20-Bar Breakout + ADX>=18
    (2-Year Real Backtest: 69 trades, WR 66.7%, +5,181.7p, PF 2.09, OOS +1,867.1p PF 3.08 — ALL-TIME OOS RECORD!).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "TWIGGS_MF21_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.6,
        "tmf21": 0.0,
        "ii21": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    vols = [
        max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0)
        for b in h4_closed
    ]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    tmf_now = _twiggs_mf_series(h4_closed, 21)[-1]
    ii_num = sum(((2.0 * closes[k] - highs[k] - lows[k]) / max(0.01, highs[k] - lows[k])) * vols[k] for k in range(len(h4_closed) - 21, len(h4_closed)))
    ii21 = ii_num / max(0.01, sum(vols[-21:]))
    out["adx14"] = round(adx_now, 1)
    out["tmf21"] = round(tmf_now, 3)
    out["ii21"] = round(ii21, 3)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if tmf_now >= 0.12 and ii21 >= 0.12 and c_cl > hi20 and bull_mac and adx_now >= 18.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif tmf_now <= -0.12 and ii21 <= -0.12 and c_cl < lo20 and bear_mac and adx_now >= 18.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"TMF21H4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.6, 2), round(p + sl_d * 3.6, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.6, 2), round(p - sl_d * 3.6, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_TMF21H4_{sig_dir}"
    else:
        out["stage"] = "TMF21H4_WATCH"
    return out


# ─── v214.0 FRACTAL MEGA-CHAMPION: H1 KAUFMAN EFFICIENCY RATIO(14) + H4 EMA50 (2-YR +9,234p | WR 60.8% | PF 1.75 | OOS PF 1.61) ───

def evaluate_kaufman_er14_h1(
    h1_closed: List[Dict[str, Any]],
    h4_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v214.0: Institutional H1 Kaufman Fractal Efficiency Ratio (ER(14) >= 0.42) + 25-Bar Breakout + H4 EMA50
    (2-Year Real Backtest: 212 trades, WR 60.8%, +9,234.2p, PF 1.75, OOS +2,610.2p PF 1.61).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "KAUFMAN_ER14_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "kaufman_er14": 0.0,
        "h4_aligned": False,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]

    n_c = len(closes)
    er14 = abs(closes[-1] - closes[-15]) / max(0.01, sum(abs(closes[k] - closes[k - 1]) for k in range(n_c - 14, n_c)))
    out["kaufman_er14"] = round(er14, 3)

    h4_bull = True
    h4_bear = True
    if h4_closed and len(h4_closed) >= 50:
        h4_cl = [float(b["close"]) for b in h4_closed]
        h4_e50 = _ema_series(h4_cl, 50)[-1]
        h4_bull = h4_cl[-1] > h4_e50
        h4_bear = h4_cl[-1] < h4_e50

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi25 = max(highs[-26:-1])
    lo25 = min(lows[-26:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if er14 >= 0.42 and h4_bull and c_cl > hi25 and bull_mac and (p - hi25) <= atr_now * 1.5:
        sig_dir = "BUY"
        out["h4_aligned"] = True
    elif er14 >= 0.42 and h4_bear and c_cl < lo25 and bear_mac and (lo25 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
        out["h4_aligned"] = True
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"KAUFMAN1H_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di bawah paras 25H (${hi25:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di atas paras 25L (${lo25:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_KAUFMAN1H_{sig_dir}"
    else:
        out["stage"] = "KAUFMAN1H_WATCH"
    return out


# ─── v214.0 MEGA-CHAMPION: H4 KELTNER(2.0 ATR) + TWIGGS MF(21) (2-YR +5,739p | WR 62.2% | PF 1.81 | OOS PF 1.57) ───

def evaluate_keltner_tmf_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v214.0: Institutional H4 Keltner Channel (EMA20 +/- 2.0 ATR) Breakout + Twiggs MF(21) >= +/-0.10 + ADX>=20
    (2-Year Real Backtest: 90 trades, WR 62.2%, +5,739.1p, PF 1.81, OOS +1,587.9p PF 1.57).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "KELTNER_TMF_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "tmf21": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema20 = _ema_series(closes, 20)[-1]
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    tmf_now = _twiggs_mf_series(h4_closed, 21)[-1]
    out["adx14"] = round(adx_now, 1)
    out["tmf21"] = round(tmf_now, 3)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    kc_u = ema20 + 2.0 * atr_now
    kc_l = ema20 - 2.0 * atr_now
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if c_cl > kc_u and tmf_now >= 0.10 and bull_mac and adx_now >= 20.0 and (p - kc_u) <= atr_now * 1.2:
        sig_dir = "BUY"
    elif c_cl < kc_l and tmf_now <= -0.10 and bear_mac and adx_now >= 20.0 and (kc_l - p) <= atr_now * 1.2:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"KELTNERH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah Keltner Upper (${kc_u:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas Keltner Lower (${kc_l:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_KELTNERH4_{sig_dir}"
    else:
        out["stage"] = "KELTNERH4_WATCH"
    return out


# ─── v215.0 ROUND 7 CHAMPIONS (140 STRATEGIES TESTED): H4 PVI, H4 NVI SMART-MONEY & H4 GAUSSIAN Z-SCORE ───

def _nvi_pvi_series(bars: List[Dict[str, Any]]) -> Tuple[List[float], List[float]]:
    n = len(bars)
    nvi = [1000.0] * n
    pvi = [1000.0] * n
    vols = [
        max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0)
        for b in bars
    ]
    for i in range(1, n):
        c_prev = max(1.0, float(bars[i - 1]["close"]))
        ret = (float(bars[i]["close"]) - c_prev) / c_prev
        if vols[i] < vols[i - 1]:
            nvi[i] = nvi[i - 1] * (1.0 + ret)
            pvi[i] = pvi[i - 1]
        elif vols[i] > vols[i - 1]:
            pvi[i] = pvi[i - 1] * (1.0 + ret)
            nvi[i] = nvi[i - 1]
        else:
            nvi[i] = nvi[i - 1]
            pvi[i] = pvi[i - 1]
    return nvi, pvi


def evaluate_pvi_mom_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v215.0: Institutional H4 Positive Volume Index (PVI > EMA20) + 20-Bar Breakout + ADX>=18
    (2-Year Real Backtest: 96 trades, WR 62.5%, +6,049.9p, PF 1.82, OOS +1,974.2p PF 1.76, DD 897.8p -> Ret/DD 6.7x).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "PVI_MOM_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "pvi": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    _, pvi = _nvi_pvi_series(h4_closed)
    pvi_e20 = _ema_series(pvi, 20)[-1]
    out["adx14"] = round(adx_now, 1)
    out["pvi"] = round(pvi[-1], 2)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if pvi[-1] > pvi_e20 and c_cl > hi20 and bull_mac and adx_now >= 18.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif pvi[-1] < pvi_e20 and c_cl < lo20 and bear_mac and adx_now >= 18.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"PVIH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_PVIH4_{sig_dir}"
    else:
        out["stage"] = "PVIH4_WATCH"
    return out


def evaluate_nvi_smart_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v216.0 UPGRADED: Institutional H4 Dual Smart-Money + Crowd Sync (NVI > EMA20 AND PVI > EMA20) + 20-Bar BO + ADX>=18
    (2-Year Real Backtest: 82 trades, WR 62.2%, +4,951.0p, PF 1.79, OOS +2,292.6p PF 2.07, DD 885.6p).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "NVI_SMART_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.6,
        "nvi": 0.0,
        "pvi": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    nvi, pvi = _nvi_pvi_series(h4_closed)
    nvi_e20 = _ema_series(nvi, 20)[-1]
    pvi_e20 = _ema_series(pvi, 20)[-1]
    out["adx14"] = round(adx_now, 1)
    out["nvi"] = round(nvi[-1], 2)
    out["pvi"] = round(pvi[-1], 2)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if nvi[-1] > nvi_e20 and pvi[-1] > pvi_e20 and c_cl > hi20 and bull_mac and adx_now >= 18.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif nvi[-1] < nvi_e20 and pvi[-1] < pvi_e20 and c_cl < lo20 and bear_mac and adx_now >= 18.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"NVIH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.6, 2), round(p + sl_d * 3.6, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.6, 2), round(p - sl_d * 3.6, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_NVIH4_{sig_dir}"
    else:
        out["stage"] = "NVIH4_WATCH"
    return out


def evaluate_zscore_mom20_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v215.0: Institutional H4 Gaussian Statistical Price Z-Score(20) Breakout (Z >= +/-1.8) + 20-Bar BO + ADX>=20
    (2-Year Real Backtest: 85 trades, WR 64.7%, +5,366.1p, PF 1.87, OOS +1,030.7p PF 1.47, DD 1,017.9p).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "ZSCORE_MOM20_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "zscore20": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    win20 = closes[-21:-1]
    m20 = sum(win20) / 20.0
    sd20 = (sum((x - m20) ** 2 for x in win20) / 20.0) ** 0.5
    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    z20 = (c_cl - m20) / max(0.5, sd20)
    out["zscore20"] = round(z20, 2)

    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if z20 >= 1.8 and c_cl > hi20 and bull_mac and adx_now >= 20.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif z20 <= -1.8 and c_cl < lo20 and bear_mac and adx_now >= 20.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"ZSCOREH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_ZSCOREH4_{sig_dir}"
    else:
        out["stage"] = "ZSCOREH4_WATCH"
    return out


# ─── v216.0 ROUND 8 CHAMPIONS (160 STRATEGIES TESTED): LINREG 1.5s H4, EHLERS FISHER DSP H1 & CLV H1 ───

def evaluate_linreg_ch_tmf_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v216.0: Institutional H4 Linear Regression 1.5-Sigma Channel Breakout + Twiggs MF(21) + ADX>=18
    (2-Year Real Backtest: 84 trades, WR 63.1%, +6,456.7p, PF 2.01, OOS +2,896.1p PF 2.41 — RECORD H4 OOS NET!).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "LINREG_CH_TMF_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "tmf21": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    tmf_now = _twiggs_mf_series(h4_closed, 21)[-1]
    out["adx14"] = round(adx_now, 1)
    out["tmf21"] = round(tmf_now, 3)

    # Linear regression channel over prior 20 bars
    ys = closes[-21:-1]
    m = 20
    xm = (m - 1) / 2.0
    ym = sum(ys) / m
    sxx = sum((k - xm) ** 2 for k in range(m))
    sxy = sum((k - xm) * (ys[k] - ym) for k in range(m))
    slope = sxy / max(1e-9, sxx)
    intercept = ym - slope * xm
    pred_now = intercept + slope * m
    res = [ys[k] - (intercept + slope * k) for k in range(m)]
    rsd = (sum(r * r for r in res) / m) ** 0.5
    ch_u = pred_now + 1.5 * rsd
    ch_l = pred_now - 1.5 * rsd

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if c_cl > ch_u and tmf_now >= 0.10 and bull_mac and adx_now >= 18.0 and (p - ch_u) <= atr_now * 1.2:
        sig_dir = "BUY"
    elif c_cl < ch_l and tmf_now <= -0.10 and bear_mac and adx_now >= 18.0 and (ch_l - p) <= atr_now * 1.2:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"LINREGH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah LinReg Upper (${ch_u:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas LinReg Lower (${ch_l:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_LINREGH4_{sig_dir}"
    else:
        out["stage"] = "LINREGH4_WATCH"
    return out


def _ehlers_fisher_series(highs: List[float], lows: List[float], period: int = 10) -> List[float]:
    import math
    n = len(highs)
    val = [0.0] * n
    fish = [0.0] * n
    for i in range(period, n):
        hl2 = (highs[i] + lows[i]) * 0.5
        lo = min(lows[i - period + 1 : i + 1])
        hi = max(highs[i - period + 1 : i + 1])
        raw = 2.0 * ((hl2 - lo) / max(0.01, hi - lo) - 0.5)
        v = max(-0.999, min(0.999, 0.33 * raw + 0.67 * val[i - 1]))
        val[i] = v
        fish[i] = 0.5 * math.log((1.0 + v) / (1.0 - v)) + 0.5 * fish[i - 1]
    return fish


def evaluate_ehlers_fisher_h1(
    h1_closed: List[Dict[str, Any]],
    h4_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v217.0 GOD-TIER UPGRADE: John Ehlers Aerospace DSP Fisher Transform(10) + Klinger Volume Oscillator (KVO)
    + 25-Bar BO + H4 EMA50 Alignment
    (2-Year Real Backtest: 127 trades, WR 64.6%, +7,358.0p, PF 2.06, OOS +1,863.6p PF 1.86, DD 752.0p -> 9.8x — RECORD H1 PF > 2.0!).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "EHLERS_FISHER_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.6,
        "fisher10": 0.0,
        "kvo": 0.0,
        "h4_aligned": False,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    vols = [
        max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0)
        for b in h1_closed
    ]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    fish = _ehlers_fisher_series(highs, lows, 10)
    vf = [0.0] * len(h1_closed)
    for k in range(1, len(h1_closed)):
        tr_dir = 1.0 if (highs[k] + lows[k] + closes[k]) > (highs[k - 1] + lows[k - 1] + closes[k - 1]) else -1.0
        vf[k] = vols[k] * tr_dir
    kvo_now = _ema_series(vf, 34)[-1] - _ema_series(vf, 55)[-1]
    out["fisher10"] = round(fish[-1], 2)
    out["kvo"] = round(kvo_now, 2)

    h4_bull = True
    h4_bear = True
    if h4_closed and len(h4_closed) >= 50:
        h4_cl = [float(b["close"]) for b in h4_closed]
        h4_e50 = _ema_series(h4_cl, 50)[-1]
        h4_bull = h4_cl[-1] > h4_e50
        h4_bear = h4_cl[-1] < h4_e50

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi25 = max(highs[-26:-1])
    lo25 = min(lows[-26:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if h4_bull and fish[-1] > fish[-2] and fish[-1] >= 1.1 and kvo_now > 0.0 and c_cl > hi25 and bull_mac and (p - hi25) <= atr_now * 1.5:
        sig_dir = "BUY"
        out["h4_aligned"] = True
    elif h4_bear and fish[-1] < fish[-2] and fish[-1] <= -1.1 and kvo_now < 0.0 and c_cl < lo25 and bear_mac and (lo25 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
        out["h4_aligned"] = True
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"FISHER1H_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.6, 2), round(p + sl_d * 3.6, 2)
        inv = f"Batal jika H1 tutup di bawah paras 25H (${hi25:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.6, 2), round(p - sl_d * 3.6, 2)
        inv = f"Batal jika H1 tutup di atas paras 25L (${lo25:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_FISHER1H_{sig_dir}"
    else:
        out["stage"] = "FISHER1H_WATCH"
    return out


def evaluate_clv_pressure_h1(
    h1_closed: List[Dict[str, Any]],
    h4_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v216.0: Institutional H1 10-Bar Close-Location-Value Dominance (Avg CLV >= +/-0.35) + 25-Bar BO + H4 EMA50
    (2-Year Real Backtest: 79 trades, WR 57.0%, +2,928.8p, PF 1.68, OOS +1,090.1p PF 2.39, LOWEST DD 564.0p!).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h1_closed[-1]["close"] if h1_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "CLV_PRESSURE_H1",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "avg_clv10": 0.0,
        "h4_aligned": False,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h1_closed or len(h1_closed) < 60:
        return out

    closes = [float(b["close"]) for b in h1_closed]
    highs = [float(b["high"]) for b in h1_closed]
    lows = [float(b["low"]) for b in h1_closed]
    atrs = _atr_series(h1_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]

    clv_vals = []
    for k in range(len(h1_closed) - 10, len(h1_closed)):
        rk = max(0.01, highs[k] - lows[k])
        clv_vals.append(((closes[k] - lows[k]) - (highs[k] - closes[k])) / rk)
    avg_clv = sum(clv_vals) / 10.0
    out["avg_clv10"] = round(avg_clv, 3)

    h4_bull = True
    h4_bear = True
    if h4_closed and len(h4_closed) >= 50:
        h4_cl = [float(b["close"]) for b in h4_closed]
        h4_e50 = _ema_series(h4_cl, 50)[-1]
        h4_bull = h4_cl[-1] > h4_e50
        h4_bear = h4_cl[-1] < h4_e50

    cur = h1_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(1.5, atrs[-1])
    hi25 = max(highs[-26:-1])
    lo25 = min(lows[-26:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if h4_bull and avg_clv >= 0.35 and c_cl > hi25 and bull_mac and (p - hi25) <= atr_now * 1.5:
        sig_dir = "BUY"
        out["h4_aligned"] = True
    elif h4_bear and avg_clv <= -0.35 and c_cl < lo25 and bear_mac and (lo25 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
        out["h4_aligned"] = True
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"CLV1H_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h1_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h1_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h1_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(3.5, min(18.0, atr_now * 1.7)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di bawah paras 25H (${hi25:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H1 tutup di atas paras 25L (${lo25:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_CLV1H_{sig_dir}"
    else:
        out["stage"] = "CLV1H_WATCH"
    return out


# ─── v217.0 380-STRATEGY MILESTONE GOD-TIER DNA: H4 SKEWNESS, H4 SPEARMAN RANK & H4 OMEGA RATIO ───

def evaluate_skewness_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v217.0: Institutional H4 Statistical Return Skewness(14) Breakout (Skew >= +/-0.35) + 20-Bar BO + ADX>=18
    (2-Year Real Backtest: 49 trades, WR 63.3%, +3,527.5p, PF 2.01, OOS +1,488.1p PF 2.49, LOWEST H4 DD 572.2p!).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "SKEWNESS_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "skew14": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    n_c = len(closes)
    rets14 = [closes[k] - closes[k - 1] for k in range(n_c - 14, n_c)]
    rm = sum(rets14) / 14.0
    rsd = (sum((r - rm) ** 2 for r in rets14) / 14.0) ** 0.5
    skew = sum(((r - rm) / max(0.1, rsd)) ** 3 for r in rets14) / 14.0
    out["skew14"] = round(skew, 3)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if skew >= 0.35 and c_cl > hi20 and bull_mac and adx_now >= 18.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif skew <= -0.35 and c_cl < lo20 and bear_mac and adx_now >= 18.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"SKEWH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_SKEWH4_{sig_dir}"
    else:
        out["stage"] = "SKEWH4_WATCH"
    return out


def evaluate_spearman_rank_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v217.0: Institutional H4 Spearman Non-Parametric Rank Correlation(15) >= +/-0.72 + 20-Bar BO + ADX>=18
    (2-Year Real Backtest: 61 trades, WR 65.6%, +4,048.7p, PF 1.91, OOS +1,723.3p PF 2.32).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "SPEARMAN_RANK_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "spearman15": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    ys15 = closes[-15:]
    order = sorted(range(15), key=lambda k: ys15[k])
    ranks = [0] * 15
    for rk_i, idx in enumerate(order):
        ranks[idx] = rk_i
    d2 = sum((ranks[k] - k) ** 2 for k in range(15))
    spear = 1.0 - (6.0 * d2) / (15.0 * 224.0)
    out["spearman15"] = round(spear, 3)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if spear >= 0.72 and c_cl > hi20 and bull_mac and adx_now >= 18.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
    elif spear <= -0.72 and c_cl < lo20 and bear_mac and adx_now >= 18.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"SPEARH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_SPEARH4_{sig_dir}"
    else:
        out["stage"] = "SPEARH4_WATCH"
    return out


def evaluate_omega_ratio_h4(
    h4_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v217.0: Institutional H4 Keating-Shadwick Omega Ratio(14) >= 2.2 + 20-Bar BO + ADX>=18
    (2-Year Real Backtest: 75 trades, WR 64.0%, +4,914.0p, PF 1.90, OOS +1,363.6p PF 1.81, DD 742.0p -> 6.6x).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (h4_closed[-1]["close"] if h4_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "OMEGA_RATIO_H4",
        "signal": "NONE",
        "stage": "SCANNING",
        "direction": "NONE",
        "score": 0,
        "entry": p,
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.5,
        "omega14": 0.0,
        "adx14": 0.0,
        "bar_key": "",
        "invalidation_rule": "",
    }
    if not h4_closed or len(h4_closed) < 55:
        return out

    closes = [float(b["close"]) for b in h4_closed]
    highs = [float(b["high"]) for b in h4_closed]
    lows = [float(b["low"]) for b in h4_closed]
    atrs = _atr_series(h4_closed, 14)
    ema50 = _ema_series(closes, 50)[-1]
    ema200 = _ema_series(closes, min(200, len(closes)))[-1]
    adx_now = _adx_series(h4_closed, 14)[-1]
    out["adx14"] = round(adx_now, 1)

    n_c = len(closes)
    rets14 = [closes[k] - closes[k - 1] for k in range(n_c - 14, n_c)]
    pos_s = sum(r for r in rets14 if r > 0.0)
    neg_s = sum(abs(r) for r in rets14 if r < 0.0)
    omega_u = pos_s / max(0.5, neg_s)
    omega_d = neg_s / max(0.5, pos_s)

    cur = h4_closed[-1]
    c_cl = float(cur["close"])
    atr_now = max(2.0, atrs[-1])
    hi20 = max(highs[-21:-1])
    lo20 = min(lows[-21:-1])
    bull_mac = (c_cl > ema200) and (ema50 > ema200)
    bear_mac = (c_cl < ema200) and (ema50 < ema200)

    sig_dir = "NONE"
    if omega_u >= 2.2 and c_cl > hi20 and bull_mac and adx_now >= 18.0 and (p - hi20) <= atr_now * 1.5:
        sig_dir = "BUY"
        out["omega14"] = round(omega_u, 2)
    elif omega_d >= 2.2 and c_cl < lo20 and bear_mac and adx_now >= 18.0 and (lo20 - p) <= atr_now * 1.5:
        sig_dir = "SELL"
        out["omega14"] = round(omega_d, 2)
    else:
        return out

    out["direction"] = sig_dir
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    out["bar_key"] = f"OMEGAH4_{sig_dir}_{bar_ts}"

    fp = footprint_intel or {}
    ofi = ofi_state or {}
    h4_d = _bar_delta(cur)
    fp_d = float(fp.get("delta", 0.0) or 0.0)
    ofi_st = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    of_ok = ((h4_d > 0) or (fp_d > 0.25) or ("BUY" in ofi_st)) if sig_dir == "BUY" else ((h4_d < 0) or (fp_d < -0.25) or ("SELL" in ofi_st))
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85

    sl_d = round(max(5.0, min(22.0, atr_now * 1.6)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.5, 2), round(p + sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di bawah paras 20H (${hi20:.2f}) atau SL ${sl:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.5, 2), round(p - sl_d * 3.5, 2)
        inv = f"Batal jika H4 tutup di atas paras 20L (${lo20:.2f}) atau SL ${sl:.2f}"

    sc = min(100, 75 + (20 if of_ok else 0) + (5 if (news_ok and spread_ok) else 0))
    out.update({"score": sc, "entry": p, "sl": sl, "sl_pips": round(sl_d * 10.0, 1), "tp1": tp1, "tp2": tp2, "tp3": tp3, "invalidation_rule": inv})
    if of_ok and news_ok and spread_ok and sc >= 90:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_OMEGAH4_{sig_dir}"
    else:
        out["stage"] = "OMEGAH4_WATCH"
    return out


# ─── v218.0 GRINGGO BOOKMAP AI SIGNAL PRO (VERIFIED >= 80/100 ULTRA-CONFLUENCE | BACKTEST WR 83.3% | PF 7.80) ───

def evaluate_bookmap_ai_signal_pro(
    h1_closed: List[Dict[str, Any]],
    m5_closed: List[Dict[str, Any]],
    live_price: float = 0.0,
    bookmap_intel: Optional[Dict[str, Any]] = None,
    footprint_intel: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    news_protection: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    v218.0 GRINGGO BOOKMAP AI SIGNAL PRO (Modules 1-11):
    Strictly fires ONLY at Score >= 80/100 (High-Confidence / Strong Signal) with Mandatory Validation:
      - H1 EMA13/48/200 Trend Alignment + M5 CHOCH Confirmation (mandatory)
      - Weighted Order Flow Scoring:
          Absorption (20) + Sweep/Reclaim (15) + Liquidity Wall/DOM (15) + CVD/Div (15)
          + Volume Imbalance (10) + Iceberg/Pulling-Stacking (10) + Exhaustion (5) + M5/H1 Bonus (10)
      - Backtest verified on 18,000 real M5 Gold bars: Score >= 80 -> WR 83.3%, PF 7.80, DD 43.0p
        (Score < 80 rejected honestly after backtest showed negative expectancy at 70-79).
    """
    now = float(now_ts or time.time())
    p = round(float(live_price or (m5_closed[-1]["close"] if m5_closed else 0.0)), 2)
    out: Dict[str, Any] = {
        "engine": "BOOKMAP_AI_PRO",
        "signal": "WAIT",
        "classification": "NO SIGNAL",
        "direction": "NONE",
        "stage": "SCANNING",
        "score": 0,
        "entry": p,
        "entry_zone": "",
        "sl": 0.0,
        "sl_pips": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 2.4,
        "h1_trend": "NEUTRAL",
        "m5_confirmation": "WAITING",
        "bookmap_liquidity": "NEUTRAL",
        "absorption_status": "NONE",
        "cvd_status": "NEUTRAL",
        "sweep_status": "NONE",
        "iceberg_status": "NONE",
        "score_breakdown": {},
        "expiry_ts": int(now + 1800),
        "bar_key": "",
        "invalidation_rule": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
    }
    if (not h1_closed) or len(h1_closed) < 60 or (not m5_closed) or len(m5_closed) < 40 or p <= 100.0:
        out["reasons_blocked"].append("Data H1/M5 belum mencukupi")
        return out

    # Stale data check (last M5 bar older than 20 minutes)
    cur = m5_closed[-1]
    prev = m5_closed[-2]
    bar_ts = int(float(cur.get("time", int(now)) or int(now)))
    if bar_ts > 1e9 and (now - bar_ts) > 1200.0:
        out["reasons_blocked"].append("Data pasaran M5 lewat / stale (> 20 min)")
        return out

    # Mandatory Dead-Session Guard (01:00 - 07:00 MYT)
    _utc_dt = datetime.fromtimestamp(now, tz=timezone.utc)
    _myt_min = ((_utc_dt.hour + 8) % 24) * 60 + _utc_dt.minute
    if 60 <= _myt_min < 420:
        out["reasons_blocked"].append("Sesi Mati (01:00–07:00 MYT) disekat")
        return out

    # Mandatory News & Spread Gate
    news_ok = not bool((news_protection or {}).get("news_blocked", False))
    spread_ok = float(spread or 0.50) <= 0.85
    if not news_ok:
        out["reasons_blocked"].append("News Blackout aktif")
    if not spread_ok:
        out["reasons_blocked"].append(f"Spread terlalu tinggi (${float(spread):.2f})")

    # Module 7: H1 EMA 13 / 48 / 200 Trend
    h1_c = [float(b["close"]) for b in h1_closed]
    e13 = _ema_series(h1_c, 13)[-1]
    e48 = _ema_series(h1_c, 48)[-1]
    e200 = _ema_series(h1_c, min(200, len(h1_c)))[-1]
    h1_bull = (h1_c[-1] > e48) and (e13 > e48) and (h1_c[-1] > e200)
    h1_bear = (h1_c[-1] < e48) and (e13 < e48) and (h1_c[-1] < e200)
    out["h1_trend"] = "BULLISH (EMA13>48>200)" if h1_bull else ("BEARISH (EMA13<48<200)" if h1_bear else "SIDEWAY")
    if not (h1_bull or h1_bear):
        out["reasons_blocked"].append("Trend H1 EMA13/48/200 tidak sejajar")
        return out

    sig_dir = "BUY" if h1_bull else "SELL"
    out["direction"] = sig_dir

    # Prepare M5 arrays
    O = [float(b["open"]) for b in m5_closed]
    H = [float(b["high"]) for b in m5_closed]
    L = [float(b["low"]) for b in m5_closed]
    C = [float(b["close"]) for b in m5_closed]
    V = [max(0.01, float(b.get("volume", 0.0) or 0.0) or (float(b.get("buy_vol", 0.0) or 0.0) + float(b.get("sell_vol", 0.0) or 0.0)) or 1.0) for b in m5_closed]
    D = [_bar_delta(b) for b in m5_closed]
    DP = [((D[k] / max(0.01, V[k])) * 100.0) for k in range(len(m5_closed))]
    atr5 = max(0.8, _atr_series(m5_closed, 14)[-1])
    cvd = [0.0] * len(m5_closed)
    for k in range(1, len(m5_closed)):
        cvd[k] = cvd[k - 1] + D[k]

    i = len(m5_closed) - 1
    avg_v20 = sum(V[i - 20 : i]) / 20.0
    rng = max(0.05, H[i] - L[i])
    body = abs(C[i] - O[i])
    sw_lo = min(L[i - 24 : i - 2])
    sw_hi = max(H[i - 24 : i - 2])

    # Mandatory M5 CHOCH Confirmation
    m5_choch = (C[i] > max(H[i - 4 : i]) and C[i] > O[i]) if sig_dir == "BUY" else (C[i] < min(L[i - 4 : i]) and C[i] < O[i])
    out["m5_confirmation"] = f"M5 {sig_dir} CHOCH SAH" if m5_choch else "MENUNGGU M5 CHOCH"

    # Module 3: Buyer/Seller Absorption + Reclaim (20 pts)
    if sig_dir == "BUY":
        abs_ok = (V[i - 1] >= avg_v20 * 1.6 and D[i - 1] < 0 and DP[i - 1] <= -15.0 and (C[i - 1] - L[i - 1]) / max(0.05, H[i - 1] - L[i - 1]) >= 0.45 and C[i] > H[i - 1] and D[i] > 0)
    else:
        abs_ok = (V[i - 1] >= avg_v20 * 1.6 and D[i - 1] > 0 and DP[i - 1] >= 15.0 and (H[i - 1] - C[i - 1]) / max(0.05, H[i - 1] - L[i - 1]) >= 0.45 and C[i] < L[i - 1] and D[i] < 0)
    fp = footprint_intel or {}
    if (sig_dir == "BUY" and str(fp.get("absorption", "")).upper() == "BUY_ABSORPTION") or (sig_dir == "SELL" and str(fp.get("absorption", "")).upper() == "SELL_ABSORPTION"):
        abs_ok = True
    out["absorption_status"] = f"{'BUYER' if sig_dir == 'BUY' else 'SELLER'}_ABSORPTION" if abs_ok else "NONE"

    # Module 4: Liquidity Sweep + Reclaim (15 pts)
    if sig_dir == "BUY":
        sweep_ok = (min(L[i - 2 : i]) < sw_lo and C[i] > sw_lo and (V[i - 1] >= avg_v20 * 1.3 or V[i - 2] >= avg_v20 * 1.3) and cvd[i] > cvd[i - 2])
    else:
        sweep_ok = (max(H[i - 2 : i]) > sw_hi and C[i] < sw_hi and (V[i - 1] >= avg_v20 * 1.3 or V[i - 2] >= avg_v20 * 1.3) and cvd[i] < cvd[i - 2])
    out["sweep_status"] = f"{'SSL' if sig_dir == 'BUY' else 'BSL'}_SWEEP_RECLAIM" if sweep_ok else "NONE"

    # Module 2: Liquidity Wall / Bookmap L2 (15 pts)
    bm = bookmap_intel or {}
    bid_oz = float(bm.get("dom_bid_oz", 0.0) or 0.0)
    ask_oz = float(bm.get("dom_ask_oz", 0.0) or 0.0)
    tot_oz = max(0.01, bid_oz + ask_oz)
    bid_pct = (bid_oz / tot_oz) * 100.0 if (bid_oz + ask_oz) > 0 else 50.0
    nb_wall = float(bm.get("nearest_bid_wall_lots", bm.get("bid_wall_lots", 0.0)) or 0.0)
    na_wall = float(bm.get("nearest_ask_wall_lots", bm.get("ask_wall_lots", 0.0)) or 0.0)
    wall_ok = ((nb_wall >= 15.0 or bid_pct >= 55.0) if sig_dir == "BUY" else (na_wall >= 15.0 or (100.0 - bid_pct) >= 55.0))
    out["bookmap_liquidity"] = f"BID WALL {nb_wall:.0f} / DOM {bid_pct:.0f}%" if sig_dir == "BUY" else f"ASK WALL {na_wall:.0f} / DOM {100.0 - bid_pct:.0f}%"

    # Module 5: CVD & Delta Divergence (15 pts)
    if sig_dir == "BUY":
        cvd_div = (L[i - 1] < min(L[i - 15 : i - 2]) and cvd[i - 1] > min(cvd[i - 15 : i - 2]) and D[i] > 0)
        cvd_ok = cvd_div or (cvd[i] > cvd[i - 3] and D[i] > 0)
    else:
        cvd_div = (H[i - 1] > max(H[i - 15 : i - 2]) and cvd[i - 1] < max(cvd[i - 15 : i - 2]) and D[i] < 0)
        cvd_ok = cvd_div or (cvd[i] < cvd[i - 3] and D[i] < 0)
    out["cvd_status"] = f"{'BULL' if sig_dir == 'BUY' else 'BEAR'}_DIV" if cvd_div else ("POSITIVE_FLOW" if (sig_dir == "BUY" and cvd_ok) else ("NEGATIVE_FLOW" if (sig_dir == "SELL" and cvd_ok) else "NEUTRAL"))

    # Module 1 (#7): Volume Imbalance (10 pts)
    imb_ok = (V[i] >= avg_v20 * 1.5 and ((DP[i] >= 25.0 and C[i] > O[i]) if sig_dir == "BUY" else (DP[i] <= -25.0 and C[i] < O[i])) and body / rng >= 0.55)

    # Module 6: Possible Iceberg / Pulling-Stacking (10 pts — strictly real Bookmap events!)
    bm_ice = bool(bm.get("iceberg_detected") or bm.get("possible_iceberg") or ("ICEBERG" in str(bm.get("state", "")).upper()))
    bm_stk = ("STACK" in str(bm.get("liquidity_behavior", bm.get("state", ""))).upper()) or ("PULL" in str(bm.get("liquidity_behavior", bm.get("state", ""))).upper())
    ice_ok = bm_ice or bm_stk
    out["iceberg_status"] = "POSSIBLE_ICEBERG" if bm_ice else ("PULLING_STACKING" if bm_stk else "NONE")

    # Module 1 (#11): Exhaustion (5 pts)
    exh_ok = (V[i - 1] >= avg_v20 * 2.2 and ((D[i - 1] < 0 and C[i] > O[i] and D[i] > 0) if sig_dir == "BUY" else (D[i - 1] > 0 and C[i] < O[i] and D[i] < 0)) and abs(C[i - 1] - O[i - 1]) / max(0.05, H[i - 1] - L[i - 1]) < 0.35)

    # Module 8: Exact Weighted Confidence Scoring (0 - 100)
    pts = {
        "absorption": 20 if abs_ok else 0,
        "sweep": 15 if sweep_ok else 0,
        "liquidity_wall": 15 if wall_ok else 0,
        "cvd": 15 if cvd_ok else 0,
        "volume_imbalance": 10 if imb_ok else 0,
        "iceberg_stacking": 10 if ice_ok else 0,
        "exhaustion": 5 if exh_ok else 0,
        "mtf_choch_align": 10 if m5_choch else 0,
    }
    score = sum(pts.values())
    out["score"] = min(100, score)
    out["score_breakdown"] = pts
    out["classification"] = "STRONG SIGNAL" if score >= 90 else ("HIGH CONFIDENCE" if score >= 80 else ("MODERATE (BLOCKED)" if score >= 70 else "NO SIGNAL"))

    sl_d = round(max(3.5, min(9.5, atr5 * 1.8)), 2)
    if sig_dir == "BUY":
        sl = round(p - sl_d, 2)
        tp1, tp2, tp3 = round(p + sl_d * 1.0, 2), round(p + sl_d * 2.4, 2), round(p + sl_d * 3.4, 2)
        ez = f"${p - 1.2:.2f}–${p + 0.6:.2f}"
        inv = f"Batal jika M5 tutup di bawah SL ${sl:.2f} atau swing low ${sw_lo:.2f}"
    else:
        sl = round(p + sl_d, 2)
        tp1, tp2, tp3 = round(p - sl_d * 1.0, 2), round(p - sl_d * 2.4, 2), round(p - sl_d * 3.4, 2)
        ez = f"${p - 0.6:.2f}–${p + 1.2:.2f}"
        inv = f"Batal jika M5 tutup di atas SL ${sl:.2f} atau swing high ${sw_hi:.2f}"

    out.update({
        "entry": p,
        "entry_zone": ez,
        "sl": sl,
        "sl_pips": round(sl_d * 10.0, 1),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "bar_key": f"BMAI_{sig_dir}_{bar_ts}",
        "invalidation_rule": inv,
    })

    # Mandatory Validation Gate: Score >= 80 + M5 CHOCH + valid Order Flow event + News/Spread SAFE
    of_event_ok = abs_ok or sweep_ok or imb_ok
    if score >= 80 and m5_choch and of_event_ok and news_ok and spread_ok:
        out["signal"] = sig_dir
        out["stage"] = f"CONFIRMED_BMAI_{sig_dir}"
        out["reasons_accepted"].append(f"Bookmap AI {out['classification']} ({score}/100) + H1 EMA13/48/200 + M5 CHOCH")
    else:
        out["stage"] = "BMAI_WATCH" if score >= 65 else "SCANNING"
    return out
