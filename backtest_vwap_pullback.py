"""
GRINGGO ORDERFLOW — ENGINE 3 HISTORICAL BACKTEST (VWAP INSTITUTIONAL TREND PULLBACK)
- 100% Real Historical Gold Market Data (Binance PAXGUSDT 5m klines with genuine taker-buy delta k[9]).
- Strictly ZERO repainting & ZERO look-ahead bias (bar `i` sees only bars <= i and closed H1/M15 bars).
- Realistic Broker Friction: Spread $0.50 (5.0p) + Slippage $0.20 (2.0p) + Commission $0.07 (0.7p) = 7.7p total.
- Tests full Engine 1 Regime Gate + Engine 3 VWAP Pullback + Dynamic Invalidation + 3-Stage ATR Trailing Exit.
"""
import json
import time
from pathlib import Path
from typing import List, Dict, Any

import backtest_precision_engine as bt_base
import market_regime_engine as regime_engine
import vwap_pullback_engine as vwap_pb


def run_vwap_pullback_backtest(target_bars: int = 45000) -> Dict[str, Any]:
    t0 = time.time()
    print(f"Fetching {target_bars} real 5m PAXGUSDT klines...")
    m5_bars = bt_base.fetch_paginated_5m_klines(target_bars=target_bars)
    m15_bars = bt_base.resample_bars(m5_bars, 900)
    h1_bars = bt_base.resample_bars(m5_bars, 3600)
    print(f"Loaded {len(m5_bars)} M5, {len(m15_bars)} M15, {len(h1_bars)} H1 genuine bars in {time.time()-t0:.1f}s.")

    # Pre-compute M5 EMA20 for fast trailing exit updates
    closes_all = [float(b["close"]) for b in m5_bars]
    ema20_all = vwap_pb._ema_series(closes_all, 20)

    # Pre-compute rolling ATR(14) for M5
    atr14_all = [1.0] * len(m5_bars)
    trs: List[float] = [0.0]
    for i in range(1, len(m5_bars)):
        h, l, pc = m5_bars[i]["high"], m5_bars[i]["low"], m5_bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        if i >= 14:
            atr14_all[i] = max(0.45, sum(trs[i - 13 : i + 1]) / 14.0)

    trades: List[Dict[str, Any]] = []
    active_pos = None
    m15_ptr = 0
    h1_ptr = 0
    last_regime_m15_ptr = -1
    cached_regime = None
    cooldown_until_idx = 0

    # Friction: $0.50 spread + $0.20 slippage + $0.07 commission = $0.77 (7.7 pips)
    FRICTION_USD = 0.77

    # Start after warm-up (250 H1 bars -> ~3000 M5 bars so EMA200 on H1 & M5 are fully converged)
    start_idx = max(300, min(3200, len(m5_bars) // 8))
    for i in range(start_idx, len(m5_bars)):
        bar = m5_bars[i]
        bar_close_ts = bar["time"] + 300

        # Advance strictly closed M15 and H1 pointers (ZERO look-ahead)
        while m15_ptr < len(m15_bars) and m15_bars[m15_ptr]["close_time"] <= bar_close_ts:
            m15_ptr += 1
        while h1_ptr < len(h1_bars) and h1_bars[h1_ptr]["close_time"] <= bar_close_ts:
            h1_ptr += 1

        # 1. Manage open position using Dynamic Invalidation + 3-Stage ATR/EMA20 Trailing Exit
        if active_pos is not None:
            upd = vwap_pb.evaluate_dynamic_exit_step(
                direction=active_pos["direction"],
                entry=active_pos["entry"],
                initial_sl=active_pos["initial_sl"],
                current_sl=active_pos["current_sl"],
                invalidation_level=active_pos["invalidation_level"],
                closed_bar=bar,
                ema20=ema20_all[i],
                atr14=atr14_all[i],
                be_active=active_pos["be_active"],
                trail_active=active_pos["trail_active"],
            )
            active_pos["current_sl"] = upd["new_sl"]
            active_pos["be_active"] = upd["be_active"]
            active_pos["trail_active"] = upd["trail_active"]
            bars_held = i - active_pos["entry_idx"]

            if upd["closed"] or bars_held >= 96:  # max 8h intraday hold
                exit_px = upd["exit_price"] if upd["closed"] else float(bar["close"])
                exit_reason = upd["reason"] if upd["closed"] else "TIME_EXIT_8H"
                raw_usd = (exit_px - active_pos["entry"]) if active_pos["direction"] == "BUY" else (active_pos["entry"] - exit_px)
                net_usd = raw_usd - FRICTION_USD
                net_pips = round(net_usd * 10.0, 1)
                trades.append({
                    "entry_time": active_pos["entry_time"],
                    "exit_time": bar["time"],
                    "direction": active_pos["direction"],
                    "regime": active_pos["regime"],
                    "pattern": active_pos["pattern"],
                    "pb_target": active_pos["pb_target"],
                    "entry": active_pos["entry"],
                    "exit": round(exit_px, 2),
                    "reason": exit_reason,
                    "net_pips": net_pips,
                    "win": net_pips > 0,
                    "bars_held": bars_held,
                })
                active_pos = None
                cooldown_until_idx = i + 4  # minimum 20m cooldown after trade closes
            continue

        if i < cooldown_until_idx or h1_ptr < 60 or m15_ptr < 60:
            continue

        # 2. Cache Engine 1 Market Regime per closed M15 bar
        if m15_ptr != last_regime_m15_ptr or cached_regime is None:
            h1_slice = h1_bars[max(0, h1_ptr - 220) : h1_ptr]
            m15_slice = m15_bars[max(0, m15_ptr - 120) : m15_ptr]
            m5_slice_reg = m5_bars[max(0, i - 100) : i + 1]
            cached_regime = regime_engine.classify_market_regime(
                h1_closed=h1_slice,
                m15_closed=m15_slice,
                m5_closed=m5_slice_reg,
                live_price=bar["close"],
                spread=0.50,
                live_vwap=0.0,
                news_shield={"is_blocked": False},
                bookmap_intel={},
                utc_ts=float(bar_close_ts),
                is_backtest=True,
            )
            last_regime_m15_ptr = m15_ptr

        # Fast skip when Engine 1 blocks non-trending regimes (only TRENDING_BULLISH / TRENDING_BEARISH allowed)
        if cached_regime.get("regime_code") not in ("TRENDING_BULLISH", "TRENDING_BEARISH"):
            continue

        # 3. Evaluate Engine 3 VWAP Pullback strictly on closed bars <= i
        m5_win = m5_bars[max(0, i - 240) : i + 1]
        m15_win = m15_bars[max(0, m15_ptr - 120) : m15_ptr]
        res = vwap_pb.evaluate_vwap_pullback(
            m5_closed=m5_win,
            m15_closed=m15_win,
            live_price=bar["close"],
            live_vwap=0.0,
            regime_state=cached_regime,
            ofi_state={},
            fp_intel={},
            bm_intel={},
            spread=0.50,
            is_backtest=True,
        )

        if res["signal"] in ("BUY", "SELL"):
            active_pos = {
                "entry_idx": i,
                "entry_time": bar["time"],
                "direction": res["signal"],
                "regime": cached_regime.get("regime", "UNKNOWN"),
                "pattern": res["rejection_pattern"],
                "pb_target": res["pullback_target"],
                "entry": res["entry"],
                "initial_sl": res["sl"],
                "current_sl": res["sl"],
                "invalidation_level": res["invalidation_level"],
                "be_active": False,
                "trail_active": False,
            }

    # Summarize statistics
    total = len(trades)
    wins = [t for t in trades if t["win"]]
    losses = [t for t in trades if not t["win"]]
    gross_win = sum(t["net_pips"] for t in wins)
    gross_loss = abs(sum(t["net_pips"] for t in losses))
    net_total = round(sum(t["net_pips"] for t in trades), 1)
    win_rate = round((len(wins) / total) * 100.0, 2) if total > 0 else 0.0
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    expectancy = round(net_total / total, 2) if total > 0 else 0.0

    # Equity curve & Max Drawdown (pips)
    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    for t in trades:
        eq += t["net_pips"]
        if eq > peak:
            peak = eq
        dd = peak - eq
        if dd > max_dd:
            max_dd = dd

    by_reason: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        r = t["reason"]
        if r not in by_reason:
            by_reason[r] = {"count": 0, "wins": 0, "net_pips": 0.0}
        by_reason[r]["count"] += 1
        by_reason[r]["wins"] += 1 if t["win"] else 0
        by_reason[r]["net_pips"] = round(by_reason[r]["net_pips"] + t["net_pips"], 1)

    by_regime: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        rg = t["regime"]
        if rg not in by_regime:
            by_regime[rg] = {"count": 0, "wins": 0, "net_pips": 0.0}
        by_regime[rg]["count"] += 1
        by_regime[rg]["wins"] += 1 if t["win"] else 0
        by_regime[rg]["net_pips"] = round(by_regime[rg]["net_pips"] + t["net_pips"], 1)

    summary = {
        "engine": "ENGINE 3 — VWAP INSTITUTIONAL TREND PULLBACK",
        "bars_tested_m5": len(m5_bars),
        "friction_pips": 7.7,
        "total_trades": total,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": win_rate,
        "profit_factor": pf,
        "net_pips": net_total,
        "expectancy_pips": expectancy,
        "max_drawdown_pips": round(max_dd, 1),
        "avg_win_pips": round(gross_win / len(wins), 1) if wins else 0.0,
        "avg_loss_pips": round(gross_loss / len(losses), 1) if losses else 0.0,
        "by_exit_reason": by_reason,
        "by_regime": by_regime,
        "elapsed_sec": round(time.time() - t0, 1),
    }

    out_path = Path(__file__).parent / "backtest_engine3_vwap_report.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n=== ENGINE 3 VWAP PULLBACK BACKTEST REPORT ===")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_vwap_pullback_backtest(target_bars=55000)
