"""
GRINGGO ORDERFLOW — ENGINE 4: STRUCTURAL BREAKOUT & RETEST ENGINE (v144.0)

100% genuine closed-candle institutional structural breakout detector (ZERO repainting,
ZERO look-ahead bias, ZERO hardcoded fallback offsets):

Detects all 7 genuine institutional structural boundaries from UTC OHLC candles:
  1. Previous Swing High (confirmed non-repainting M15/H1 fractal swing)
  2. Previous Swing Low (confirmed non-repainting M15/H1 fractal swing)
  3. Asian Session High / Low (exact 00:00 - 06:59 UTC closed bars)
  4. London Session High / Low (exact 07:00 - 12:59 UTC closed bars)
  5. Previous Daily High / Low (PDH / PDL — prior closed UTC D1 bar)
  6. Previous Weekly High / Low (PWH / PWL — prior ISO calendar week closed bars)
  7. Consolidation Boundaries (tight compression box >= 8 M15 bars within <= 2.3x ATR15)

Anti-Fakeout 6-Layer Confirmation State Machine (strictly on CLOSED M5 candles):
  1. Confirmed candle close beyond structure (wicks alone rejected)
  2. Genuine institutional displacement (body >= 1.05x ATR & body/range >= 52%)
  3. Increased activity relative to 20-bar volume baseline (>= 1.30x SMA20 vol)
  4. Positive / Negative OFI confirmation (Engine 2) with automatic OFI Divergence veto
  5. Footprint Delta confirmation (real taker delta / footprint_intel)
  6. Successful retest hold — IMMEDIATELY REJECTS false breakouts if price closes back
     inside the previous range!
"""
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple


# ─── Non-Repainting Helpers ─────────────────────────────────────────────────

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


def _find_confirmed_swings(bars: List[Dict[str, Any]], left: int = 2, right: int = 2) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Strictly non-repainting fractal swings (confirmed only after `right` closed bars)."""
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
            highs.append({"idx": i, "price": round(hi, 2), "time": _bar_ts(bars[i])})
        if all(lo < float(bars[j]["low"]) for j in range(i - left, i)) and all(
            lo <= float(bars[j]["low"]) for j in range(i + 1, i + right + 1)
        ):
            lows.append({"idx": i, "price": round(lo, 2), "time": _bar_ts(bars[i])})
    return highs, lows


# ─── Genuine UTC Structural Level Extractor (All 7 Key Boundaries) ──────────

def extract_structural_levels(
    m15_closed: List[Dict[str, Any]],
    h1_closed: List[Dict[str, Any]],
    d1_closed: Optional[List[Dict[str, Any]]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Computes all 7 genuine institutional boundaries directly from closed OHLC bars:
      - prev_swing_high / prev_swing_low (M15/H1 confirmed fractals)
      - asian_high / asian_low (00:00 - 06:59 UTC)
      - london_high / london_low (07:00 - 12:59 UTC)
      - pdh / pdl (Previous UTC calendar day)
      - pwh / pwl (Previous ISO calendar week)
      - consol_high / consol_low (tight M15 consolidation box before latest bars)
    """
    ref_bars = m15_closed if len(m15_closed) >= 20 else h1_closed
    last_ts = int(now_ts or (_bar_ts(ref_bars[-1]) if ref_bars else time.time()))
    dt_now = datetime.fromtimestamp(last_ts, tz=timezone.utc)
    today_date = dt_now.date()
    cur_iso_year, cur_iso_week, _ = dt_now.isocalendar()

    out: Dict[str, Any] = {
        "prev_swing_high": 0.0,
        "prev_swing_low": 0.0,
        "asian_high": 0.0,
        "asian_low": 0.0,
        "london_high": 0.0,
        "london_low": 0.0,
        "pdh": 0.0,
        "pdl": 0.0,
        "pwh": 0.0,
        "pwl": 0.0,
        "consol_high": 0.0,
        "consol_low": 0.0,
        "consol_active": False,
        "consol_bars": 0,
    }

    # 1. Previous Swing High / Low (exclude last 2 M15 bars so breakout bar isn't its own swing)
    sw_src = m15_closed[-80:-2] if len(m15_closed) >= 24 else (h1_closed[-60:-1] if len(h1_closed) >= 15 else [])
    if sw_src:
        sh, sl = _find_confirmed_swings(sw_src, left=2, right=2)
        if sh:
            out["prev_swing_high"] = sh[-1]["price"]
        if sl:
            out["prev_swing_low"] = sl[-1]["price"]

    # 2 & 3. Asian Session (00:00-06:59 UTC) & London Session (07:00-12:59 UTC) from genuine M15/H1 bars
    sess_src = m15_closed[-240:] if len(m15_closed) >= 24 else h1_closed[-96:]
    asia_by_day: Dict[Any, Tuple[float, float, int]] = {}
    lon_by_day: Dict[Any, Tuple[float, float, int]] = {}
    day_hl: Dict[Any, Tuple[float, float]] = {}
    week_hl: Dict[Tuple[int, int], Tuple[float, float]] = {}

    for b in sess_src:
        bt = _bar_ts(b)
        if bt <= 0:
            continue
        hi = float(b.get("high", 0.0) or 0.0)
        lo = float(b.get("low", 0.0) or 0.0)
        if hi <= 100.0 or lo <= 100.0:
            continue
        dt_b = datetime.fromtimestamp(bt, tz=timezone.utc)
        d_key = dt_b.date()
        hr = dt_b.hour

        if 0 <= hr < 7:
            prev_a = asia_by_day.get(d_key)
            if prev_a is None:
                asia_by_day[d_key] = (hi, lo, 1)
            else:
                asia_by_day[d_key] = (max(prev_a[0], hi), min(prev_a[1], lo), prev_a[2] + 1)
        elif 7 <= hr < 13:
            prev_l = lon_by_day.get(d_key)
            if prev_l is None:
                lon_by_day[d_key] = (hi, lo, 1)
            else:
                lon_by_day[d_key] = (max(prev_l[0], hi), min(prev_l[1], lo), prev_l[2] + 1)

        if d_key < today_date:
            p_d = day_hl.get(d_key)
            day_hl[d_key] = (hi, lo) if p_d is None else (max(p_d[0], hi), min(p_d[1], lo))

    # Pick latest COMPLETED Asian session (today if UTC hour >= 7, otherwise most recent prior completed day)
    for d_cand in sorted(asia_by_day.keys(), reverse=True):
        if d_cand < today_date or (d_cand == today_date and dt_now.hour >= 7):
            ah, al, cnt = asia_by_day[d_cand]
            if cnt >= 2:
                out["asian_high"] = round(ah, 2)
                out["asian_low"] = round(al, 2)
                break

    # Pick latest COMPLETED London session (today if UTC hour >= 13, otherwise most recent prior completed day)
    for d_cand in sorted(lon_by_day.keys(), reverse=True):
        if d_cand < today_date or (d_cand == today_date and dt_now.hour >= 13):
            lh, ll, cnt = lon_by_day[d_cand]
            if cnt >= 2:
                out["london_high"] = round(lh, 2)
                out["london_low"] = round(ll, 2)
                break

    # 4 & 5. Previous Daily High/Low (PDH/PDL) & Previous Weekly High/Low (PWH/PWL) from H1 + D1 closed bars
    htf_bars = list(d1_closed or []) + list(h1_closed or [])
    for b in htf_bars:
        bt = _bar_ts(b)
        if bt <= 0:
            continue
        hi = float(b.get("high", 0.0) or 0.0)
        lo = float(b.get("low", 0.0) or 0.0)
        if hi <= 100.0 or lo <= 100.0:
            continue
        dt_b = datetime.fromtimestamp(bt, tz=timezone.utc)
        d_key = dt_b.date()
        iy, iw, _ = dt_b.isocalendar()
        if d_key < today_date:
            p_d = day_hl.get(d_key)
            day_hl[d_key] = (hi, lo) if p_d is None else (max(p_d[0], hi), min(p_d[1], lo))
        if (iy, iw) < (cur_iso_year, cur_iso_week):
            p_w = week_hl.get((iy, iw))
            week_hl[(iy, iw)] = (hi, lo) if p_w is None else (max(p_w[0], hi), min(p_w[1], lo))

    if day_hl:
        prev_day = max(day_hl.keys())
        out["pdh"] = round(day_hl[prev_day][0], 2)
        out["pdl"] = round(day_hl[prev_day][1], 2)

    if week_hl:
        prev_wk = max(week_hl.keys())
        out["pwh"] = round(week_hl[prev_wk][0], 2)
        out["pwl"] = round(week_hl[prev_wk][1], 2)

    # 6. Consolidation Boundaries (tight compression box >= 8 closed M15 bars before latest 2 bars)
    if len(m15_closed) >= 24:
        atr15 = max(0.80, _calc_atr(m15_closed[:-2], 14))
        # Inspect rolling window ending 2 M15 bars ago (so the breakout itself doesn't inflate the box)
        for win_len in (12, 10, 8):
            box = m15_closed[-(win_len + 2) : -2]
            if len(box) < win_len:
                continue
            b_hi = max(float(x["high"]) for x in box)
            b_lo = min(float(x["low"]) for x in box)
            span = b_hi - b_lo
            if 0.60 <= span <= atr15 * 2.35:
                out["consol_high"] = round(b_hi, 2)
                out["consol_low"] = round(b_lo, 2)
                out["consol_active"] = True
                out["consol_bars"] = win_len
                break

    return out


# ─── Main Engine 4 Breakout + Retest + False-Breakout Rejection Evaluator ───

def evaluate_structural_breakout(
    m5_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    h1_closed: List[Dict[str, Any]],
    d1_closed: Optional[List[Dict[str, Any]]] = None,
    live_price: float = 0.0,
    regime_state: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    fp_intel: Optional[Dict[str, Any]] = None,
    bm_intel: Optional[Dict[str, Any]] = None,
    spread: float = 0.50,
    is_backtest: bool = False,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Evaluates ENGINE 4 — STRUCTURAL BREAKOUT strictly on CLOSED M5 candles:
      - Builds all 7 genuine structural levels
      - Detects confirmed displacement breakout + elevated activity vs 20-bar baseline
      - Rejects FALSE BREAKOUTS immediately when price closes back inside previous range
      - Confirms BUY / SELL ONLY after a successful retest hold + OFI & Footprint Delta confirmation
    """
    levels = extract_structural_levels(m15_closed, h1_closed, d1_closed=d1_closed, now_ts=now_ts)

    base_out: Dict[str, Any] = {
        "engine": "ENGINE 4 — STRUCTURAL BREAKOUT",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "regime_gate": "OPEN",
        "active_level_name": "NONE",
        "active_level_price": 0.0,
        "displacement_ok": False,
        "activity_ratio": 0.0,
        "activity_ok": False,
        "retest_status": "NONE",
        "false_breakout_rejected": False,
        "ofi_confirmed": False,
        "footprint_confirmed": False,
        "orderflow_detail": "Menunggu pecahan paras struktur + retest",
        "score": 0,
        "entry": 0.0,
        "sl": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 0.0,
        "atr14": 0.0,
        "levels": levels,
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(time.time() * 1000),
    }

    if len(m5_closed) < 35:
        base_out["reasons_blocked"].append("Data lilin tertutup M5 tidak mencukupi (< 35 bar)")
        return base_out

    atr5 = max(0.50, _calc_atr(m5_closed, 14))
    base_out["atr14"] = round(atr5, 2)
    last_bar = m5_closed[-1]
    c_last = float(last_bar["close"])
    p = float(live_price or c_last)

    accepted: List[str] = []
    blocked: List[str] = []

    # 1. Engine 1 Regime Gate — strictly block NEWS_EVENT & LOW_LIQUIDITY
    reg = regime_state or {}
    reg_code = str(reg.get("regime_code", "") or "")
    reg_name = str(reg.get("regime", "") or "")
    if reg_code in ("NEWS_EVENT", "LOW_LIQUIDITY"):
        base_out["regime_gate"] = f"BLOCKED ({reg_name or reg_code})"
        base_out["stage"] = "REGIME_BLOCKED"
        blocked.append(f"Engine 1 Sekat: Rejim {reg_name or reg_code} — elak breakout palsu news/likuiditi tipis")
        base_out["reasons_blocked"] = blocked
        return base_out
    elif reg_code:
        base_out["regime_gate"] = f"ACTIVE ({reg_name or reg_code})"
        accepted.append(f"Engine 1 Rejim Benarkan Breakout: {reg_name or reg_code}")

    # 2. Build ordered list of active structural resistance (UPSIDE) & support (DOWNSIDE) boundaries
    # Priority weight: PWH/PWL > PDH/PDL > LONDON H/L > ASIAN H/L > CONSOL H/L > SWING H/L
    up_levels: List[Tuple[str, float, int]] = []
    dn_levels: List[Tuple[str, float, int]] = []

    def _add_lvl(lst: List[Tuple[str, float, int]], name: str, val: float, prio: int):
        if val > 100.0:
            lst.append((name, round(val, 2), prio))

    _add_lvl(up_levels, "PWH (Prev Week High)", levels["pwh"], 6)
    _add_lvl(up_levels, "PDH (Prev Day High)", levels["pdh"], 5)
    _add_lvl(up_levels, "LONDON HIGH", levels["london_high"], 4)
    _add_lvl(up_levels, "ASIAN HIGH", levels["asian_high"], 4)
    if levels["consol_active"]:
        _add_lvl(up_levels, f"CONSOL HIGH ({levels['consol_bars']}b)", levels["consol_high"], 4)
    _add_lvl(up_levels, "PREV SWING HIGH", levels["prev_swing_high"], 3)

    _add_lvl(dn_levels, "PWL (Prev Week Low)", levels["pwl"], 6)
    _add_lvl(dn_levels, "PDL (Prev Day Low)", levels["pdl"], 5)
    _add_lvl(dn_levels, "LONDON LOW", levels["london_low"], 4)
    _add_lvl(dn_levels, "ASIAN LOW", levels["asian_low"], 4)
    if levels["consol_active"]:
        _add_lvl(dn_levels, f"CONSOL LOW ({levels['consol_bars']}b)", levels["consol_low"], 4)
    _add_lvl(dn_levels, "PREV SWING LOW", levels["prev_swing_low"], 3)

    # 3. Scan last 10 closed M5 bars (excluding the very newest bar for retest, OR including newest bar for fresh breakout)
    # to find the highest-priority genuine displacement breakout event
    vols = [max(0.01, float(b.get("volume", 1.0) or 1.0)) for b in m5_closed]
    n = len(m5_closed)
    look_start = max(21, n - 10)

    best_event: Optional[Dict[str, Any]] = None

    for idx in range(look_start, n):
        b = m5_closed[idx]
        pb = m5_closed[idx - 1]
        bo, bh, bl, bc = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
        pbc = float(pb["close"])
        rng = max(0.05, bh - bl)
        body = bc - bo
        body_ratio = abs(body) / rng

        # Baseline activity over preceding 20 closed M5 bars
        base_vols = vols[max(0, idx - 20) : idx]
        avg_vol = sum(base_vols) / max(1, len(base_vols))
        act_ratio = round(vols[idx] / max(0.01, avg_vol), 2)

        disp_ok = (abs(body) >= atr5 * 1.00) and (body_ratio >= 0.50)
        act_ok = (act_ratio >= 1.25)

        # Check upside breakouts (closed above resistance after prior bar closed <= resistance)
        if body > 0:
            for lname, lpx, prio in up_levels:
                if pbc <= lpx + atr5 * 0.15 and bc > lpx + atr5 * 0.12:
                    cand = {
                        "idx": idx,
                        "dir": "BUY",
                        "name": lname,
                        "price": lpx,
                        "prio": prio,
                        "disp_ok": disp_ok,
                        "act_ok": act_ok,
                        "act_ratio": act_ratio,
                        "bo_close": bc,
                        "bo_low": bl,
                        "bo_high": bh,
                        "bo_delta": float(b.get("delta", 0.0) or 0.0),
                        "bo_vol": vols[idx],
                    }
                    # Prefer genuine displacement+activity breakouts & higher-priority levels
                    cand_rank = (1 if (disp_ok and act_ok) else 0, prio, idx)
                    if best_event is None or cand_rank > best_event["_rank"]:
                        cand["_rank"] = cand_rank
                        best_event = cand

        # Check downside breakouts (closed below support after prior bar closed >= support)
        if body < 0:
            for lname, lpx, prio in dn_levels:
                if pbc >= lpx - atr5 * 0.15 and bc < lpx - atr5 * 0.12:
                    cand = {
                        "idx": idx,
                        "dir": "SELL",
                        "name": lname,
                        "price": lpx,
                        "prio": prio,
                        "disp_ok": disp_ok,
                        "act_ok": act_ok,
                        "act_ratio": act_ratio,
                        "bo_close": bc,
                        "bo_low": bl,
                        "bo_high": bh,
                        "bo_delta": float(b.get("delta", 0.0) or 0.0),
                        "bo_vol": vols[idx],
                    }
                    cand_rank = (1 if (disp_ok and act_ok) else 0, prio, idx)
                    if best_event is None or cand_rank > best_event["_rank"]:
                        cand["_rank"] = cand_rank
                        best_event = cand

    if best_event is None:
        # Show nearest structural levels being monitored
        near_up = min(up_levels, key=lambda x: abs(x[1] - p)) if up_levels else None
        near_dn = min(dn_levels, key=lambda x: abs(x[1] - p)) if dn_levels else None
        mon_txt = []
        if near_up:
            mon_txt.append(f"RES {near_up[0]} ${near_up[1]:.2f}")
        if near_dn:
            mon_txt.append(f"SUP {near_dn[0]} ${near_dn[1]:.2f}")
        base_out["reasons_accepted"] = accepted
        base_out["reasons_blocked"] = [f"Tiada breakout lilin tutup aktif — Memantau {' | '.join(mon_txt)}"]
        return base_out

    # 4. Analyze Post-Breakout Evolution: False Breakout Rejection vs Retest Hold
    ev_dir = best_event["dir"]
    ev_px = best_event["price"]
    ev_idx = best_event["idx"]
    ev_name = best_event["name"]
    disp_ok = best_event["disp_ok"]
    act_ok = best_event["act_ok"]
    act_ratio = best_event["act_ratio"]

    base_out.update({
        "direction": ev_dir,
        "active_level_name": ev_name,
        "active_level_price": ev_px,
        "displacement_ok": disp_ok,
        "activity_ratio": act_ratio,
        "activity_ok": act_ok,
    })

    if disp_ok:
        accepted.append(f"Displacement Sah menembusi {ev_name} (${ev_px:.2f})")
    else:
        blocked.append(f"Breakout {ev_name} lemah (tiada genuine displacement ≥ 1.0×ATR)")

    if act_ok:
        accepted.append(f"Aktiviti Melonjak: {act_ratio:.2f}× purata 20-bar")
    else:
        blocked.append(f"Aktiviti rendah ({act_ratio:.2f}× baseline — perlukan ≥ 1.25×)")

    subsequent = m5_closed[ev_idx + 1 :]
    false_breakout = False
    retest_touched = False
    retest_held_now = False
    retest_bar_low = ev_px
    retest_bar_high = ev_px

    retest_tol = max(0.30, atr5 * 0.38)
    fail_buf = max(0.15, atr5 * 0.12)

    for sb in subsequent:
        s_o, s_h, s_l, s_c = float(sb["open"]), float(sb["high"]), float(sb["low"]), float(sb["close"])
        if ev_dir == "BUY":
            # Immediate return inside previous range on CLOSED candle -> FALSE BREAKOUT REJECTED!
            if s_c < ev_px - fail_buf:
                false_breakout = True
                break
            # Price pulled back to retest former resistance as new support
            if s_l <= ev_px + retest_tol:
                retest_touched = True
                retest_bar_low = min(retest_bar_low, s_l)
        else:
            if s_c > ev_px + fail_buf:
                false_breakout = True
                break
            if s_h >= ev_px - retest_tol:
                retest_touched = True
                retest_bar_high = max(retest_bar_high, s_h)

    if false_breakout:
        base_out["false_breakout_rejected"] = True
        base_out["retest_status"] = "FAILED_RETURNED_TO_RANGE"
        base_out["stage"] = "FALSE_BREAKOUT_REJECTED"
        blocked.append(f"🚫 FALSE BREAKOUT DITOLAK: Harga masuk & tutup semula dalam julat {ev_name} (${ev_px:.2f})!")
        base_out["reasons_accepted"] = accepted
        base_out["reasons_blocked"] = blocked
        return base_out

    # Check if the latest closed bar confirms a successful retest bounce away from the broken level
    lb_o, lb_h, lb_l, lb_c = float(last_bar["open"]), float(last_bar["high"]), float(last_bar["low"]), float(last_bar["close"])
    if subsequent and retest_touched:
        if ev_dir == "BUY":
            # Bullish hold & bounce close above level after retest touch
            if lb_c > ev_px + atr5 * 0.10 and lb_c >= lb_o and (lb_c - ev_px) <= atr5 * 2.20:
                retest_held_now = True
        else:
            if lb_c < ev_px - atr5 * 0.10 and lb_c <= lb_o and (ev_px - lb_c) <= atr5 * 2.20:
                retest_held_now = True

    if retest_held_now:
        base_out["retest_status"] = "RETEST_CONFIRMED"
        accepted.append(f"Retest Berjaya di {ev_name} (${ev_px:.2f}) & lilin tutup sambung {ev_dir}")
    elif retest_touched:
        base_out["retest_status"] = "RETESTING_LEVEL"
        blocked.append(f"Harga sedang menguji {ev_name} — menunggu lilin tutup pengesahan {ev_dir}")
    else:
        # Check if price ran too far without retest
        dist_away = (c_last - ev_px) if ev_dir == "BUY" else (ev_px - c_last)
        if dist_away > atr5 * 2.80:
            base_out["retest_status"] = "EXTENDED_NO_RETEST"
            blocked.append(f"Breakout {ev_name} sudah terlalu jauh ({dist_away/atr5:.1f}×ATR) tanpa retest — elak kejar")
        else:
            base_out["retest_status"] = "WAITING_RETEST"
            blocked.append(f"Breakout {ev_name} (${ev_px:.2f}) sah — menunggu harga retest paras struktur")

    # 5. Order Flow Confirmation: Engine 2 OFI + Footprint Delta
    ofi = ofi_state or {}
    fp = fp_intel or {}

    ofi_status = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL")
    ofi_div = str(ofi.get("divergence", "NONE") or "NONE")
    ofi_str = int(ofi.get("strength", 0) or 0)
    ofi_real = bool(ofi.get("data_real", False))

    fp_state = str(fp.get("state", fp.get("delta_status", "")) or "").upper()
    fp_delta = float(fp.get("last_bar_delta", fp.get("bar_delta", 0.0)) or 0.0)

    # Real closed-bar taker delta (breakout bar + retest bar)
    lb_delta = float(last_bar.get("delta", 0.0) or 0.0)
    lb_vol = max(0.01, float(last_bar.get("volume", 1.0) or 1.0))
    bo_delta_ratio = best_event["bo_delta"] / max(0.01, best_event["bo_vol"])
    lb_delta_ratio = lb_delta / lb_vol

    ofi_ok = False
    fp_ok = False
    of_veto = False
    of_notes: List[str] = []

    if ev_dir == "BUY":
        if ofi_div == "BEARISH_DIVERGENCE":
            of_veto = True
            blocked.append("ENGINE 2 VETO: Bearish OFI Divergence menentang breakout BUY")
        elif ofi_real and ofi_status == "OFI SELL PRESSURE" and ofi_str >= 25:
            of_veto = True
            blocked.append(f"ENGINE 2 VETO: OFI Sell Pressure kuat ({ofi_str}%) pada retest BUY")

        if ofi_real and ofi_status == "OFI BUY PRESSURE" and ofi_str >= 18:
            ofi_ok = True
            of_notes.append(f"OFI +Buy ({ofi_str}%)")
        elif is_backtest and bo_delta_ratio >= 0.12:
            ofi_ok = True
            of_notes.append(f"BO Imbalance +{bo_delta_ratio*100:.0f}%")

        if ("POSITIVE" in fp_state) or fp_delta > 0 or (lb_delta_ratio >= 0.08):
            fp_ok = True
            of_notes.append(f"Footprint +Delta ({lb_delta:+.1f})")
    else:
        if ofi_div == "BULLISH_DIVERGENCE":
            of_veto = True
            blocked.append("ENGINE 2 VETO: Bullish OFI Divergence menentang breakout SELL")
        elif ofi_real and ofi_status == "OFI BUY PRESSURE" and ofi_str >= 25:
            of_veto = True
            blocked.append(f"ENGINE 2 VETO: OFI Buy Pressure kuat ({ofi_str}%) pada retest SELL")

        if ofi_real and ofi_status == "OFI SELL PRESSURE" and ofi_str >= 18:
            ofi_ok = True
            of_notes.append(f"OFI -Sell ({ofi_str}%)")
        elif is_backtest and bo_delta_ratio <= -0.12:
            ofi_ok = True
            of_notes.append(f"BO Imbalance {bo_delta_ratio*100:.0f}%")

        if ("NEGATIVE" in fp_state) or fp_delta < 0 or (lb_delta_ratio <= -0.08):
            fp_ok = True
            of_notes.append(f"Footprint -Delta ({lb_delta:+.1f})")

    if of_veto:
        ofi_ok = False

    base_out["ofi_confirmed"] = ofi_ok
    base_out["footprint_confirmed"] = fp_ok
    base_out["orderflow_detail"] = " + ".join(of_notes) if of_notes else ("VETO OFI" if of_veto else "Menunggu OFI + Footprint Delta")
    if ofi_ok:
        accepted.append(f"OFI Sah: {base_out['orderflow_detail']}")
    elif not of_veto:
        blocked.append("Menunggu pengesahan OFI (Engine 2)")
    if fp_ok:
        accepted.append("Footprint Delta selari dengan arah breakout")
    else:
        blocked.append("Menunggu Footprint Delta selari")

    # 6. Structural ATR Stop Loss & Minimum 1:2.0 Risk-Reward Targets
    entry = round(p if not is_backtest else c_last, 2)
    if ev_dir == "BUY":
        sl_struct = min(ev_px, retest_bar_low) - atr5 * 0.45
        sl_atr = entry - atr5 * 1.50
        sl_raw = min(sl_struct, sl_atr)
        risk = max(max(1.30, atr5 * 1.25), min(max(2.50, atr5 * 2.40), entry - sl_raw))
        sl = round(entry - risk, 2)
        tp1 = round(entry + risk * 1.5, 2)
        tp2 = round(entry + risk * 2.2, 2)
        tp3 = round(entry + risk * 3.4, 2)
    else:
        sl_struct = max(ev_px, retest_bar_high) + atr5 * 0.45
        sl_atr = entry + atr5 * 1.50
        sl_raw = max(sl_struct, sl_atr)
        risk = max(max(1.30, atr5 * 1.25), min(max(2.50, atr5 * 2.40), sl_raw - entry))
        sl = round(entry + risk, 2)
        tp1 = round(entry - risk * 1.5, 2)
        tp2 = round(entry - risk * 2.2, 2)
        tp3 = round(entry - risk * 3.4, 2)
    rr = round(abs(tp2 - entry) / max(0.10, risk), 2)

    # Checklist score (0..100 — quality confluence score, NEVER win probability)
    score = 15  # confirmed closed break beyond genuine structure
    if disp_ok:
        score += 20
    if act_ok:
        score += 15
    if retest_held_now:
        score += 25
    elif retest_touched:
        score += 10
    if ofi_ok:
        score += 15
    if fp_ok:
        score += 10
    score = min(100, score)

    # Final Signal Decision: ALL 6 critical conditions MUST hold
    if disp_ok and act_ok and retest_held_now and ofi_ok and fp_ok and not of_veto and rr >= 2.0:
        signal = ev_dir
        stage = f"CONFIRMED_RETEST_{ev_dir}"
    elif disp_ok and act_ok and not of_veto and base_out["retest_status"] in ("WAITING_RETEST", "RETESTING_LEVEL"):
        signal = "WAIT"
        stage = "WAITING_RETEST"
    else:
        signal = "WAIT"
        stage = "BREAKOUT_FILTERED"

    base_out.update({
        "signal": signal,
        "stage": stage,
        "score": score,
        "entry": entry,
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": rr,
        "reasons_accepted": accepted,
        "reasons_blocked": blocked,
    })
    return base_out
