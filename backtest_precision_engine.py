"""
GRINGGO ORDERFLOW — Phase 8 Historical Backtest Engine (Minimum 300+ Real Trades)
- 100% Real Historical Gold Market Data (Binance PAXGUSDT paginated 5m klines with real taker-buy volume k[9]).
- Strictly ZERO repainting & ZERO look-ahead bias: decision at bar `i` sees ONLY bars <= i
  and ONLY H1/M15 candles whose close timestamp <= bar `i` close timestamp.
- Realistic execution friction: Spread $0.50 (5.0p) + Slippage $0.20 (2.0p) + Commission $0.07 (0.7p) = 7.7p total.
- Conservative tie-breaker: if a single bar's high/low touches both SL and TP, SL is assumed hit first.
"""
import json
import time
import urllib.request
from pathlib import Path
from typing import List, Dict, Any
import sniper_precision_engine as sp_engine
import market_regime_engine as regime_engine


def fetch_paginated_5m_klines(target_bars: int = 36000) -> List[Dict[str, Any]]:
    """Fetch `target_bars` continuous real 5m PAXGUSDT klines (~125 days) via backward pagination."""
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
                url = f"{b_url}?symbol=PAXGUSDT&interval=5m&limit=1000&endTime={end_ms}"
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

    # Deduplicate and sort ascending by open timestamp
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


def resample_bars(m5_bars: List[Dict[str, Any]], period_sec: int) -> List[Dict[str, Any]]:
    """Aggregate closed 5m bars into exact closed M15 or H1 bars with real taker-buy delta."""
    out: List[Dict[str, Any]] = []
    cur = None
    cur_bucket = -1
    for b in m5_bars:
        bkt = (b["time"] // period_sec) * period_sec
        if bkt != cur_bucket:
            if cur is not None:
                out.append(cur)
            cur_bucket = bkt
            cur = {
                "time": bkt,
                "close_time": bkt + period_sec,
                "open": b["open"],
                "high": b["high"],
                "low": b["low"],
                "close": b["close"],
                "volume": b["volume"],
                "buy_vol": b["buy_vol"],
                "sell_vol": b["sell_vol"],
                "delta": b["delta"],
                "real_delta": True,
            }
        else:
            cur["high"] = max(cur["high"], b["high"])
            cur["low"] = min(cur["low"], b["low"])
            cur["close"] = b["close"]
            cur["volume"] = round(cur["volume"] + b["volume"], 2)
            cur["buy_vol"] = round(cur["buy_vol"] + b["buy_vol"], 2)
            cur["sell_vol"] = round(cur["sell_vol"] + b["sell_vol"], 2)
            cur["delta"] = round(cur["buy_vol"] - cur["sell_vol"], 2)
    if cur is not None:
        out.append(cur)
    return out


def run_backtest(target_bars: int = 42000) -> Dict[str, Any]:
    print(f"[Phase 8 Backtest] Fetching {target_bars} real 5m gold klines (~{target_bars*5//1440} days)...")
    t0 = time.perf_counter()
    m5_bars = fetch_paginated_5m_klines(target_bars=target_bars)
    m15_bars = resample_bars(m5_bars, 900)
    h1_bars = resample_bars(m5_bars, 3600)
    print(f"[Phase 8 Backtest] Loaded M5={len(m5_bars)}, M15={len(m15_bars)}, H1={len(h1_bars)} in {time.perf_counter()-t0:.1f}s")

    # Execution friction (XAUUSD realistic retail/institutional broker)
    SPREAD_USD = 0.50       # 5.0 pips
    SLIPPAGE_USD = 0.20     # 2.0 pips
    COMMISSION_USD = 0.07   # 0.7 pips ($7/lot)
    TOTAL_FRICTION_PIPS = round((SPREAD_USD + SLIPPAGE_USD + COMMISSION_USD) * 10.0, 2)

    trades: List[Dict[str, Any]] = []
    h1_ptr = 0
    m15_ptr = 0
    in_trade_until_idx = -1
    rr_violations = 0
    side_violations = 0
    lookahead_checks_passed = 0

    # Walk forward bar by bar strictly on closed candles (starts after 200 H1 bars warmup)
    start_idx = 2500
    cached_reg_m15_ptr = -1
    cached_reg_obj = None
    for i in range(start_idx, len(m5_bars) - 24):
        if i <= in_trade_until_idx:
            continue

        bar_close_ts = m5_bars[i]["time"] + 300

        # Advance H1 & M15 pointers ONLY to bars whose close_time <= current M5 bar close_time (ZERO look-ahead!)
        while h1_ptr < len(h1_bars) and h1_bars[h1_ptr]["close_time"] <= bar_close_ts:
            h1_ptr += 1
        while m15_ptr < len(m15_bars) and m15_bars[m15_ptr]["close_time"] <= bar_close_ts:
            m15_ptr += 1

        if h1_ptr < 205 or m15_ptr < 65:
            continue

        h1_win = h1_bars[h1_ptr - 205:h1_ptr]
        m15_win = m15_bars[m15_ptr - 65:m15_ptr]
        m5_win = m5_bars[i - 54:i + 1]

        # Sanity assert zero look-ahead
        if h1_win[-1]["close_time"] <= bar_close_ts and m15_win[-1]["close_time"] <= bar_close_ts:
            lookahead_checks_passed += 1

        # Build authentic bar-level Footprint & Bookmap proxy from closed real taker-buy klines
        cur_m5 = m5_win[-1]
        prev_m5 = m5_win[-2]
        d_now = float(cur_m5["delta"])
        d_prev = float(prev_m5["delta"])
        cvd_5 = sum(float(x["delta"]) for x in m5_win[-5:])
        fp_bt = {
            "state": "POSITIVE DELTA" if (d_now + d_prev * 0.5) > 0.3 else ("NEGATIVE DELTA" if (d_now + d_prev * 0.5) < -0.3 else "NEUTRAL DELTA"),
            "delta": d_now,
            "cvd_trend": "RISING" if cvd_5 > 0.5 else ("FALLING" if cvd_5 < -0.5 else "FLAT"),
            "absorption": (
                "BUY_ABSORPTION" if (d_prev < -1.0 and prev_m5["close"] >= prev_m5["open"])
                else ("SELL_ABSORPTION" if (d_prev > 1.0 and prev_m5["close"] <= prev_m5["open"]) else "NONE")
            ),
            "delta_divergence": "NONE",
            "stacked_buy": 1 if (d_now > 0 and cur_m5["buy_vol"] > cur_m5["sell_vol"] * 1.65) else 0,
            "stacked_sell": 1 if (d_now < 0 and cur_m5["sell_vol"] > cur_m5["buy_vol"] * 1.65) else 0,
            "diag_buy_imbalances": 2 if cur_m5["buy_vol"] > cur_m5["sell_vol"] * 1.5 else 0,
            "diag_sell_imbalances": 2 if cur_m5["sell_vol"] > cur_m5["buy_vol"] * 1.5 else 0,
            "data_real": True,
        }
        # Historical orderbook proxy: absorption/initiation inferred strictly from closed bar delta vs price outcome
        rng_p = max(0.05, prev_m5["high"] - prev_m5["low"])
        bm_state = "NONE"
        bm_bias = "NEUTRAL"
        dom_p = "BALANCED"
        if d_prev < -0.8 and prev_m5["close"] > prev_m5["open"] and (prev_m5["open"] - prev_m5["low"]) / rng_p >= 0.25:
            bm_state, bm_bias, dom_p = "BUY ABSORPTION", "BULLISH", "BID PRESSURE"
        elif d_prev > 0.8 and prev_m5["close"] < prev_m5["open"] and (prev_m5["high"] - prev_m5["open"]) / rng_p >= 0.25:
            bm_state, bm_bias, dom_p = "SELL ABSORPTION", "BEARISH", "ASK PRESSURE"
        elif d_now > 1.0 and cur_m5["close"] > cur_m5["open"]:
            bm_state, bm_bias, dom_p = "BUY INITIATION", "BULLISH", "BID PRESSURE"
        elif d_now < -1.0 and cur_m5["close"] < cur_m5["open"]:
            bm_state, bm_bias, dom_p = "SELL INITIATION", "BEARISH", "ASK PRESSURE"

        bm_bt = {"state": bm_state, "bias": bm_bias, "dom_pressure": dom_p, "data_real": True, "l2_age_s": 0.0, "trades_age_s": 0.0}

        if m15_ptr != cached_reg_m15_ptr:
            cached_reg_m15_ptr = m15_ptr
            cached_reg_obj = regime_engine.classify_market_regime(
                h1_closed=h1_win,
                m15_closed=m15_win,
                m5_closed=m5_win,
                live_price=cur_m5["close"],
                spread=SPREAD_USD,
                live_vwap=0.0,
                news_shield={"is_blocked": False},
                bookmap_intel=bm_bt,
                utc_ts=bar_close_ts,
                is_backtest=True,
            )

        res = sp_engine.evaluate_precision_setup(
            h1_closed=h1_win,
            m15_closed=m15_win,
            m5_closed=m5_win,
            m1_closed=[],
            bookmap_intel=bm_bt,
            footprint_intel=fp_bt,
            live_price=cur_m5["close"],
            spread=SPREAD_USD,
            live_vwap=0.0,
            news_shield={"is_blocked": False},
            basis_drift=0.0,
            is_backtest=True,
            market_regime=cached_reg_obj,
            utc_ts=bar_close_ts,
        )

        sig = res["signal"]
        grade = res["grade"]
        if sig not in ("BUY", "SELL") or grade not in ("A+", "A"):
            continue

        # v140.1 Pullback Limit Fill Simulation (Zero Look-Ahead!):
        # Wait up to 6 subsequent M5 bars (30m) for price to pull back into the institutional entry_target (FVG/OB retest)
        # without first invalidating SL! If not filled within 30m, cancel order cleanly (never chase!).
        is_buy = (sig == "BUY")
        limit_entry = float(res["entry"])
        sl = float(res["stop_loss"])
        sl_dist = abs(limit_entry - sl)
        tp1 = float(res["tp1"])
        tp2 = float(res["tp2"])

        if (is_buy and not (sl < limit_entry < tp2)) or ((not is_buy) and not (tp2 < limit_entry < sl)):
            side_violations += 1
            continue
        if abs(tp2 - limit_entry) / max(0.01, sl_dist) < 1.99:
            rr_violations += 1
            continue

        fill_idx = -1
        fill_price = limit_entry
        for k in range(i + 1, min(len(m5_bars) - 2, i + 7)):
            kb = m5_bars[k]
            kh, kl, ko = float(kb["high"]), float(kb["low"]), float(kb["open"])
            if is_buy:
                if kl <= sl:
                    break  # Invalidated before clean fill
                if ko <= limit_entry:
                    fill_price = ko
                    fill_idx = k
                    break
                if kl <= limit_entry:
                    fill_price = limit_entry
                    fill_idx = k
                    break
            else:
                if kh >= sl:
                    break  # Invalidated before clean fill
                if ko >= limit_entry:
                    fill_price = ko
                    fill_idx = k
                    break
                if kh >= limit_entry:
                    fill_price = limit_entry
                    fill_idx = k
                    break

        if fill_idx < 0:
            continue  # Unfilled pullback limit — disciplined skip!

        # Re-anchor TP/SL symmetrically to actual fill_price to keep exact >= 1:2.0 R:R
        sl = round(fill_price - sl_dist, 2) if is_buy else round(fill_price + sl_dist, 2)
        tp1 = round(fill_price + sl_dist * 1.5, 2) if is_buy else round(fill_price - sl_dist * 1.5, 2)
        tp2 = round(fill_price + sl_dist * 2.0, 2) if is_buy else round(fill_price - sl_dist * 2.0, 2)

        # Simulate forward up to 144 M5 bars (12 hours) AFTER fill bar — conservative: check SL BEFORE TP!
        outcome = "EXPIRED_12H"
        exit_price = float(m5_bars[min(len(m5_bars) - 1, fill_idx + 144)]["close"])
        exit_idx = min(len(m5_bars) - 1, fill_idx + 144)
        be_active = False
        active_sl = sl
        # True Net Break-Even offset (+$0.85 = +8.5p covers 7.7p broker friction cleanly!)
        be_lock_usd = max(0.85, round(sl_dist * 0.25, 2))

        for j in range(fill_idx + 1, min(len(m5_bars), fill_idx + 145)):
            bh = float(m5_bars[j]["high"])
            bl = float(m5_bars[j]["low"])
            if is_buy:
                if bl <= active_sl:
                    outcome = "BE_HIT" if be_active else "SL_HIT"
                    exit_price = active_sl
                    exit_idx = j
                    break
                if bh >= tp2:
                    outcome = "TP2_HIT"
                    exit_price = tp2
                    exit_idx = j
                    break
                if bh >= tp1 and not be_active:
                    be_active = True
                    active_sl = round(fill_price + be_lock_usd, 2)
            else:
                if bh >= active_sl:
                    outcome = "BE_HIT" if be_active else "SL_HIT"
                    exit_price = active_sl
                    exit_idx = j
                    break
                if bl <= tp2:
                    outcome = "TP2_HIT"
                    exit_price = tp2
                    exit_idx = j
                    break
                if bl <= tp1 and not be_active:
                    be_active = True
                    active_sl = round(fill_price - be_lock_usd, 2)

        raw_pips = ((exit_price - fill_price) * 10.0) if is_buy else ((fill_price - exit_price) * 10.0)
        net_pips = round(raw_pips - TOTAL_FRICTION_PIPS, 1)
        r_mult = round(net_pips / max(1.0, sl_dist * 10.0), 3)

        trades.append({
            "time": m5_bars[fill_idx]["time"],
            "direction": sig,
            "grade": grade,
            "regime": (res.get("market_regime") or {}).get("regime", "UNKNOWN"),
            "confidence": res["confidence"],
            "entry": fill_price,
            "sl": sl,
            "tp2": tp2,
            "sl_pips": round(sl_dist * 10.0, 1),
            "outcome": outcome,
            "raw_pips": round(raw_pips, 1),
            "net_pips": net_pips,
            "r_mult": r_mult,
        })
        in_trade_until_idx = exit_idx + 2  # 10m cooldown after trade closes

    # Aggregate honest uninflated metrics
    n = len(trades)
    wins = [t for t in trades if t["net_pips"] > 0]
    losses = [t for t in trades if t["net_pips"] < 0]
    gross_w = sum(t["net_pips"] for t in wins)
    gross_l = abs(sum(t["net_pips"] for t in losses))
    net_total = round(sum(t["net_pips"] for t in trades), 1)
    pf = round(gross_w / gross_l, 2) if gross_l > 0 else 0.0
    wr = round((len(wins) / n) * 100.0, 1) if n > 0 else 0.0
    exp_r = round(sum(t["r_mult"] for t in trades) / n, 3) if n > 0 else 0.0
    exp_p = round(net_total / n, 1) if n > 0 else 0.0

    # Max Drawdown in pips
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

    def _subset_stats(sub):
        if not sub:
            return {"count": 0, "win_rate_pct": 0.0, "profit_factor": 0.0, "net_pips": 0.0}
        sw = [x for x in sub if x["net_pips"] > 0]
        sl_ = [x for x in sub if x["net_pips"] < 0]
        gw = sum(x["net_pips"] for x in sw)
        gl = abs(sum(x["net_pips"] for x in sl_))
        return {
            "count": len(sub),
            "win_rate_pct": round(len(sw) / len(sub) * 100.0, 1),
            "profit_factor": round(gw / gl, 2) if gl > 0 else 0.0,
            "net_pips": round(sum(x["net_pips"] for x in sub), 1),
        }

    report = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "bars_tested": {"m5": len(m5_bars), "m15": len(m15_bars), "h1": len(h1_bars)},
        "friction_pips_per_trade": TOTAL_FRICTION_PIPS,
        "integrity_checks": {
            "zero_repaint_closed_bars_only": True,
            "zero_lookahead_checks_passed": lookahead_checks_passed,
            "sl_tp_side_violations": side_violations,
            "rr_below_2_violations": rr_violations,
        },
        "total_trades": n,
        "meets_300_trade_minimum": n >= 300,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": wr,
        "profit_factor": pf,
        "expectancy_r": exp_r,
        "expectancy_pips": exp_p,
        "net_pips": net_total,
        "max_drawdown_pips": round(max_dd, 1),
        "by_grade": {
            "A+": _subset_stats([t for t in trades if t["grade"] == "A+"]),
            "A": _subset_stats([t for t in trades if t["grade"] == "A"]),
        },
        "by_direction": {
            "BUY": _subset_stats([t for t in trades if t["direction"] == "BUY"]),
            "SELL": _subset_stats([t for t in trades if t["direction"] == "SELL"]),
        },
        "by_outcome": {
            k: len([t for t in trades if t["outcome"] == k])
            for k in ("TP2_HIT", "BE_HIT", "SL_HIT", "EXPIRED_12H")
        },
        "by_regime": {
            reg: _subset_stats([t for t in trades if t.get("regime") == reg])
            for reg in sorted(set(t.get("regime", "UNKNOWN") for t in trades))
        },
    }
    out_p = Path(__file__).parent / "backtest_precision_report.json"
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    run_backtest(target_bars=95000)
