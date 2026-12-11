"""
GRINGGO ORDERFLOW — SWING ENGINE 2-YEAR REAL HISTORICAL BACKTEST (v150.0)

- Fetches ~17,500 continuous real 1H PAXGUSDT klines (2 full years!) with real taker-buy volume k[9].
- Resamples strictly closed H4 and D1 bars (ZERO look-ahead bias, ZERO repainting).
- Realistic Swing Execution Friction: 7.7p (spread+slippage+commission) + 3.0p multi-day overnight swap = 10.7p total!
- Runs Full Sample, 70/30 Chronological In-Sample vs Out-of-Sample, Quarterly Walk-Forward,
  Slippage Stress Test (7.7p / 10.7p / 15.0p), and 1,000x Monte Carlo simulation.
"""
import json
import math
import random
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

import backtest_precision_engine as bt_base
import swing_institutional_engine as swing_eng
from quantitative_validation_suite import _compute_metrics, _monte_carlo, _rolling_walk_forward


def fetch_paginated_1h_klines(target_bars: int = 17500) -> List[Dict[str, Any]]:
    """Fetch `target_bars` continuous real 1H PAXGUSDT klines (~2 years) via backward pagination."""
    all_raw = []
    end_ms = int(time.time() * 1000)
    base_urls = [
        "https://data-api.binance.vision/api/v3/klines",
        "https://api.binance.com/api/v3/klines",
    ]
    while len(all_raw) < target_bars:
        chunk = None
        for b_url in base_urls:
            try:
                url = f"{b_url}?symbol=PAXGUSDT&interval=1h&limit=1000&endTime={end_ms}"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    chunk = json.loads(resp.read().decode("utf-8"))
                if isinstance(chunk, list) and len(chunk) > 0:
                    break
            except Exception:
                continue
        if not chunk:
            break
        all_raw = chunk + all_raw
        oldest_open_ms = int(chunk[0][0])
        end_ms = oldest_open_ms - 1
        if len(chunk) < 1000:
            break

    seen = set()
    bars = []
    for k in all_raw:
        t_sec = int(int(k[0]) // 1000)
        if t_sec in seen:
            continue
        seen.add(t_sec)
        vol = max(0.01, float(k[5]))
        tb = min(vol, max(0.0, float(k[9])))
        sell_v = max(0.0, vol - tb)
        bars.append({
            "time": t_sec,
            "close_time": t_sec + 3600,
            "open": round(float(k[1]), 2),
            "high": round(float(k[2]), 2),
            "low": round(float(k[3]), 2),
            "close": round(float(k[4]), 2),
            "volume": round(vol, 2),
            "buy_vol": round(tb, 2),
            "sell_vol": round(sell_v, 2),
            "delta": round(tb - sell_v, 2),
            "real_delta": True,
        })
    bars.sort(key=lambda x: x["time"])
    return bars[-target_bars:]


def run_swing_2yr_backtest(target_bars: int = 17500) -> Dict[str, Any]:
    t0 = time.time()
    print(f"=== SWING ENGINE 2-YEAR BACKTEST ({target_bars} real 1H PAXGUSDT bars) ===")
    h1_bars = fetch_paginated_1h_klines(target_bars=target_bars)
    h4_bars = bt_base.resample_bars(h1_bars, 14400)
    d1_bars = bt_base.resample_bars(h1_bars, 86400)
    print(f"Loaded {len(h1_bars)} H1, {len(h4_bars)} H4, {len(d1_bars)} D1 genuine bars in {time.time()-t0:.1f}s.")

    # Pre-compute H4 EMA20 & ATR14 strictly on closed H4 bars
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
    d1_ptr = 0
    cooldown_until = 0

    start_idx = max(300, min(900, len(h1_bars) // 10))  # ~37 days warmup so H4 EMA200 & D1 EMA50 converge
    split_idx = start_idx + int((len(h1_bars) - start_idx) * 0.70)
    split_ts = h1_bars[split_idx]["time"]

    for i in range(start_idx, len(h1_bars)):
        bar = h1_bars[i]
        bar_ts = bar["time"]
        bar_close_ts = bar["close_time"]

        while h4_ptr < len(h4_bars) and h4_bars[h4_ptr]["close_time"] <= bar_close_ts:
            h4_ptr += 1
        while d1_ptr < len(d1_bars) and d1_bars[d1_ptr]["close_time"] <= bar_close_ts:
            d1_ptr += 1

        if h4_ptr < 60 or d1_ptr < 30:
            continue

        cur_h4_ema20 = h4_ema20_all[h4_ptr - 1]
        cur_h4_atr = h4_atr14_all[h4_ptr - 1]

        # 1. Manage open swing trade (max 120 H1 bars = 5 days)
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
                exit_reason = upd["reason"] if upd["closed"] else "TIME_EXIT_5D"
                raw_usd = (exit_px - active_pos["entry"]) if active_pos["direction"] == "BUY" else (active_pos["entry"] - exit_px)
                raw_pips = round(raw_usd * 10.0, 1)
                risk_pips = round(abs(active_pos["entry"] - active_pos["initial_sl"]) * 10.0, 1)
                trades.append({
                    "entry_time": active_pos["entry_time"],
                    "exit_time": bar_ts,
                    "direction": active_pos["direction"],
                    "pattern": active_pos["pattern"],
                    "value_zone": active_pos["value_zone"],
                    "reason": exit_reason,
                    "raw_pips": raw_pips,
                    "risk_pips": max(20.0, risk_pips),
                    "bars_held_h1": held,
                    "is_oos": active_pos["entry_time"] >= split_ts,
                })
                active_pos = None
                cooldown_until = i + 6  # min 6h cooldown between swing setups
            continue

        if i < cooldown_until:
            continue

        # 2. Evaluate Swing Engine strictly on closed D1 / H4 / H1 slices <= bar_close_ts
        d1_win = d1_bars[max(0, d1_ptr - 80) : d1_ptr]
        h4_win = h4_bars[max(0, h4_ptr - 220) : h4_ptr]
        h1_win = h1_bars[max(0, i - 40) : i + 1]

        # Extract prior week high/low strictly from d1_win
        pwh = max(float(b["high"]) for b in d1_win[-12:-5]) if len(d1_win) >= 12 else 0.0
        pwl = min(float(b["low"]) for b in d1_win[-12:-5]) if len(d1_win) >= 12 else 0.0

        res = swing_eng.evaluate_swing_setup(
            d1_closed=d1_win,
            h4_closed=h4_win,
            h1_closed=h1_win,
            live_price=bar["close"],
            news_protection={"news_blocked": False},
            structural_levels={"pwh": pwh, "pwl": pwl},
            is_backtest=True,
            now_ts=float(bar_close_ts),
        )

        if res["signal"] in ("BUY", "SELL"):
            active_pos = {
                "entry_idx": i,
                "entry_time": bar_ts,
                "direction": res["signal"],
                "pattern": res["candle_pattern"],
                "value_zone": res["value_zone"].split("(")[0].strip(),
                "entry": float(res["entry"]),
                "initial_sl": float(res["sl"]),
                "current_sl": float(res["sl"]),
                "be_active": False,
                "trail_active": False,
            }

    in_sample = [t for t in trades if not t["is_oos"]]
    out_sample = [t for t in trades if t["is_oos"]]

    # Primary friction = 10.7p (7.7p spread+slippage+commission + 3.0p overnight swap!)
    full_10_7 = _compute_metrics(trades, friction_pips=10.7)
    is_m = _compute_metrics(in_sample, friction_pips=10.7)
    oos_m = _compute_metrics(out_sample, friction_pips=10.7)
    wf_q = _rolling_walk_forward(trades, window_days=90, friction_pips=10.7)
    mc = _monte_carlo(trades, friction_pips=10.7, iterations=1000)

    by_reason: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        r = t["reason"]
        np = round(t["raw_pips"] - 10.7, 1)
        by_reason.setdefault(r, {"count": 0, "wins": 0, "net_pips": 0.0})
        by_reason[r]["count"] += 1
        by_reason[r]["wins"] += 1 if np > 0 else 0
        by_reason[r]["net_pips"] = round(by_reason[r]["net_pips"] + np, 1)

    by_dir: Dict[str, Any] = {
        "BUY": _compute_metrics([t for t in trades if t["direction"] == "BUY"], friction_pips=10.7),
        "SELL": _compute_metrics([t for t in trades if t["direction"] == "SELL"], friction_pips=10.7),
    }

    report = {
        "engine": "SWING ENGINE — D1/H4 -> H1 INSTITUTIONAL",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "dataset": {
            "symbol": "PAXGUSDT 1H (2 Years Genuine Bars + Real Taker-Buy k[9])",
            "bars_h1": len(h1_bars),
            "bars_h4": len(h4_bars),
            "bars_d1": len(d1_bars),
            "friction_pips_incl_swap": 10.7,
        },
        "full_sample_10_7p": full_10_7,
        "in_sample_70pct": is_m,
        "out_of_sample_30pct": oos_m,
        "walk_forward_quarterly": wf_q,
        "monte_carlo_1000x": mc,
        "stress_test": {
            "no_swap_7_7p": _compute_metrics(trades, friction_pips=7.7),
            "with_swap_10_7p": full_10_7,
            "high_stress_15_0p": _compute_metrics(trades, friction_pips=15.0),
        },
        "by_direction": by_dir,
        "by_exit_reason": by_reason,
        "elapsed_sec": round(time.time() - t0, 1),
    }

    out_path = Path(__file__).parent / "backtest_swing_2yr_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== SWING ENGINE 2-YEAR BACKTEST REPORT ===")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    run_swing_2yr_backtest(target_bars=17500)
