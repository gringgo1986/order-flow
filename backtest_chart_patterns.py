"""
GRINGGO ORDERFLOW — 2-YEAR REAL HISTORICAL BACKTEST: CHART PATTERNS (v151.0)
(Quasimodo QM vs Institutional Double Top/Bottom M/W vs Head & Shoulders / IH&S)

- 17,500 continuous real 1H PAXGUSDT bars (~2 full years) with real taker-buy k[9].
- Strictly ZERO repainting & ZERO look-ahead bias (bar `i` sees only closed bars <= i).
- Realistic cost: 10.7 pips (7.7p spread/slippage/commission + 3.0p overnight swap).
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

import backtest_precision_engine as bt_base
import backtest_swing_engine as bt_sw
import swing_institutional_engine as swing_eng
import chart_pattern_engine as cp_eng
from quantitative_validation_suite import _compute_metrics, _monte_carlo, _rolling_walk_forward


def run_chart_patterns_2yr_backtest(target_bars: int = 17500) -> Dict[str, Any]:
    t0 = time.time()
    print(f"=== CHART PATTERNS 2-YEAR BACKTEST ({target_bars} real 1H PAXGUSDT bars) ===")
    h1_bars = bt_sw.fetch_paginated_1h_klines(target_bars=target_bars)
    h4_bars = bt_base.resample_bars(h1_bars, 14400)
    print(f"Loaded {len(h1_bars)} H1, {len(h4_bars)} H4 genuine bars in {time.time()-t0:.1f}s.")

    h4_closes = [float(b["close"]) for b in h4_bars]
    h4_ema20_all = swing_eng._ema_series(h4_closes, 20)
    h4_atr14_all = [4.0] * len(h4_bars)
    trs4 = [0.0]
    for i in range(1, len(h4_bars)):
        h, l, pc = h4_bars[i]["high"], h4_bars[i]["low"], h4_bars[i - 1]["close"]
        trs4.append(max(h - l, abs(h - pc), abs(l - pc)))
        if i >= 14:
            h4_atr14_all[i] = max(3.0, sum(trs4[i - 13 : i + 1]) / 14.0)

    trades: List[Dict[str, Any]] = []
    active_pos = None
    h4_ptr = 0
    cooldown_until = 0
    start_idx = 200
    split_idx = start_idx + int((len(h1_bars) - start_idx) * 0.70)
    split_ts = h1_bars[split_idx]["time"]

    for i in range(start_idx, len(h1_bars)):
        bar = h1_bars[i]
        bar_ts = bar["time"]
        bar_close_ts = bar["close_time"]
        while h4_ptr < len(h4_bars) and h4_bars[h4_ptr]["close_time"] <= bar_close_ts:
            h4_ptr += 1
        if h4_ptr < 30:
            continue

        cur_h4_ema20 = h4_ema20_all[h4_ptr - 1]
        cur_h4_atr = h4_atr14_all[h4_ptr - 1]

        if active_pos is not None:
            upd = swing_eng.evaluate_swing_exit_step(
                direction=active_pos["direction"],
                entry=active_pos["entry"],
                initial_sl=active_pos["initial_sl"],
                current_sl=active_pos["current_sl"],
                closed_h1_bar=bar,
                h4_ema20=cur_h4_ema20,
                h4_atr=cur_h4_atr,
                be_active=active_pos["be_active"],
                trail_active=active_pos["trail_active"],
            )
            active_pos["current_sl"] = upd["new_sl"]
            active_pos["be_active"] = upd["be_active"]
            active_pos["trail_active"] = upd["trail_active"]
            held = i - active_pos["entry_idx"]
            if upd["closed"] or held >= 120:
                exit_px = upd["exit_price"] if upd["closed"] else float(bar["close"])
                raw_usd = (exit_px - active_pos["entry"]) if active_pos["direction"] == "BUY" else (active_pos["entry"] - exit_px)
                raw_pips = round(raw_usd * 10.0, 1)
                risk_pips = round(abs(active_pos["entry"] - active_pos["initial_sl"]) * 10.0, 1)
                trades.append({
                    "entry_time": active_pos["entry_time"],
                    "exit_time": bar_ts,
                    "direction": active_pos["direction"],
                    "family": active_pos["family"],
                    "code": active_pos["code"],
                    "of_div": active_pos["of_div"],
                    "raw_pips": raw_pips,
                    "risk_pips": max(20.0, risk_pips),
                    "is_oos": active_pos["entry_time"] >= split_ts,
                })
                active_pos = None
                cooldown_until = i + 4
            continue

        if i < cooldown_until:
            continue

        # Detect patterns strictly on closed H1 window <= i
        h1_win = h1_bars[max(0, i - 140) : i + 1]
        res = cp_eng.detect_chart_patterns(h1_win, timeframe="H1", live_price=bar["close"], max_patterns=3)
        sig = res.get("active_signal")
        if sig and sig.get("of_divergence"):
            code = sig["code"]
            fam = "QUASIMODO_QM" if "QM" in code else ("DOUBLE_TOP_BOTTOM" if "DOUBLE" in code else "HEAD_SHOULDERS")
            active_pos = {
                "entry_idx": i,
                "entry_time": bar_ts,
                "direction": sig["direction"],
                "family": fam,
                "code": code,
                "of_div": bool(sig["of_divergence"]),
                "entry": float(sig["entry"]),
                "initial_sl": float(sig["sl"]),
                "current_sl": float(sig["sl"]),
                "be_active": False,
                "trail_active": False,
            }

    in_sample = [t for t in trades if not t["is_oos"]]
    out_sample = [t for t in trades if t["is_oos"]]
    full_m = _compute_metrics(trades, friction_pips=10.7)
    is_m = _compute_metrics(in_sample, friction_pips=10.7)
    oos_m = _compute_metrics(out_sample, friction_pips=10.7)
    mc = _monte_carlo(trades, friction_pips=10.7, iterations=1000)
    wf = _rolling_walk_forward(trades, window_days=90, friction_pips=10.7)

    by_family = {}
    for fam in ("QUASIMODO_QM", "DOUBLE_TOP_BOTTOM", "HEAD_SHOULDERS"):
        sub = [t for t in trades if t["family"] == fam]
        by_family[fam] = _compute_metrics(sub, friction_pips=10.7)

    report = {
        "engine": "INSTITUTIONAL CHART PATTERNS (M / W / QM / H&S)",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "bars_h1": len(h1_bars),
        "friction_pips_incl_swap": 10.7,
        "full_sample_10_7p": full_m,
        "in_sample_70pct": is_m,
        "out_of_sample_30pct": oos_m,
        "walk_forward_quarterly": wf,
        "monte_carlo_1000x": mc,
        "by_family": by_family,
        "elapsed_sec": round(time.time() - t0, 1),
    }

    out_path = Path(__file__).parent / "backtest_chart_patterns_2yr_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== CHART PATTERNS 2-YEAR BACKTEST REPORT ===")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    run_chart_patterns_2yr_backtest(target_bars=17500)
