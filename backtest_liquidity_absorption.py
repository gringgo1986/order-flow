"""
GRINGGO ORDERFLOW — ENGINE 5 HISTORICAL BACKTEST (LIQUIDITY ABSORPTION REVERSAL)
- 100% Real Historical Gold Market Data (Binance PAXGUSDT 5m klines with genuine taker-buy delta k[9]).
- Strictly ZERO repainting & ZERO look-ahead bias (bar `i` sees ONLY bars <= i and closed M15/H1/D1 bars).
- Realistic Broker Friction: Spread $0.50 (5.0p) + Slippage $0.20 (2.0p) + Commission $0.07 (0.7p) = 7.7p total.
- Evaluates Footprint Effort-vs-Result Absorption + Delta Divergence at Genuine UTC S/R Zones
  + Closed-Candle Structure Confirmation + 3-Stage ATR/EMA20 Trailing Exit.
"""
import json
import time
from pathlib import Path
from typing import List, Dict, Any

import backtest_precision_engine as bt_base
import market_regime_engine as regime_engine
import structural_breakout_engine as bo_engine
import vwap_pullback_engine as vwap_pb
from liquidity_absorption_engine import LiquidityAbsorptionEngine


def run_liquidity_absorption_backtest(target_bars: int = 55000) -> Dict[str, Any]:
    t0 = time.time()
    print(f"Fetching {target_bars} real 5m PAXGUSDT klines...")
    m5_bars = bt_base.fetch_paginated_5m_klines(target_bars=target_bars)
    m15_bars = bt_base.resample_bars(m5_bars, 900)
    h1_bars = bt_base.resample_bars(m5_bars, 3600)
    d1_bars = bt_base.resample_bars(m5_bars, 86400)
    print(f"Loaded {len(m5_bars)} M5, {len(m15_bars)} M15, {len(h1_bars)} H1, {len(d1_bars)} D1 genuine bars in {time.time()-t0:.1f}s.")

    closes_all = [float(b["close"]) for b in m5_bars]
    ema20_all = vwap_pb._ema_series(closes_all, 20)
    atr14_all = [1.0] * len(m5_bars)
    trs: List[float] = [0.0]
    for i in range(1, len(m5_bars)):
        h, l, pc = m5_bars[i]["high"], m5_bars[i]["low"], m5_bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        if i >= 14:
            atr14_all[i] = max(0.50, sum(trs[i - 13 : i + 1]) / 14.0)

    eng5 = LiquidityAbsorptionEngine()
    trades: List[Dict[str, Any]] = []
    abs_failed_count = 0
    active_pos = None
    m15_ptr = 0
    h1_ptr = 0
    d1_ptr = 0
    last_m15_ptr = -1
    cached_regime = None
    cached_levels = {}
    cooldown_until_idx = 0
    FRICTION_USD = 0.77  # 7.7 pips total

    start_idx = max(400, min(4200, len(m5_bars) // 7))
    for i in range(start_idx, len(m5_bars)):
        bar = m5_bars[i]
        bar_close_ts = bar["time"] + 300

        while m15_ptr < len(m15_bars) and m15_bars[m15_ptr]["close_time"] <= bar_close_ts:
            m15_ptr += 1
        while h1_ptr < len(h1_bars) and h1_bars[h1_ptr]["close_time"] <= bar_close_ts:
            h1_ptr += 1
        while d1_ptr < len(d1_bars) and d1_bars[d1_ptr]["close_time"] <= bar_close_ts:
            d1_ptr += 1

        # 1. Manage open position
        if active_pos is not None:
            upd = vwap_pb.evaluate_dynamic_exit_step(
                direction=active_pos["direction"],
                entry=active_pos["entry"],
                initial_sl=active_pos["initial_sl"],
                current_sl=active_pos["current_sl"],
                invalidation_level=0.0,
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

            if upd["closed"] or bars_held >= 72:  # max 6h reversal target window
                exit_px = upd["exit_price"] if upd["closed"] else float(bar["close"])
                exit_reason = upd["reason"] if upd["closed"] else "TIME_EXIT_6H"
                raw_usd = (exit_px - active_pos["entry"]) if active_pos["direction"] == "BUY" else (active_pos["entry"] - exit_px)
                net_pips = round((raw_usd - FRICTION_USD) * 10.0, 1)
                trades.append({
                    "entry_time": active_pos["entry_time"],
                    "exit_time": bar["time"],
                    "direction": active_pos["direction"],
                    "sr_zone": active_pos["sr_zone"],
                    "regime": active_pos["regime"],
                    "entry": active_pos["entry"],
                    "exit": round(exit_px, 2),
                    "reason": exit_reason,
                    "net_pips": net_pips,
                    "win": net_pips > 0,
                })
                active_pos = None
                cooldown_until_idx = i + 4
            continue

        if i < cooldown_until_idx or h1_ptr < 60 or m15_ptr < 60:
            continue

        # 2. Cache Engine 1 Regime & Engine 4 Genuine UTC Structural Levels per M15 bar (10x faster, zero look-ahead)
        if m15_ptr != last_m15_ptr or cached_regime is None:
            h1_slice = h1_bars[max(0, h1_ptr - 220) : h1_ptr]
            m15_slice = m15_bars[max(0, m15_ptr - 180) : m15_ptr]
            d1_slice = d1_bars[max(0, d1_ptr - 16) : d1_ptr]
            m5_slice_reg = m5_bars[max(0, i - 100) : i + 1]
            cached_regime = regime_engine.classify_market_regime(
                h1_closed=h1_slice,
                m15_closed=m15_slice[-120:],
                m5_closed=m5_slice_reg,
                live_price=bar["close"],
                spread=0.50,
                live_vwap=0.0,
                news_shield={"is_blocked": False},
                bookmap_intel={},
                utc_ts=float(bar_close_ts),
                is_backtest=True,
            )
            cached_levels = bo_engine.extract_structural_levels(
                m15_closed=m15_slice,
                h1_closed=h1_slice[-168:],
                d1_closed=d1_slice,
                now_ts=float(bar_close_ts),
            )
            last_m15_ptr = m15_ptr

        if cached_regime.get("regime_code") in ("NEWS_EVENT", "LOW_LIQUIDITY"):
            continue

        # 3. Evaluate Engine 5 Liquidity Absorption Reversal strictly on closed bars <= i
        m5_win = m5_bars[max(0, i - 30) : i + 1]
        res = eng5.evaluate(
            m5_closed=m5_win,
            live_price=bar["close"],
            bookmap_intel={},
            footprint_intel={},
            ofi_state={},
            regime_state=cached_regime,
            structural_levels=cached_levels,
            snr_zones=[],
            vwap_info={},
            is_backtest=True,
            now_ts=float(bar_close_ts),
        )
        if res["stage"] == "ABSORPTION_FAILED":
            abs_failed_count += 1

        if res["signal"] in ("BUY", "SELL"):
            active_pos = {
                "entry_idx": i,
                "entry_time": bar["time"],
                "direction": res["signal"],
                "sr_zone": res["sr_zone_name"],
                "regime": cached_regime.get("regime", "UNKNOWN"),
                "entry": res["entry"],
                "initial_sl": res["sl"],
                "current_sl": res["sl"],
                "be_active": False,
                "trail_active": False,
            }

    total = len(trades)
    wins = [t for t in trades if t["win"]]
    losses = [t for t in trades if not t["win"]]
    gross_win = sum(t["net_pips"] for t in wins)
    gross_loss = abs(sum(t["net_pips"] for t in losses))
    net_total = round(sum(t["net_pips"] for t in trades), 1)
    win_rate = round((len(wins) / total) * 100.0, 2) if total > 0 else 0.0
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)

    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    for t in trades:
        eq += t["net_pips"]
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)

    by_regime: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        rg = t["regime"]
        if rg not in by_regime:
            by_regime[rg] = {"count": 0, "wins": 0, "net_pips": 0.0}
        by_regime[rg]["count"] += 1
        by_regime[rg]["wins"] += 1 if t["win"] else 0
        by_regime[rg]["net_pips"] = round(by_regime[rg]["net_pips"] + t["net_pips"], 1)

    by_sr: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        sk = t["sr_zone"]
        if sk not in by_sr:
            by_sr[sk] = {"count": 0, "wins": 0, "net_pips": 0.0}
        by_sr[sk]["count"] += 1
        by_sr[sk]["wins"] += 1 if t["win"] else 0
        by_sr[sk]["net_pips"] = round(by_sr[sk]["net_pips"] + t["net_pips"], 1)

    summary = {
        "engine": "ENGINE 5 — LIQUIDITY ABSORPTION REVERSAL",
        "bars_tested_m5": len(m5_bars),
        "friction_pips": 7.7,
        "absorption_failures_filtered": abs_failed_count,
        "total_trades": total,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": win_rate,
        "profit_factor": pf,
        "net_pips": net_total,
        "gross_before_friction_pips": round(net_total + total * 7.7, 1),
        "expectancy_pips": round(net_total / total, 2) if total > 0 else 0.0,
        "max_drawdown_pips": round(max_dd, 1),
        "avg_win_pips": round(gross_win / len(wins), 1) if wins else 0.0,
        "avg_loss_pips": round(gross_loss / len(losses), 1) if losses else 0.0,
        "by_regime": by_regime,
        "by_sr_zone": by_sr,
        "elapsed_sec": round(time.time() - t0, 1),
    }

    out_path = Path(__file__).parent / "backtest_engine5_absorption_report.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n=== ENGINE 5 LIQUIDITY ABSORPTION BACKTEST REPORT ===")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_liquidity_absorption_backtest(target_bars=55000)
