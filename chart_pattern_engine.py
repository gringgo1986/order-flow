"""
GRINGGO ORDERFLOW — INSTITUTIONAL CHART PATTERN ENGINE (v151.0)
(Double Top 'M' / Double Bottom 'W' / Quasimodo 'QM' / Head & Shoulders 'H&S & IH&S')

Strictly built on CLOSED candles & CONFIRMED non-repainting fractal swings (left=2, right=2)
on higher timeframes (H1, H4, D1) — ZERO repainting, ZERO look-ahead bias, ZERO synthetic data:

  1. QUASIMODO (QM_BUY / QM_SELL):
       - Sweep of prior swing (Head) + confirmed closed-bar CHOCH break of opposite swing
       - Retest entry zone anchored at Left Shoulder (QM Level)
  2. INSTITUTIONAL DOUBLE TOP (DOUBLE_TOP_M) & DOUBLE BOTTOM (DOUBLE_BOTTOM_W):
       - Two confirmed peaks/troughs within tolerance (allows mild liquidity sweep on Peak 2)
       - Minimum neckline depth >= 1.5x ATR + Order Flow Delta Divergence check
       - Confirmed closed-bar Neckline Break -> Retest Entry Zone
  3. HEAD & SHOULDERS (HEAD_SHOULDERS) & INVERSE H&S (INV_HEAD_SHOULDERS):
       - Confirmed 3-peak/3-trough symmetry (Head clearly beyond Left & Right Shoulders)
       - Confirmed closed-bar Neckline Break -> Retest Entry Zone
"""
import time
from typing import Dict, Any, List, Optional, Tuple


def _bar_ts(bar: Dict[str, Any]) -> int:
    t = int(bar.get("time", 0) or 0)
    if t > 10_000_000_000:
        t //= 1000
    return t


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


def _find_confirmed_fractals(bars: List[Dict[str, Any]], left: int = 2, right: int = 2) -> List[Dict[str, Any]]:
    """
    Returns chronological list of confirmed alternating swing pivots (HIGH / LOW).
    Strictly non-repainting: pivot at `i` is ONLY included when `i <= len(bars) - 1 - right`.
    """
    raw: List[Dict[str, Any]] = []
    n = len(bars)
    if n < left + right + 1:
        return raw
    for i in range(left, n - right):
        hi = float(bars[i]["high"])
        lo = float(bars[i]["low"])
        is_hi = all(hi > float(bars[j]["high"]) for j in range(i - left, i)) and all(
            hi >= float(bars[j]["high"]) for j in range(i + 1, i + right + 1)
        )
        is_lo = all(lo < float(bars[j]["low"]) for j in range(i - left, i)) and all(
            lo <= float(bars[j]["low"]) for j in range(i + 1, i + right + 1)
        )
        # Sum real delta around pivot (±1 bar) for Order Flow divergence check
        d_win = sum(float(bars[k].get("delta", 0.0) or 0.0) for k in range(max(0, i - 1), min(n, i + 2)))
        if is_hi:
            raw.append({"idx": i, "time": _bar_ts(bars[i]), "type": "H", "price": round(hi, 2), "delta": round(d_win, 2)})
        if is_lo:
            raw.append({"idx": i, "time": _bar_ts(bars[i]), "type": "L", "price": round(lo, 2), "delta": round(d_win, 2)})

    # Enforce clean alternation (keep the more extreme pivot when two same-type pivots occur consecutively)
    alt: List[Dict[str, Any]] = []
    for pv in raw:
        if not alt:
            alt.append(pv)
            continue
        last = alt[-1]
        if last["type"] == pv["type"]:
            if (pv["type"] == "H" and pv["price"] >= last["price"]) or (pv["type"] == "L" and pv["price"] <= last["price"]):
                alt[-1] = pv
        else:
            alt.append(pv)
    return alt


def detect_chart_patterns(
    bars_closed: List[Dict[str, Any]],
    timeframe: str = "H1",
    live_price: float = 0.0,
    max_patterns: int = 3,
) -> Dict[str, Any]:
    """
    Detects active non-repainting Institutional Double Top (M), Double Bottom (W),
    Quasimodo (QM), and Head & Shoulders / Inverse H&S strictly on CLOSED candles.
    """
    tf = str(timeframe or "H1").upper()
    out: Dict[str, Any] = {
        "timeframe": tf,
        "patterns": [],
        "active_signal": None,
        "updated_utc_ms": int(time.time() * 1000),
    }
    if len(bars_closed) < 35:
        return out

    # Inspect recent 140 closed bars for crisp structural relevance
    src = bars_closed[-140:]
    n = len(src)
    atr = max(1.2, _calc_atr(src, 14))
    pivots = _find_confirmed_fractals(src, left=2, right=2)
    if len(pivots) < 4:
        return out

    cur_bar = src[-1]
    p_now = round(float(live_price or cur_bar["close"]), 2)
    cur_c = float(cur_bar["close"])
    cur_h = float(cur_bar["high"])
    cur_l = float(cur_bar["low"])
    cur_o = float(cur_bar["open"])
    cur_delta = float(cur_bar.get("delta", 0.0) or 0.0)

    found: List[Dict[str, Any]] = []

    def _build_and_validate(
        pat_code: str,
        label: str,
        direction: str,
        points: List[Dict[str, Any]],
        neckline: float,
        zone_low: float,
        zone_high: float,
        invalidation_px: float,
        break_search_start: int,
        of_div: bool,
    ):
        # 1. Require CONFIRMED CLOSED-BAR break beyond neckline/CHOCH after pattern formed
        break_idx = -1
        for k in range(max(1, break_search_start), n):
            kc = float(src[k]["close"])
            if direction == "SELL" and kc < neckline - atr * 0.12:
                break_idx = k
                break
            if direction == "BUY" and kc > neckline + atr * 0.12:
                break_idx = k
                break
        if break_idx < 0:
            return
        # Pattern must be recent (broken within last 24 closed bars so stale ancient structures don't clutter chart)
        if (n - 1 - break_idx) > 24:
            return

        # 2. Check if invalidated since break (closed beyond head/peak SL invalidation)
        retest_touched = False
        for k in range(break_idx + 1, n):
            kc = float(src[k]["close"])
            kh = float(src[k]["high"])
            kl = float(src[k]["low"])
            if direction == "SELL":
                if kc > invalidation_px + atr * 0.15:
                    return  # Pattern invalidated!
                if kh >= zone_low - atr * 0.15:
                    retest_touched = True
            else:
                if kc < invalidation_px - atr * 0.15:
                    return  # Pattern invalidated!
                if kl <= zone_high + atr * 0.15:
                    retest_touched = True

        # 3. Compute Entry, Structural SL, TP1/TP2/TP3 (min 1:2.0 R:R)
        z_lo = round(min(zone_low, zone_high), 2)
        z_hi = round(max(zone_low, zone_high), 2)
        entry = round(cur_c, 2)
        min_sl = max(4.5 if tf == "H1" else 9.0, round(atr * 1.15, 2))
        max_sl = max(18.0 if tf == "H1" else 32.0, round(atr * 3.0, 2))

        if direction == "SELL":
            raw_risk = (invalidation_px + atr * 0.30) - entry
            if raw_risk <= 0:
                return
            risk = max(min_sl, min(max_sl, raw_risk))
            sl = round(entry + risk, 2)
            tp1 = round(entry - risk * 1.5, 2)
            tp2 = round(entry - risk * 2.5, 2)
            tp3 = round(entry - risk * 4.0, 2)
            in_zone_now = (z_lo - atr * 0.15) <= p_now <= (z_hi + atr * 0.25)
            # Trigger confirmed retest rejection close on latest closed bar
            retest_conf_now = (
                (break_idx < n - 1)
                and (cur_h >= z_lo - atr * 0.15 or (n >= 2 and float(src[-2]["high"]) >= z_lo - atr * 0.15))
                and cur_c < cur_o
                and cur_c < z_hi
                and cur_delta <= 0
            )
        else:
            raw_risk = entry - (invalidation_px - atr * 0.30)
            if raw_risk <= 0:
                return
            risk = max(min_sl, min(max_sl, raw_risk))
            sl = round(entry - risk, 2)
            tp1 = round(entry + risk * 1.5, 2)
            tp2 = round(entry + risk * 2.5, 2)
            tp3 = round(entry + risk * 4.0, 2)
            in_zone_now = (z_lo - atr * 0.25) <= p_now <= (z_hi + atr * 0.15)
            retest_conf_now = (
                (break_idx < n - 1)
                and (cur_l <= z_hi + atr * 0.15 or (n >= 2 and float(src[-2]["low"]) <= z_hi + atr * 0.15))
                and cur_c > cur_o
                and cur_c > z_lo
                and cur_delta >= 0
            )

        status = "CONFIRMED_RETEST" if retest_conf_now else ("IN_RETEST_ZONE" if in_zone_now else ("RETESTED" if retest_touched else "WAITING_RETEST"))
        rr = round(abs(tp2 - entry) / max(0.5, risk), 2)
        if rr < 2.0:
            return

        found.append({
            "code": pat_code,
            "label": f"{label}{' ★OF✓' if of_div else ''}",
            "direction": direction,
            "timeframe": tf,
            "status": status,
            "of_divergence": of_div,
            "in_zone_now": in_zone_now,
            "break_idx": break_idx,
            "break_time": _bar_ts(src[break_idx]),
            "neckline": round(neckline, 2),
            "zone_low": z_lo,
            "zone_high": z_hi,
            "entry": entry,
            "sl": sl,
            "sl_pips": round(risk * 10.0, 1),
            "tp1": tp1,
            "tp2": tp2,
            "tp3": tp3,
            "rr": rr,
            "points": points,
        })

    m = len(pivots)

    # ── 1. QUASIMODO (QM_SELL: H -> L -> HH -> Break below L; QM_BUY: L -> H -> LL -> Break above H)
    for i in range(max(0, m - 10), m - 2):
        p0, p1, p2 = pivots[i], pivots[i + 1], pivots[i + 2]
        if p0["type"] == "H" and p1["type"] == "L" and p2["type"] == "H":
            # Head (p2) sweeps above Left Shoulder (p0) by >= 0.25*ATR; leg height >= 1.4*ATR
            if p2["price"] >= p0["price"] + atr * 0.25 and (p2["price"] - p1["price"]) >= atr * 1.40:
                of_div = (p2["delta"] < p0["delta"]) or (p2["delta"] < 0)
                _build_and_validate(
                    pat_code="QM_SELL",
                    label="📐 QM SELL",
                    direction="SELL",
                    points=[
                        {"time": p0["time"], "price": p0["price"], "tag": "LS"},
                        {"time": p1["time"], "price": p1["price"], "tag": "CHOCH"},
                        {"time": p2["time"], "price": p2["price"], "tag": "HEAD"},
                    ],
                    neckline=p1["price"],
                    zone_low=p0["price"] - atr * 0.35,
                    zone_high=p0["price"] + atr * 0.25,
                    invalidation_px=p2["price"],
                    break_search_start=p2["idx"] + 1,
                    of_div=of_div,
                )
        elif p0["type"] == "L" and p1["type"] == "H" and p2["type"] == "L":
            if p2["price"] <= p0["price"] - atr * 0.25 and (p1["price"] - p2["price"]) >= atr * 1.40:
                of_div = (p2["delta"] > p0["delta"]) or (p2["delta"] > 0)
                _build_and_validate(
                    pat_code="QM_BUY",
                    label="📐 QM BUY",
                    direction="BUY",
                    points=[
                        {"time": p0["time"], "price": p0["price"], "tag": "LS"},
                        {"time": p1["time"], "price": p1["price"], "tag": "CHOCH"},
                        {"time": p2["time"], "price": p2["price"], "tag": "HEAD"},
                    ],
                    neckline=p1["price"],
                    zone_low=p0["price"] - atr * 0.25,
                    zone_high=p0["price"] + atr * 0.35,
                    invalidation_px=p2["price"],
                    break_search_start=p2["idx"] + 1,
                    of_div=of_div,
                )

    # ── 2. INSTITUTIONAL DOUBLE TOP (M) & DOUBLE BOTTOM (W)
    for i in range(max(0, m - 10), m - 2):
        p0, p1, p2 = pivots[i], pivots[i + 1], pivots[i + 2]
        if p0["type"] == "H" and p1["type"] == "L" and p2["type"] == "H":
            diff = abs(p2["price"] - p0["price"])
            depth = min(p0["price"], p2["price"]) - p1["price"]
            if diff <= atr * 0.55 and depth >= atr * 1.50:
                of_div = (p2["delta"] < p0["delta"]) or (p2["delta"] < 0)
                _build_and_validate(
                    pat_code="DOUBLE_TOP_M",
                    label="📐 DOUBLE TOP (M)",
                    direction="SELL",
                    points=[
                        {"time": p0["time"], "price": p0["price"], "tag": "T1"},
                        {"time": p1["time"], "price": p1["price"], "tag": "NECK"},
                        {"time": p2["time"], "price": p2["price"], "tag": "T2"},
                    ],
                    neckline=p1["price"],
                    zone_low=p1["price"] - atr * 0.20,
                    zone_high=p1["price"] + atr * 0.45,
                    invalidation_px=max(p0["price"], p2["price"]),
                    break_search_start=p2["idx"] + 1,
                    of_div=of_div,
                )
        elif p0["type"] == "L" and p1["type"] == "H" and p2["type"] == "L":
            diff = abs(p2["price"] - p0["price"])
            depth = p1["price"] - max(p0["price"], p2["price"])
            if diff <= atr * 0.55 and depth >= atr * 1.50:
                of_div = (p2["delta"] > p0["delta"]) or (p2["delta"] > 0)
                _build_and_validate(
                    pat_code="DOUBLE_BOTTOM_W",
                    label="📐 DOUBLE BOTTOM (W)",
                    direction="BUY",
                    points=[
                        {"time": p0["time"], "price": p0["price"], "tag": "B1"},
                        {"time": p1["time"], "price": p1["price"], "tag": "NECK"},
                        {"time": p2["time"], "price": p2["price"], "tag": "B2"},
                    ],
                    neckline=p1["price"],
                    zone_low=p1["price"] - atr * 0.45,
                    zone_high=p1["price"] + atr * 0.20,
                    invalidation_px=min(p0["price"], p2["price"]),
                    break_search_start=p2["idx"] + 1,
                    of_div=of_div,
                )

    # ── 3. HEAD & SHOULDERS (H&S) & INVERSE HEAD & SHOULDERS (IH&S)
    for i in range(max(0, m - 10), m - 4):
        p0, p1, p2, p3, p4 = pivots[i], pivots[i + 1], pivots[i + 2], pivots[i + 3], pivots[i + 4]
        if p0["type"] == "H" and p1["type"] == "L" and p2["type"] == "H" and p3["type"] == "L" and p4["type"] == "H":
            if (
                p2["price"] >= max(p0["price"], p4["price"]) + atr * 0.55
                and abs(p0["price"] - p4["price"]) <= atr * 0.95
            ):
                neck = round((p1["price"] + p3["price"]) * 0.5, 2)
                of_div = (p4["delta"] < p2["delta"]) or (p4["delta"] < 0)
                _build_and_validate(
                    pat_code="HEAD_SHOULDERS",
                    label="📐 H&S SELL",
                    direction="SELL",
                    points=[
                        {"time": p0["time"], "price": p0["price"], "tag": "LS"},
                        {"time": p1["time"], "price": p1["price"], "tag": "N1"},
                        {"time": p2["time"], "price": p2["price"], "tag": "HEAD"},
                        {"time": p3["time"], "price": p3["price"], "tag": "N2"},
                        {"time": p4["time"], "price": p4["price"], "tag": "RS"},
                    ],
                    neckline=neck,
                    zone_low=neck - atr * 0.20,
                    zone_high=neck + atr * 0.45,
                    invalidation_px=p4["price"],
                    break_search_start=p4["idx"] + 1,
                    of_div=of_div,
                )
        elif p0["type"] == "L" and p1["type"] == "H" and p2["type"] == "L" and p3["type"] == "H" and p4["type"] == "L":
            if (
                p2["price"] <= min(p0["price"], p4["price"]) - atr * 0.55
                and abs(p0["price"] - p4["price"]) <= atr * 0.95
            ):
                neck = round((p1["price"] + p3["price"]) * 0.5, 2)
                of_div = (p4["delta"] > p2["delta"]) or (p4["delta"] > 0)
                _build_and_validate(
                    pat_code="INV_HEAD_SHOULDERS",
                    label="📐 INV H&S BUY",
                    direction="BUY",
                    points=[
                        {"time": p0["time"], "price": p0["price"], "tag": "LS"},
                        {"time": p1["time"], "price": p1["price"], "tag": "N1"},
                        {"time": p2["time"], "price": p2["price"], "tag": "HEAD"},
                        {"time": p3["time"], "price": p3["price"], "tag": "N2"},
                        {"time": p4["time"], "price": p4["price"], "tag": "RS"},
                    ],
                    neckline=neck,
                    zone_low=neck - atr * 0.45,
                    zone_high=neck + atr * 0.20,
                    invalidation_px=p4["price"],
                    break_search_start=p4["idx"] + 1,
                    of_div=of_div,
                )

    # Deduplicate overlapping same-direction patterns (prefer H&S > QM > Double Top/Bottom, then most recent)
    prio_map = {"HEAD_SHOULDERS": 3, "INV_HEAD_SHOULDERS": 3, "QM_SELL": 2, "QM_BUY": 2, "DOUBLE_TOP_M": 1, "DOUBLE_BOTTOM_W": 1}
    found.sort(key=lambda x: (x["break_idx"], prio_map.get(x["code"], 0)), reverse=True)
    deduped: List[Dict[str, Any]] = []
    for f in found:
        if any(d["direction"] == f["direction"] and abs(d["break_idx"] - f["break_idx"]) <= 4 for d in deduped):
            continue
        deduped.append(f)
        if len(deduped) >= max_patterns:
            break

    active_sig = next((p for p in deduped if p["status"] == "CONFIRMED_RETEST"), None)
    out["patterns"] = deduped
    out["active_signal"] = active_sig
    return out
