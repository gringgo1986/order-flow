"""
GRINGGO ORDERFLOW — ENGINE 6: LIQUIDITY SWEEP MEAN REVERSION (v146.0)

Activates STRICTLY during a confirmed SIDEWAYS / RANGING regime (Engine 1).
NEVER trades mean reversion against strong directional momentum (TRENDING / BREAKOUT / ADX >= 24).

Detects strictly on CLOSED candles (ZERO repainting, ZERO look-ahead bias):
  - Equal Highs (EQH) & Equal Lows (EQL) liquidity pools
  - Range boundaries (Range High / Range Low / Midpoint equilibrium)
  - Liquidity Sweep (wick raid beyond EQH/EQL or Range Boundary)
  - Reclaim (closed bar closes back inside the range boundary)
  - Failed Breakout (recent breakout attempt that immediately closed back inside range)
  - Footprint Exhaustion (auction volume drying up at sweep extreme / reversal delta)
  - Opposing Order Flow (Engine 2 OFI turning against the sweep direction)
  - Closed-candle price confirmation before entering (minimum 1:2.0 R:R)
"""
import time
from typing import Dict, Any, List, Optional, Tuple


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


def _find_fractals(bars: List[Dict[str, Any]], left: int = 2, right: int = 2) -> Tuple[List[float], List[float]]:
    hi_lvls: List[float] = []
    lo_lvls: List[float] = []
    n = len(bars)
    if n < left + right + 1:
        return hi_lvls, lo_lvls
    for i in range(left, n - right):
        hi = float(bars[i]["high"])
        lo = float(bars[i]["low"])
        if all(hi > float(bars[j]["high"]) for j in range(i - left, i)) and all(
            hi >= float(bars[j]["high"]) for j in range(i + 1, i + right + 1)
        ):
            hi_lvls.append(round(hi, 2))
        if all(lo < float(bars[j]["low"]) for j in range(i - left, i)) and all(
            lo <= float(bars[j]["low"]) for j in range(i + 1, i + right + 1)
        ):
            lo_lvls.append(round(lo, 2))
    return hi_lvls, lo_lvls


def _detect_equal_levels(levels: List[float], tol: float, pick_highest: bool) -> float:
    """Finds Equal Highs (EQH) or Equal Lows (EQL) where >= 2 swings cluster within `tol`."""
    if len(levels) < 2:
        return 0.0
    best = 0.0
    for i in range(len(levels)):
        for j in range(i + 1, len(levels)):
            if abs(levels[i] - levels[j]) <= tol:
                avg = round((levels[i] + levels[j]) * 0.5, 2)
                if best == 0.0 or (pick_highest and avg > best) or ((not pick_highest) and avg < best):
                    best = avg
    return best


def evaluate_sweep_mean_reversion(
    m5_closed: List[Dict[str, Any]],
    m15_closed: List[Dict[str, Any]],
    live_price: float,
    regime_state: Optional[Dict[str, Any]] = None,
    ofi_state: Optional[Dict[str, Any]] = None,
    fp_intel: Optional[Dict[str, Any]] = None,
    breakout_state: Optional[Dict[str, Any]] = None,
    is_backtest: bool = False,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Evaluates ENGINE 6 — LIQUIDITY SWEEP MEAN REVERSION strictly on CLOSED M5/M15 candles.
    Hard-gated to SIDEWAYS / RANGING regime ONLY (zero counter-trend fading against momentum!).
    """
    now = float(now_ts or time.time())
    out: Dict[str, Any] = {
        "engine": "ENGINE 6 — LIQUIDITY SWEEP MEAN REVERSION",
        "signal": "WAIT",
        "stage": "SCANNING",
        "direction": "NONE",
        "regime_gate": "LOCKED",
        "range_high": 0.0,
        "range_low": 0.0,
        "range_mid": 0.0,
        "eqh": 0.0,
        "eql": 0.0,
        "sweep_detected": False,
        "sweep_type": "NONE",
        "reclaim_confirmed": False,
        "failed_breakout_detected": False,
        "exhaustion_confirmed": False,
        "opposing_of_confirmed": False,
        "price_confirmed": False,
        "score": 0,
        "entry": 0.0,
        "entry_zone": "",
        "sl": 0.0,
        "tp1": 0.0,
        "tp2": 0.0,
        "tp3": 0.0,
        "rr": 0.0,
        "invalidation_rule": "",
        "reasons_accepted": [],
        "reasons_blocked": [],
        "updated_utc_ms": int(now * 1000),
    }

    if len(m5_closed) < 35:
        out["reasons_blocked"].append("Data lilin tertutup M5 tidak mencukupi (< 35 bar)")
        return out

    reg = regime_state or {}
    reg_code = str(reg.get("regime_code", "") or "")
    reg_name = str(reg.get("regime", "") or "")
    reg_metrics = reg.get("metrics") or {}
    adx_val = float(reg_metrics.get("adx_h1", reg_metrics.get("eff_adx", 0.0)) or 0.0)

    # v183.0 Aligned Regime Gate: activate whenever Engine 1 confirms SIDEWAYS/RANGING & ADX < 28.0
    if reg_code != "SIDEWAYS" or adx_val >= 28.0:
        out["regime_gate"] = f"BLOCKED ({reg_name or reg_code or 'NON-RANGING'}, ADX {adx_val:.1f})"
        out["stage"] = "REGIME_BLOCKED"
        if reg_code == "SIDEWAYS" and adx_val >= 28.0:
            out["reasons_blocked"].append(
                f"Sweep Revert Dikunci: ADX terlalu kuat ({adx_val:.1f} ≥ 28.0) — elak mean reversion melawan momentum"
            )
        else:
            out["reasons_blocked"].append(
                f"Sweep Revert Dikunci: Hanya aktif semasa rejim SIDEWAYS/RANGING (semasa: {reg_name or reg_code}, ADX {adx_val:.1f})"
            )
        return out

    out["regime_gate"] = f"ACTIVE (SIDEWAYS / RANGING, ADX {adx_val:.1f})"
    accepted: List[str] = [f"Engine 1 Sah: Pasaran SIDEWAYS/RANGING (ADX {adx_val:.1f} < 28)"]
    blocked: List[str] = []

    atr5 = max(0.50, _calc_atr(m5_closed, 14))
    # Range Boundaries & EQH/EQL strictly from preceding bars (exclude last 3 M5 bars so sweep bar doesn't corrupt range!)
    ref_m15 = m15_closed[-36:-1] if len(m15_closed) >= 20 else m5_closed[-48:-3]
    hi_sw, lo_sw = _find_fractals(ref_m15, left=2, right=2)
    eq_tol = max(0.35, atr5 * 0.40)
    eqh = _detect_equal_levels(hi_sw, eq_tol, pick_highest=True)
    eql = _detect_equal_levels(lo_sw, eq_tol, pick_highest=False)

    # Range boundaries from prior 28 closed M5 bars before the last 3 bars
    rng_slice = m5_closed[-31:-3]
    r_high = round(max(float(b["high"]) for b in rng_slice), 2)
    r_low = round(min(float(b["low"]) for b in rng_slice), 2)
    r_span = max(0.50, r_high - r_low)
    r_mid = round((r_high + r_low) * 0.5, 2)

    out.update({
        "range_high": r_high,
        "range_low": r_low,
        "range_mid": r_mid,
        "eqh": eqh,
        "eql": eql,
    })

    if r_span < max(2.20, atr5 * 2.2):
        blocked.append(f"Julat range terlalu sempit (${r_span:.2f}) — tidak cukup ruang untuk minimum 1:2 R:R")
        out["reasons_accepted"] = accepted
        out["reasons_blocked"] = blocked
        return out

    # Target boundaries (prefer EQH/EQL if present near edge, else Range High/Low)
    top_bound = eqh if (eqh > 100.0 and abs(eqh - r_high) <= atr5 * 1.2) else r_high
    bot_bound = eql if (eql > 100.0 and abs(eql - r_low) <= atr5 * 1.2) else r_low

    # Evaluate latest 3 closed M5 bars for Liquidity Sweep -> Reclaim / Failed Breakout -> Price Confirmation
    b_prev2 = m5_closed[-3]
    b_sweep = m5_closed[-2]
    b_conf = m5_closed[-1]

    sw_o, sw_h, sw_l, sw_c = float(b_sweep["open"]), float(b_sweep["high"]), float(b_sweep["low"]), float(b_sweep["close"])
    cf_o, cf_h, cf_l, cf_c = float(b_conf["open"]), float(b_conf["high"]), float(b_conf["low"]), float(b_conf["close"])
    p2_h, p2_l, p2_c = float(b_prev2["high"]), float(b_prev2["low"]), float(b_prev2["close"])
    p = float(live_price or cf_c)

    bo_s = breakout_state or {}
    bo_failed = bool(bo_s.get("false_breakout_rejected", False))
    bo_dir = str(bo_s.get("direction", "NONE") or "NONE")

    # Detect SELL Sweep (Raid above EQH/Range High + Reclaim back inside) vs BUY Sweep (Raid below EQL/Range Low + Reclaim)
    sweep_margin = max(0.15, atr5 * 0.12)

    sell_wick_raid = (sw_h > top_bound + sweep_margin) or (cf_h > top_bound + sweep_margin) or (p2_h > top_bound + sweep_margin)
    sell_failed_bo = (sw_c > top_bound and cf_c < top_bound - sweep_margin * 0.5) or (bo_failed and bo_dir == "BUY")
    sell_reclaim = sell_wick_raid and (cf_c < top_bound - sweep_margin * 0.4) and (cf_c <= cf_o)

    buy_wick_raid = (sw_l < bot_bound - sweep_margin) or (cf_l < bot_bound - sweep_margin) or (p2_l < bot_bound - sweep_margin)
    buy_failed_bo = (sw_c < bot_bound and cf_c > bot_bound + sweep_margin * 0.5) or (bo_failed and bo_dir == "SELL")
    buy_reclaim = buy_wick_raid and (cf_c > bot_bound + sweep_margin * 0.4) and (cf_c >= cf_o)

    cand_dir = "NONE"
    sweep_type = "NONE"
    sweep_extreme = 0.0
    failed_bo_flag = False
    reclaim_ok = False

    if buy_reclaim or buy_failed_bo:
        cand_dir = "BUY"
        sweep_extreme = min(sw_l, cf_l, p2_l)
        failed_bo_flag = bool(buy_failed_bo)
        reclaim_ok = bool(buy_reclaim or buy_failed_bo)
        sweep_type = "EQL_SWEEP_RECLAIM" if (eql > 100.0 and bot_bound == eql) else ("FAILED_BREAKDOWN" if buy_failed_bo else "RANGE_LOW_SWEEP")
    elif sell_reclaim or sell_failed_bo:
        cand_dir = "SELL"
        sweep_extreme = max(sw_h, cf_h, p2_h)
        failed_bo_flag = bool(sell_failed_bo)
        reclaim_ok = bool(sell_reclaim or sell_failed_bo)
        sweep_type = "EQH_SWEEP_RECLAIM" if (eqh > 100.0 and top_bound == eqh) else ("FAILED_BREAKOUT" if sell_failed_bo else "RANGE_HIGH_SWEEP")

    if cand_dir == "NONE":
        out["reasons_accepted"] = accepted
        out["reasons_blocked"] = [
            f"Memantau tepi julat Range [${r_low:.2f} .. ${r_high:.2f}]"
            + (f" (EQH ${eqh:.2f} / EQL ${eql:.2f})" if (eqh > 0 or eql > 0) else "")
        ]
        return out

    out["direction"] = cand_dir
    out["sweep_detected"] = True
    out["sweep_type"] = sweep_type
    out["reclaim_confirmed"] = reclaim_ok
    out["failed_breakout_detected"] = failed_bo_flag
    accepted.append(f"{sweep_type.replace('_', ' ')} dikesan (ekstrem ${sweep_extreme:.2f}, tutup balik ${cf_c:.2f})")

    # Price confirmation: closed bar closes decisively back inside range away from extreme
    cf_rng = max(0.05, cf_h - cf_l)
    if cand_dir == "BUY":
        price_conf = (cf_c > cf_o) and (cf_c > bot_bound + atr5 * 0.12) and ((cf_c - cf_l) / cf_rng >= 0.55)
    else:
        price_conf = (cf_c < cf_o) and (cf_c < top_bound - atr5 * 0.12) and ((cf_h - cf_c) / cf_rng >= 0.55)
    out["price_confirmed"] = price_conf
    if price_conf:
        accepted.append(f"Pengesahan Harga Lilin Tutup {cand_dir} kukuh di ${cf_c:.2f}")
    else:
        blocked.append(f"Menunggu lilin tutup pengesahan {cand_dir} kembali kukuh dalam julat")

    # Footprint Exhaustion & Opposing Order Flow (Engine 2 OFI + Footprint Delta)
    fp = fp_intel or {}
    ofi = ofi_state or {}
    fp_exh = str(fp.get("exhaustion", "NONE") or "NONE").upper()
    fp_abs = str(fp.get("absorption", "NONE") or "NONE").upper()
    ofi_status = str(ofi.get("status", "OFI NEUTRAL") or "OFI NEUTRAL").upper()
    ofi_div = str(ofi.get("divergence", "NONE") or "NONE").upper()
    ofi_str = int(ofi.get("strength", 0) or 0)
    ofi_real = bool(ofi.get("data_real", False))

    cf_delta = float(b_conf.get("delta", 0.0) or 0.0)
    sw_delta = float(b_sweep.get("delta", 0.0) or 0.0)
    cf_vol = max(0.01, float(b_conf.get("volume", 1.0) or 1.0))

    if cand_dir == "BUY":
        exh_ok = (fp_exh == "SELL_EXHAUSTION") or (fp_abs == "BUY_ABSORPTION") or (sw_delta < 0 and cf_delta > max(0.2, cf_vol * 0.08))
        of_ok = (ofi_real and (ofi_status == "OFI BUY PRESSURE" or ofi_div == "BULLISH_DIVERGENCE") and ofi_str >= 15) or (
            cf_delta > max(0.5, cf_vol * 0.10)
        )
        of_veto = ofi_real and ofi_status == "OFI SELL PRESSURE" and ofi_str >= 30
    else:
        exh_ok = (fp_exh == "BUY_EXHAUSTION") or (fp_abs == "SELL_ABSORPTION") or (sw_delta > 0 and cf_delta < -max(0.2, cf_vol * 0.08))
        of_ok = (ofi_real and (ofi_status == "OFI SELL PRESSURE" or ofi_div == "BEARISH_DIVERGENCE") and ofi_str >= 15) or (
            cf_delta < -max(0.5, cf_vol * 0.10)
        )
        of_veto = ofi_real and ofi_status == "OFI BUY PRESSURE" and ofi_str >= 30

    out["exhaustion_confirmed"] = exh_ok
    out["opposing_of_confirmed"] = of_ok and not of_veto
    if exh_ok:
        accepted.append("Footprint Exhaustion / Peralihan Delta dikesan di ekstrem sweep")
    else:
        blocked.append("Tiada bukti Footprint Exhaustion pada ekstrem sweep")

    if of_veto:
        blocked.append(f"ENGINE 2 VETO: Tekanan OFI masih kuat menyokong arah sweep ({ofi_status} {ofi_str}%)")
    elif of_ok:
        accepted.append("Aliran Pesanan Songsang (Opposing Order Flow) sah menyokong Mean Reversion")
    else:
        blocked.append("Menunggu pengesahan Opposing Order Flow (OFI / Delta)")

    # Structural SL beyond sweep extreme + Minimum 1:2.0 Risk:Reward toward opposite range edge
    entry = round(p if not is_backtest else cf_c, 2)
    if cand_dir == "BUY":
        sl_raw = sweep_extreme - atr5 * 0.35
        risk = max(max(1.20, atr5 * 1.10), min(max(2.30, atr5 * 2.15), entry - sl_raw))
        sl = round(entry - risk, 2)
        tp1 = round(max(r_mid, entry + risk * 1.35), 2)
        tp2 = round(max(r_high - atr5 * 0.25, entry + risk * 2.1), 2)
        tp3 = round(entry + risk * 3.0, 2)
        e_zone = f"${bot_bound:.2f} - ${entry:.2f}"
        inv_rule = f"Batal jika lilin M5 tutup di bawah ekstrem sweep ${sweep_extreme:.2f} atau Engine 1 keluar dari SIDEWAYS"
    else:
        sl_raw = sweep_extreme + atr5 * 0.35
        risk = max(max(1.20, atr5 * 1.10), min(max(2.30, atr5 * 2.15), sl_raw - entry))
        sl = round(entry + risk, 2)
        tp1 = round(min(r_mid, entry - risk * 1.35), 2)
        tp2 = round(min(r_low + atr5 * 0.25, entry - risk * 2.1), 2)
        tp3 = round(entry - risk * 3.0, 2)
        e_zone = f"${entry:.2f} - ${top_bound:.2f}"
        inv_rule = f"Batal jika lilin M5 tutup di atas ekstrem sweep ${sweep_extreme:.2f} atau Engine 1 keluar dari SIDEWAYS"

    rr = round(abs(tp2 - entry) / max(0.10, risk), 2)
    if rr < 2.0:
        blocked.append(f"R:R tidak mencapai minimum 1:2.0 (semasa 1:{rr:.2f})")

    score = 20  # SIDEWAYS regime confirmed
    if reclaim_ok:
        score += 25
    if failed_bo_flag:
        score += 10
    if price_conf:
        score += 20
    if exh_ok:
        score += 15
    if of_ok and not of_veto:
        score += 10
    score = min(100, score)

    if reclaim_ok and price_conf and exh_ok and of_ok and not of_veto and rr >= 2.0:
        signal = cand_dir
        stage = f"CONFIRMED_SWEEP_{cand_dir}"
    else:
        signal = "WAIT"
        stage = "SWEEP_WATCHLIST"

    out.update({
        "signal": signal,
        "stage": stage,
        "score": score,
        "entry": entry,
        "entry_zone": e_zone,
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr": rr,
        "invalidation_rule": inv_rule,
        "reasons_accepted": accepted,
        "reasons_blocked": blocked,
    })
    return out
