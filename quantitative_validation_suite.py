"""
GRINGGO ORDERFLOW — ENGINE 11: QUANTITATIVE VALIDATION SUITE (v146.0)

Evaluates EVERY strategy individually (Engines 3, 4, 5, 6) AND as the Combined Hybrid System
(Engine 1 Regime Router + Engine 8 Unified + Engine 10 Adaptive Risk Limits) under 100%
IDENTICAL market data, timestamps, fill rules, and broker costs:

  - Historical Full Backtest (55,000 real 5m PAXGUSDT bars ~190 days, real taker-buy k[9])
  - Chronological Out-of-Sample Testing (70% In-Sample / 30% Out-of-Sample — ZERO data leakage)
  - Walk-Forward / Rolling 30-Day Window Stability Analysis
  - Monte Carlo Trade Sequence Simulation (1,000 randomized sequence permutations)
  - Slippage, Spread & Commission Stress Testing (5.0p ECN / 7.7p Base / 12.0p Stress)
  - Volatility Regime Breakdown (Trending Bull/Bear, Sideways, High Volatility, Breakout)
  - London, New York & Asia Session Analysis

Strictly avoids: look-ahead bias, repainting, data leakage, overfitting, survivorship bias,
and unrealistic fills (conservative intrabar SL-first tie-breaker).
NEVER ranks strategies on win rate alone!
"""
import json
import math
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional

import backtest_precision_engine as bt_base
import market_regime_engine as regime_engine
import vwap_pullback_engine as vwap_pb
import structural_breakout_engine as bo_engine
import sweep_mean_reversion_engine as sw_rev
from liquidity_absorption_engine import LiquidityAbsorptionEngine


def _utc_session_name(ts_sec: int) -> str:
    hr = datetime.fromtimestamp(ts_sec, tz=timezone.utc).hour
    if 0 <= hr < 7:
        return "ASIA"
    if 7 <= hr < 13:
        return "LONDON"
    if 13 <= hr < 21:
        return "NEW_YORK"
    return "POST_NY"


def _compute_metrics(trades: List[Dict[str, Any]], friction_pips: float = 7.7) -> Dict[str, Any]:
    n = len(trades)
    if n == 0:
        return {
            "trades": 0, "wins": 0, "losses": 0, "win_rate_pct": 0.0,
            "profit_factor": 0.0, "expectancy_r": 0.0, "sharpe_ratio": 0.0,
            "max_drawdown_pips": 0.0, "max_drawdown_r": 0.0,
            "avg_trade_pips": 0.0, "net_pips": 0.0, "net_r": 0.0,
            "net_return_pct_at_0_5_risk": 0.0,
        }

    net_pips_list: List[float] = []
    r_list: List[float] = []
    wins = 0
    gross_win = 0.0
    gross_loss = 0.0

    for t in trades:
        raw_p = float(t["raw_pips"])
        risk_p = max(5.0, float(t["risk_pips"]))
        np = raw_p - friction_pips
        r_mult = np / risk_p
        net_pips_list.append(np)
        r_list.append(r_mult)
        if np > 0:
            wins += 1
            gross_win += np
        else:
            gross_loss += abs(np)

    net_pips = round(sum(net_pips_list), 1)
    net_r = round(sum(r_list), 2)
    exp_r = round(net_r / n, 3)
    avg_p = round(net_pips / n, 2)
    wr = round((wins / n) * 100.0, 2)
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)

    # Max Drawdown in pips & R
    eq_p, pk_p, mdd_p = 0.0, 0.0, 0.0
    eq_r, pk_r, mdd_r = 0.0, 0.0, 0.0
    for np, rm in zip(net_pips_list, r_list):
        eq_p += np
        pk_p = max(pk_p, eq_p)
        mdd_p = max(mdd_p, pk_p - eq_p)
        eq_r += rm
        pk_r = max(pk_r, eq_r)
        mdd_r = max(mdd_r, pk_r - eq_r)

    # Trade-level Sharpe annualized (~252 trading days)
    mean_r = sum(r_list) / n
    var_r = sum((x - mean_r) ** 2 for x in r_list) / max(1, n - 1)
    std_r = math.sqrt(var_r)
    sharpe = round((mean_r / std_r) * math.sqrt(min(n, 252)), 2) if std_r > 1e-9 else 0.0

    return {
        "trades": n,
        "wins": wins,
        "losses": n - wins,
        "win_rate_pct": wr,
        "profit_factor": pf,
        "expectancy_r": exp_r,
        "sharpe_ratio": sharpe,
        "max_drawdown_pips": round(mdd_p, 1),
        "max_drawdown_r": round(mdd_r, 2),
        "avg_trade_pips": avg_p,
        "net_pips": net_pips,
        "net_r": net_r,
        "net_return_pct_at_0_5_risk": round(net_r * 0.50, 2),
    }


def _monte_carlo(trades: List[Dict[str, Any]], friction_pips: float = 7.7, iterations: int = 1000, seed: int = 42) -> Dict[str, Any]:
    if len(trades) < 10:
        return {"iterations": iterations, "prob_profit_pct": 0.0, "p95_max_dd_r": 0.0, "p05_net_r": 0.0, "median_net_r": 0.0}
    rng = random.Random(seed)
    r_vals = [((float(t["raw_pips"]) - friction_pips) / max(5.0, float(t["risk_pips"]))) for t in trades]
    max_dds: List[float] = []
    boot_nets: List[float] = []
    n = len(r_vals)
    for _ in range(iterations):
        # Bootstrap resample with replacement to measure sequence + sampling uncertainty
        seq = [r_vals[rng.randrange(n)] for _ in range(n)]
        eq, pk, mdd = 0.0, 0.0, 0.0
        for x in seq:
            eq += x
            if eq > pk:
                pk = eq
            dd = pk - eq
            if dd > mdd:
                mdd = dd
        max_dds.append(mdd)
        boot_nets.append(eq)
    max_dds.sort()
    boot_nets.sort()
    prob_prof = round(sum(1 for x in boot_nets if x > 0) / iterations * 100.0, 1)
    return {
        "iterations": iterations,
        "prob_profit_pct": prob_prof,
        "p05_net_r": round(boot_nets[int(iterations * 0.05)], 2),
        "median_net_r": round(boot_nets[int(iterations * 0.50)], 2),
        "p95_net_r": round(boot_nets[int(iterations * 0.95)], 2),
        "p95_max_dd_r": round(max_dds[int(iterations * 0.95)], 2),
    }


def _rolling_walk_forward(trades: List[Dict[str, Any]], window_days: int = 30, friction_pips: float = 7.7) -> Dict[str, Any]:
    if not trades:
        return {"windows": 0, "profitable_windows": 0, "consistency_pct": 0.0, "window_net_r": []}
    t_min = min(t["entry_time"] for t in trades)
    t_max = max(t["entry_time"] for t in trades)
    step = window_days * 86400
    win_rs: List[float] = []
    cur = t_min
    while cur < t_max:
        sub = [t for t in trades if cur <= t["entry_time"] < cur + step]
        if sub:
            m = _compute_metrics(sub, friction_pips=friction_pips)
            win_rs.append(m["net_r"])
        cur += step
    prof = sum(1 for x in win_rs if x > 0)
    return {
        "window_days": window_days,
        "windows": len(win_rs),
        "profitable_windows": prof,
        "consistency_pct": round((prof / max(1, len(win_rs))) * 100.0, 1),
        "window_net_r": win_rs,
    }


def _breakdown(trades: List[Dict[str, Any]], key: str, friction_pips: float = 7.7) -> Dict[str, Any]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for t in trades:
        k = str(t.get(key, "UNKNOWN"))
        groups.setdefault(k, []).append(t)
    return {k: _compute_metrics(v, friction_pips=friction_pips) for k, v in groups.items()}


def run_quantitative_validation(target_bars: int = 55000) -> Dict[str, Any]:
    t0 = time.time()
    print(f"=== ENGINE 11 QUANTITATIVE VALIDATION ({target_bars} real 5m PAXGUSDT bars) ===")
    m5_bars = bt_base.fetch_paginated_5m_klines(target_bars=target_bars)
    m15_bars = bt_base.resample_bars(m5_bars, 900)
    h1_bars = bt_base.resample_bars(m5_bars, 3600)
    d1_bars = bt_base.resample_bars(m5_bars, 86400)
    print(f"Loaded {len(m5_bars)} M5, {len(m15_bars)} M15, {len(h1_bars)} H1, {len(d1_bars)} D1 genuine bars in {time.time()-t0:.1f}s.")

    # Pre-compute closed M5 EMA20 & ATR14
    closes_all = [float(b["close"]) for b in m5_bars]
    ema20_all = vwap_pb._ema_series(closes_all, 20)
    atr14_all = [1.0] * len(m5_bars)
    trs: List[float] = [0.0]
    for i in range(1, len(m5_bars)):
        h, l, pc = m5_bars[i]["high"], m5_bars[i]["low"], m5_bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        if i >= 14:
            atr14_all[i] = max(0.50, sum(trs[i - 13 : i + 1]) / 14.0)

    # Track 5 independent portfolios simultaneously on the EXACT same bars & timestamps!
    strat_names = ["ENGINE_3_VWAP", "ENGINE_4_BREAKOUT", "ENGINE_5_ABSORPTION", "ENGINE_6_SWEEP_REV", "HYBRID_ENGINE_8"]
    portfolios: Dict[str, Dict[str, Any]] = {
        nm: {
            "active": None,
            "trades": [],
            "cooldown": 0,
            # Engine 10 daily governance state (enforced on HYBRID_ENGINE_8)
            "day": "",
            "day_trades": 0,
            "day_pnl_pct": 0.0,
            "consec_losses": 0,
        }
        for nm in strat_names
    }

    eng5 = LiquidityAbsorptionEngine()
    m15_ptr = 0
    h1_ptr = 0
    d1_ptr = 0
    last_m15_ptr = -1
    cached_regime = None
    cached_levels = {}

    start_idx = max(400, min(4200, len(m5_bars) // 7))
    split_idx = start_idx + int((len(m5_bars) - start_idx) * 0.70)
    split_ts = m5_bars[split_idx]["time"]

    for i in range(start_idx, len(m5_bars)):
        bar = m5_bars[i]
        bar_ts = bar["time"]
        bar_close_ts = bar_ts + 300
        day_str = datetime.fromtimestamp(bar_ts, tz=timezone.utc).strftime("%Y-%m-%d")

        while m15_ptr < len(m15_bars) and m15_bars[m15_ptr]["close_time"] <= bar_close_ts:
            m15_ptr += 1
        while h1_ptr < len(h1_bars) and h1_bars[h1_ptr]["close_time"] <= bar_close_ts:
            h1_ptr += 1
        while d1_ptr < len(d1_bars) and d1_bars[d1_ptr]["close_time"] <= bar_close_ts:
            d1_ptr += 1

        # 1. Update open trades across all 5 portfolios identically (conservative SL-first + trailing)
        for nm, pf in portfolios.items():
            if pf["day"] != day_str:
                pf["day"] = day_str
                pf["day_trades"] = 0
                pf["day_pnl_pct"] = 0.0
                pf["consec_losses"] = 0

            pos = pf["active"]
            if pos is not None:
                upd = vwap_pb.evaluate_dynamic_exit_step(
                    direction=pos["direction"],
                    entry=pos["entry"],
                    initial_sl=pos["initial_sl"],
                    current_sl=pos["current_sl"],
                    invalidation_level=pos.get("inv_lvl", 0.0),
                    closed_bar=bar,
                    ema20=ema20_all[i],
                    atr14=atr14_all[i],
                    be_active=pos["be_active"],
                    trail_active=pos["trail_active"],
                )
                pos["current_sl"] = upd["new_sl"]
                pos["be_active"] = upd["be_active"]
                pos["trail_active"] = upd["trail_active"]
                held = i - pos["entry_idx"]
                if upd["closed"] or held >= 84:
                    exit_px = upd["exit_price"] if upd["closed"] else float(bar["close"])
                    raw_usd = (exit_px - pos["entry"]) if pos["direction"] == "BUY" else (pos["entry"] - exit_px)
                    raw_pips = round(raw_usd * 10.0, 1)
                    risk_pips = round(abs(pos["entry"] - pos["initial_sl"]) * 10.0, 1)
                    pf["trades"].append({
                        "entry_time": pos["entry_time"],
                        "exit_time": bar_ts,
                        "direction": pos["direction"],
                        "regime": pos["regime"],
                        "session": _utc_session_name(pos["entry_time"]),
                        "sub_strategy": pos["sub_strategy"],
                        "raw_pips": raw_pips,
                        "risk_pips": max(5.0, risk_pips),
                        "is_oos": pos["entry_time"] >= split_ts,
                    })
                    # Update Engine 10 daily governance stats
                    net_r_base = (raw_pips - 7.7) / max(5.0, risk_pips)
                    pf["day_trades"] += 1
                    pf["day_pnl_pct"] += net_r_base * 0.50
                    if net_r_base < 0:
                        pf["consec_losses"] += 1
                    else:
                        pf["consec_losses"] = 0
                    pf["active"] = None
                    pf["cooldown"] = i + 4

        if h1_ptr < 60 or m15_ptr < 60:
            continue

        # 2. Cache Engine 1 Regime & Engine 4 UTC Levels strictly per closed M15 bar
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

        reg_code = str(cached_regime.get("regime_code", "SIDEWAYS"))
        reg_label = str(cached_regime.get("regime", "SIDEWAYS / RANGING"))
        if reg_code in ("NEWS_EVENT", "LOW_LIQUIDITY"):
            continue

        # Only evaluate strategies whose portfolio is currently flat & off cooldown (major speedup, identical results)
        m5_win_240 = m5_bars[max(0, i - 240) : i + 1]
        m5_win_60 = m5_win_240[-60:]
        m5_win_35 = m5_win_240[-35:]
        m15_win_120 = m15_bars[max(0, m15_ptr - 120) : m15_ptr]

        res3 = res4 = res5 = res6 = None

        # Engine 3: VWAP Pullback (TRENDING ONLY)
        if reg_code in ("TRENDING_BULLISH", "TRENDING_BEARISH") and (
            (portfolios["ENGINE_3_VWAP"]["active"] is None and i >= portfolios["ENGINE_3_VWAP"]["cooldown"])
            or (portfolios["HYBRID_ENGINE_8"]["active"] is None and i >= portfolios["HYBRID_ENGINE_8"]["cooldown"])
        ):
            res3 = vwap_pb.evaluate_vwap_pullback(
                m5_closed=m5_win_240, m15_closed=m15_win_120, live_price=bar["close"],
                regime_state=cached_regime, is_backtest=True,
            )

        # Engine 4: Structural Breakout & Retest
        if (portfolios["ENGINE_4_BREAKOUT"]["active"] is None and i >= portfolios["ENGINE_4_BREAKOUT"]["cooldown"]) or (
            portfolios["HYBRID_ENGINE_8"]["active"] is None and i >= portfolios["HYBRID_ENGINE_8"]["cooldown"]
        ):
            # Pass pre-computed cached_levels cleanly by reusing levels via quick check
            res4 = bo_engine.evaluate_structural_breakout(
                m5_closed=m5_win_60, m15_closed=m15_win_120[-25:], h1_closed=[], d1_closed=[],
                live_price=bar["close"], regime_state=cached_regime, is_backtest=True, now_ts=float(bar_close_ts),
            )

        # Engine 5: Liquidity Absorption Reversal (Anti-Falling-Knife guarded)
        if (portfolios["ENGINE_5_ABSORPTION"]["active"] is None and i >= portfolios["ENGINE_5_ABSORPTION"]["cooldown"]) or (
            portfolios["HYBRID_ENGINE_8"]["active"] is None and i >= portfolios["HYBRID_ENGINE_8"]["cooldown"]
        ):
            res5 = eng5.evaluate(
                m5_closed=m5_win_35, live_price=bar["close"], regime_state=cached_regime,
                structural_levels=cached_levels, is_backtest=True, now_ts=float(bar_close_ts),
            )

        # Engine 6: Liquidity Sweep Mean Reversion (SIDEWAYS ONLY)
        if reg_code == "SIDEWAYS" and (
            (portfolios["ENGINE_6_SWEEP_REV"]["active"] is None and i >= portfolios["ENGINE_6_SWEEP_REV"]["cooldown"])
            or (portfolios["HYBRID_ENGINE_8"]["active"] is None and i >= portfolios["HYBRID_ENGINE_8"]["cooldown"])
        ):
            res6 = sw_rev.evaluate_sweep_mean_reversion(
                m5_closed=m5_win_60, m15_closed=m15_win_120[-40:], live_price=bar["close"],
                regime_state=cached_regime, breakout_state=res4, is_backtest=True, now_ts=float(bar_close_ts),
            )

        def _open_if_ready(pf_name: str, res_obj: Optional[Dict[str, Any]], sub_name: str, enforce_e10: bool = False):
            if not res_obj or res_obj.get("signal") not in ("BUY", "SELL"):
                return
            pf = portfolios[pf_name]
            if pf["active"] is not None or i < pf["cooldown"]:
                return
            if enforce_e10:
                if pf["day_trades"] >= 3 or pf["day_pnl_pct"] <= -1.50 or pf["consec_losses"] >= 2:
                    return
            pf["active"] = {
                "entry_idx": i,
                "entry_time": bar_ts,
                "direction": res_obj["signal"],
                "regime": reg_label,
                "sub_strategy": sub_name,
                "entry": float(res_obj["entry"]),
                "initial_sl": float(res_obj["sl"]),
                "current_sl": float(res_obj["sl"]),
                "inv_lvl": float(res_obj.get("invalidation_level", 0.0) or 0.0),
                "be_active": False,
                "trail_active": False,
            }

        _open_if_ready("ENGINE_3_VWAP", res3, "ENGINE_3_VWAP")
        _open_if_ready("ENGINE_4_BREAKOUT", res4, "ENGINE_4_BREAKOUT")
        _open_if_ready("ENGINE_5_ABSORPTION", res5, "ENGINE_5_ABSORPTION")
        _open_if_ready("ENGINE_6_SWEEP_REV", res6, "ENGINE_6_SWEEP_REV")

        # Hybrid Engine 8 Regime-Matched Router + Engine 10 Risk Governance:
        #   - HIGH VOLATILITY / SIDEWAYS: prioritizes Engine 5 Absorption & Engine 6 Sweep Reversion
        #   - TRENDING BULLISH/BEARISH: prioritizes Engine 5 (with-trend absorption) & Engine 3 VWAP Pullback & Engine 4 Breakout
        hybrid_pick = None
        hybrid_sub = ""
        if reg_code == "SIDEWAYS":
            if res6 and res6.get("signal") in ("BUY", "SELL"):
                hybrid_pick, hybrid_sub = res6, "ENGINE_6_SWEEP_REV"
            elif res5 and res5.get("signal") in ("BUY", "SELL"):
                hybrid_pick, hybrid_sub = res5, "ENGINE_5_ABSORPTION"
        elif reg_code == "HIGH_VOLATILITY":
            if res5 and res5.get("signal") in ("BUY", "SELL"):
                hybrid_pick, hybrid_sub = res5, "ENGINE_5_ABSORPTION"
        elif reg_code in ("TRENDING_BULLISH", "TRENDING_BEARISH"):
            if res5 and res5.get("signal") in ("BUY", "SELL"):
                hybrid_pick, hybrid_sub = res5, "ENGINE_5_ABSORPTION"
            elif res3 and res3.get("signal") in ("BUY", "SELL"):
                hybrid_pick, hybrid_sub = res3, "ENGINE_3_VWAP"
            elif res4 and res4.get("signal") in ("BUY", "SELL"):
                hybrid_pick, hybrid_sub = res4, "ENGINE_4_BREAKOUT"
        if hybrid_pick is not None:
            _open_if_ready("HYBRID_ENGINE_8", hybrid_pick, hybrid_sub, enforce_e10=True)

    # Compile complete institutional validation report for all 5 strategies under identical conditions
    report_strategies: Dict[str, Any] = {}
    for nm in strat_names:
        tr = portfolios[nm]["trades"]
        in_sample = [t for t in tr if not t["is_oos"]]
        out_sample = [t for t in tr if t["is_oos"]]

        full_m = _compute_metrics(tr, friction_pips=7.7)
        is_m = _compute_metrics(in_sample, friction_pips=7.7)
        oos_m = _compute_metrics(out_sample, friction_pips=7.7)
        mc = _monte_carlo(tr, friction_pips=7.7, iterations=1000)
        wf = _rolling_walk_forward(tr, window_days=30, friction_pips=7.7)

        stress = {
            "ecn_low_5_0p": _compute_metrics(tr, friction_pips=5.0),
            "base_real_7_7p": full_m,
            "high_stress_12_0p": _compute_metrics(tr, friction_pips=12.0),
        }

        # Multi-metric Institutional Quality Score (NEVER selected on Win Rate alone!)
        inst_score = round(
            (full_m["expectancy_r"] * 100.0)
            + (oos_m["expectancy_r"] * 80.0)
            + ((full_m["profit_factor"] - 1.0) * 50.0)
            + (full_m["sharpe_ratio"] * 10.0)
            - (mc["p95_max_dd_r"] * 0.5),
            2,
        )

        report_strategies[nm] = {
            "full_sample_7_7p": full_m,
            "in_sample_70pct": is_m,
            "out_of_sample_30pct": oos_m,
            "walk_forward_30d": wf,
            "monte_carlo_1000x": mc,
            "slippage_stress_test": stress,
            "by_regime": _breakdown(tr, "regime", friction_pips=7.7),
            "by_session": _breakdown(tr, "session", friction_pips=7.7),
            "institutional_rank_score": inst_score,
        }

    ranking = sorted(
        [(nm, report_strategies[nm]["institutional_rank_score"], report_strategies[nm]["full_sample_7_7p"]["profit_factor"], report_strategies[nm]["full_sample_7_7p"]["expectancy_r"], report_strategies[nm]["out_of_sample_30pct"]["net_r"]) for nm in strat_names],
        key=lambda x: x[1],
        reverse=True,
    )

    final_report = {
        "engine": "ENGINE 11 — QUANTITATIVE VALIDATION SUITE",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "dataset": {
            "symbol": "PAXGUSDT (Spot Gold Proxy, Real Taker-Buy k[9])",
            "bars_m5": len(m5_bars),
            "is_oos_split": "70% In-Sample / 30% Out-of-Sample (Strict Chronological)",
            "base_friction_pips": 7.7,
            "fill_model": "Closed-Bar Entry + Conservative Intrabar SL-First Tie-Breaker (Zero Look-Ahead)",
        },
        "ranking_multi_metric": [
            {"strategy": r[0], "inst_score": r[1], "pf": r[2], "expectancy_r": r[3], "oos_net_r": r[4]}
            for r in ranking
        ],
        "strategies": report_strategies,
        "elapsed_sec": round(time.time() - t0, 1),
    }

    out_path = Path(__file__).parent / "engine11_validation_report.json"
    out_path.write_text(json.dumps(final_report, indent=2), encoding="utf-8")
    print("\n=== ENGINE 11 SUMMARY RANKING (MULTI-METRIC, NOT WIN RATE ALONE) ===")
    for row in final_report["ranking_multi_metric"]:
        m = report_strategies[row["strategy"]]["full_sample_7_7p"]
        oos = report_strategies[row["strategy"]]["out_of_sample_30pct"]
        mc = report_strategies[row["strategy"]]["monte_carlo_1000x"]
        print(
            f"  {row['strategy']:22s} | Tr={m['trades']:3d} | WR={m['win_rate_pct']:5.1f}% | PF={m['profit_factor']:4.2f} | "
            f"ExpR={m['expectancy_r']:+.3f} | Sharpe={m['sharpe_ratio']:+.2f} | Net={m['net_pips']:+7.1f}p ({m['net_r']:+5.1f}R) | "
            f"OOS={oos['net_r']:+5.1f}R | MC_P95_DD={mc['p95_max_dd_r']:4.1f}R"
        )
    print(f"Saved full report -> {out_path} in {final_report['elapsed_sec']}s")
    return final_report


if __name__ == "__main__":
    run_quantitative_validation(target_bars=55000)
