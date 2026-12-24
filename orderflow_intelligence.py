"""
GRINGGO ORDERFLOW — Institutional Orderflow Intelligence Engine (Phases 3 & 4)
100% Real Executed Trade & Real L2 Resting Liquidity Analysis.
ZERO fabricated institutional volume, ZERO synthetic math.sin trade generation.
"""
import math
import time
from typing import Dict, Any, List, Optional


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    idx = max(0, min(len(sorted_vals) - 1, idx))
    return float(sorted_vals[idx])


def analyze_bookmap_intelligence(
    recent_trades: List[Dict[str, Any]],
    order_book_bids: Dict[str, float],
    order_book_asks: Dict[str, float],
    spoof_events: List[Dict[str, Any]],
    icebergs: List[Dict[str, Any]],
    last_price: float,
    now_ms: Optional[int] = None,
    l2_last_ts: float = 0.0,
    trades_last_ts: float = 0.0,
) -> Dict[str, Any]:
    """
    Phase 3: Bookmap Orderflow Intelligence Engine.
    - Detects genuine large volume bubbles dynamically (P95 of real executed trade sizes).
    - Tracks price response after large aggressive executions (5s..60s) to distinguish:
        * BUY ABSORPTION  (large aggressive SELLS absorbed -> price holds/bounces -> BULLISH)
        * SELL ABSORPTION (large aggressive BUYS absorbed -> price stalls/drops  -> BEARISH)
        * AGGRESSIVE BUY / SELL INITIATION (large print successfully displaces price)
    - Summarizes real L2 Liquidity Stacking, Pulling, Support/Resistance walls & Iceberg evidence.
    """
    now_ms = int(now_ms or (time.time() * 1000))
    now_s = now_ms / 1000.0
    p = float(last_price or 0.0)

    l2_age_s = round(max(0.0, now_s - float(l2_last_ts or 0.0)), 1) if l2_last_ts > 0 else 999.0
    trades_age_s = round(max(0.0, now_s - float(trades_last_ts or 0.0)), 1) if trades_last_ts > 0 else 999.0

    # Strictly filter to genuine executed trades within last 5 minutes (fallback gracefully if none)
    window_5m_ms = now_ms - 300_000
    window_60s_ms = now_ms - 60_000
    real_trades_5m = [
        t for t in (recent_trades or [])
        if int(t.get("timestamp", 0) or 0) >= window_5m_ms
        and bool(t.get("is_real", False))
        and float(t.get("volume", 0) or 0) > 0
    ]

    vols = sorted(float(t.get("volume", 0.0)) for t in real_trades_5m)
    # v155.0: Use P90 (top 10% of genuine executed PAXG/XAUT trades, floor 0.65 oz) so sparse 5m spot prints are captured accurately
    p90 = _percentile(vols, 90.0) if len(vols) >= 10 else 0.75
    p95 = _percentile(vols, 95.0) if len(vols) >= 10 else 1.25
    large_thresh = max(0.65, round(p90, 2))

    # Aggressive buying vs selling in last 60s (real executed oz)
    recent_60s = [t for t in real_trades_5m if int(t.get("timestamp", 0) or 0) >= window_60s_ms]
    agg_buy_60s = round(sum(float(t.get("volume", 0.0)) for t in recent_60s if t.get("side") == "buy"), 2)
    agg_sell_60s = round(sum(float(t.get("volume", 0.0)) for t in recent_60s if t.get("side") == "sell"), 2)
    total_60s = agg_buy_60s + agg_sell_60s
    agg_delta_60s = round(agg_buy_60s - agg_sell_60s, 2)

    # Resting L2 Liquidity within ±$3.50 (immediate support/resistance walls)
    near_bids: List[tuple] = []
    near_asks: List[tuple] = []
    for k, v in (order_book_bids or {}).items():
        try:
            bp, bv = float(k), float(v)
            if bv > 0 and 0.0 < (p - bp) <= 3.50:
                near_bids.append((bp, bv))
        except Exception:
            continue
    for k, v in (order_book_asks or {}).items():
        try:
            ap, av = float(k), float(v)
            if av > 0 and 0.0 < (ap - p) <= 3.50:
                near_asks.append((ap, av))
        except Exception:
            continue

    total_near_bid = round(sum(v for _, v in near_bids), 2)
    total_near_ask = round(sum(v for _, v in near_asks), 2)
    dom_tot = total_near_bid + total_near_ask
    dom_bid_pct = round((total_near_bid / dom_tot) * 100.0, 1) if dom_tot > 0 else 50.0
    dom_ask_pct = round(100.0 - dom_bid_pct, 1) if dom_tot > 0 else 50.0
    dom_pressure = "BID PRESSURE" if dom_bid_pct >= 55.0 else ("ASK PRESSURE" if dom_ask_pct >= 55.0 else "BALANCED")

    max_bid_wall = max(near_bids, key=lambda x: x[1]) if near_bids else (0.0, 0.0)
    max_ask_wall = max(near_asks, key=lambda x: x[1]) if near_asks else (0.0, 0.0)

    # Real L2 Stacking vs Pulling events in last 45s
    recent_spoofs = [
        ev for ev in (spoof_events or [])
        if (now_ms - int(ev.get("timestamp", 0) or 0)) <= 45_000
    ]
    bid_stack = sum(float(ev.get("delta_vol", 0.0)) for ev in recent_spoofs if ev.get("type") == "STACKING" and ev.get("side") == "bid")
    ask_stack = sum(float(ev.get("delta_vol", 0.0)) for ev in recent_spoofs if ev.get("type") == "STACKING" and ev.get("side") == "ask")
    bid_pull = sum(float(ev.get("delta_vol", 0.0)) for ev in recent_spoofs if ev.get("type") == "PULLING" and ev.get("side") == "bid")
    ask_pull = sum(float(ev.get("delta_vol", 0.0)) for ev in recent_spoofs if ev.get("type") == "PULLING" and ev.get("side") == "ask")

    # Large Bubble Price-Response Evaluation (last 90s):
    # A large BUY bubble does NOT automatically mean BUY — check whether price moved UP or got ABSORBED!
    large_window_ms = now_ms - 90_000
    large_prints = [
        t for t in real_trades_5m
        if int(t.get("timestamp", 0) or 0) >= large_window_ms
        and float(t.get("volume", 0.0)) >= large_thresh
        and (now_ms - int(t.get("timestamp", 0) or 0)) >= 3_000  # need >=3s post-trade price response!
    ]

    buy_absorption_score = 0.0   # Sellers hitting Bids, price refuses to drop -> BULLISH
    sell_absorption_score = 0.0  # Buyers lifting Asks, price refuses to rise -> BEARISH
    buy_initiation_score = 0.0   # Buyers lifting Asks, price displaces higher -> BULLISH
    sell_initiation_score = 0.0  # Sellers hitting Bids, price displaces lower -> BEARISH
    large_responses: List[Dict[str, Any]] = []

    for lp in large_prints[-12:]:
        lp_p = float(lp.get("price", p) or p)
        lp_v = float(lp.get("volume", 0.0) or 0.0)
        lp_side = str(lp.get("side", "buy")).lower()
        resp_delta_p = round(p - lp_p, 2)

        if lp_side == "sell":
            # Aggressive SELL bubble: if price held/rose >= +$0.05 -> BUY ABSORPTION; if dropped <= -$0.30 -> SELL INITIATION
            if resp_delta_p >= 0.05:
                buy_absorption_score += lp_v
                outcome = "BUY_ABSORPTION"
            elif resp_delta_p <= -0.30:
                sell_initiation_score += lp_v
                outcome = "SELL_INITIATION"
            else:
                outcome = "CONTESTED"
        else:
            # Aggressive BUY bubble: if price stalled/fell <= -$0.05 -> SELL ABSORPTION; if rose >= +$0.30 -> BUY INITIATION
            if resp_delta_p <= -0.05:
                sell_absorption_score += lp_v
                outcome = "SELL_ABSORPTION"
            elif resp_delta_p >= 0.30:
                buy_initiation_score += lp_v
                outcome = "BUY_INITIATION"
            else:
                outcome = "CONTESTED"

        large_responses.append({
            "price": lp_p,
            "volume_oz": round(lp_v, 2),
            "side": lp_side.upper(),
            "response_usd": resp_delta_p,
            "outcome": outcome,
        })

    # Include active real Iceberg evidence (must be within last 60s and near price)
    active_icebergs = [
        ic for ic in (icebergs or [])
        if (now_ms - int(ic.get("timestamp", 0) or 0)) <= 60_000
        and abs(float(ic.get("price", 0.0) or 0.0) - p) <= 2.50
    ]
    iceberg_buy = any(ic.get("bias") == "BUY" for ic in active_icebergs)
    iceberg_sell = any(ic.get("bias") == "SELL" for ic in active_icebergs)

    if iceberg_buy:
        buy_absorption_score += 8.0
    if iceberg_sell:
        sell_absorption_score += 8.0
    if bid_stack >= 10.0 and agg_sell_60s > agg_buy_60s:
        buy_absorption_score += 4.0
    if ask_stack >= 10.0 and agg_buy_60s > agg_sell_60s:
        sell_absorption_score += 4.0

    # Determine primary Bookmap Institutional State
    state = "NONE"
    bias = "NEUTRAL"
    reason = "No dominant absorption or resting wall imbalance"

    if buy_absorption_score >= max(1.5, sell_absorption_score * 1.35) and (max_bid_wall[1] >= 5.0 or iceberg_buy or dom_bid_pct >= 52.0):
        state = "BUY ABSORPTION"
        bias = "BULLISH"
        reason = f"Aggressive sells absorbed ({buy_absorption_score:.1f}oz) with Bid support @ ${max_bid_wall[0]:.2f} ({max_bid_wall[1]:.1f}oz)"
    elif sell_absorption_score >= max(1.5, buy_absorption_score * 1.35) and (max_ask_wall[1] >= 5.0 or iceberg_sell or dom_ask_pct >= 52.0):
        state = "SELL ABSORPTION"
        bias = "BEARISH"
        reason = f"Aggressive buys absorbed ({sell_absorption_score:.1f}oz) with Ask cap @ ${max_ask_wall[0]:.2f} ({max_ask_wall[1]:.1f}oz)"
    elif buy_initiation_score >= max(2.0, sell_initiation_score * 1.4) and (ask_pull > 0 or dom_bid_pct >= 55.0):
        state = "BUY INITIATION"
        bias = "BULLISH"
        reason = f"Aggressive buy prints ({buy_initiation_score:.1f}oz) displaced price higher"
    elif sell_initiation_score >= max(2.0, buy_initiation_score * 1.4) and (bid_pull > 0 or dom_ask_pct >= 55.0):
        state = "SELL INITIATION"
        bias = "BEARISH"
        reason = f"Aggressive sell prints ({sell_initiation_score:.1f}oz) displaced price lower"
    elif max_bid_wall[1] >= 18.0 and max_bid_wall[1] >= max_ask_wall[1] * 1.35:
        state = "BID WALL SUPPORT"
        bias = "BULLISH"
        reason = f"Resting L2 Bid wall {max_bid_wall[1]:.1f}oz @ ${max_bid_wall[0]:.2f}"
    elif max_ask_wall[1] >= 18.0 and max_ask_wall[1] >= max_bid_wall[1] * 1.35:
        state = "ASK WALL RESISTANCE"
        bias = "BEARISH"
        reason = f"Resting L2 Ask wall {max_ask_wall[1]:.1f}oz @ ${max_ask_wall[0]:.2f}"

    return {
        "state": state,
        "bias": bias,
        "reason": reason,
        "data_real": len(real_trades_5m) > 0 and dom_tot > 0,
        "real_trades_5m_count": len(real_trades_5m),
        "large_bubble_threshold_oz": large_thresh,
        "p90_oz": round(p90, 2),
        "agg_buy_60s_oz": agg_buy_60s,
        "agg_sell_60s_oz": agg_sell_60s,
        "agg_delta_60s_oz": agg_delta_60s,
        "buy_absorption_oz": round(buy_absorption_score, 2),
        "sell_absorption_oz": round(sell_absorption_score, 2),
        "buy_initiation_oz": round(buy_initiation_score, 2),
        "sell_initiation_oz": round(sell_initiation_score, 2),
        "bid_stack_oz": round(bid_stack, 1),
        "ask_stack_oz": round(ask_stack, 1),
        "bid_pull_oz": round(bid_pull, 1),
        "ask_pull_oz": round(ask_pull, 1),
        "iceberg_buy": iceberg_buy,
        "iceberg_sell": iceberg_sell,
        "support_wall": {"price": round(max_bid_wall[0], 2), "vol_oz": round(max_bid_wall[1], 2)},
        "resistance_wall": {"price": round(max_ask_wall[0], 2), "vol_oz": round(max_ask_wall[1], 2)},
        "dom_bid_oz": total_near_bid,
        "dom_ask_oz": total_near_ask,
        "dom_bid_pct": dom_bid_pct,
        "dom_ask_pct": dom_ask_pct,
        "dom_pressure": dom_pressure,
        "l2_age_s": l2_age_s,
        "trades_age_s": trades_age_s,
        "recent_large_responses": large_responses[-5:],
    }


def analyze_footprint_intelligence(
    candles: List[Dict[str, Any]],
    current_candle: Optional[Dict[str, Any]],
    cvd_history: List[Dict[str, Any]],
    real_trades_count: int = 0,
) -> Dict[str, Any]:
    """
    Phase 4: Footprint Intelligence Engine.
    Uses genuine executed trade aggregation & real taker-buy bar delta:
    - Bid volume, Ask volume, Delta, Cumulative Delta (CVD slope)
    - Diagonal imbalance (>= 300%), Stacked imbalance (>= 3 consecutive levels)
    - Passive Absorption & Auction Exhaustion at bar extremes
    - Price vs Delta Divergence (HH price / LH delta or LL price / HL delta)
    - True Volume POC
    """
    bars = list(candles[-12:]) if candles else []
    if current_candle:
        bars.append(current_candle)

    if not bars:
        return {
            "state": "NEUTRAL",
            "bias": "NEUTRAL",
            "bid_vol": 0.0,
            "ask_vol": 0.0,
            "delta": 0.0,
            "prev_delta": 0.0,
            "cvd_trend": "FLAT",
            "cvd_slope": 0.0,
            "poc": 0.0,
            "diag_buy_imbalances": 0,
            "diag_sell_imbalances": 0,
            "stacked_buy": 0,
            "stacked_sell": 0,
            "absorption": "NONE",
            "exhaustion": "NONE",
            "delta_divergence": "NONE",
            "data_real": False,
        }

    cur = bars[-1]
    prev = bars[-2] if len(bars) >= 2 else cur
    ask_v = round(float(cur.get("buy_volume", cur.get("buy_vol", 0.0)) or 0.0), 2)
    bid_v = round(float(cur.get("sell_volume", cur.get("sell_vol", 0.0)) or 0.0), 2)
    delta = round(float(cur.get("delta", ask_v - bid_v) or 0.0), 2)
    prev_delta = round(float(prev.get("delta", 0.0) or 0.0), 2)
    poc = round(float(cur.get("poc", cur.get("close", 0.0)) or 0.0), 2)

    # Count real diagonal & stacked imbalances across latest 2 bars
    diag_buy = 0
    diag_sell = 0
    for b in (prev, cur):
        for cl in (b.get("clusters") or {}).values():
            imb = cl.get("imbalance")
            if imb == "buy":
                diag_buy += 1
            elif imb == "sell":
                diag_sell += 1
    stacked_buy = len(cur.get("stacked_buy") or []) + len(prev.get("stacked_buy") or [])
    stacked_sell = len(cur.get("stacked_sell") or []) + len(prev.get("stacked_sell") or [])

    # CVD Trend (Rising / Falling / Flat)
    cvd_slope = 0.0
    if cvd_history and len(cvd_history) >= 6:
        sample = cvd_history[-20:]
        cvd_slope = round(float(sample[-1].get("cvd", 0.0)) - float(sample[0].get("cvd", 0.0)), 2)
    else:
        cvd_slope = round(sum(float(b.get("delta", 0.0) or 0.0) for b in bars[-5:]), 2)

    cvd_trend = "RISING" if cvd_slope > 0.5 else ("FALLING" if cvd_slope < -0.5 else "FLAT")

    # Footprint Absorption (heavy directional delta failing to close in its own direction)
    absorption = "NONE"
    c_o = float(prev.get("open", 0.0) or 0.0)
    c_h = float(prev.get("high", 0.0) or 0.0)
    c_l = float(prev.get("low", 0.0) or 0.0)
    c_c = float(prev.get("close", 0.0) or 0.0)
    c_rng = max(0.05, c_h - c_l)
    p_vol = max(0.01, float(prev.get("volume", 0.0) or 0.0))
    if prev_delta < -max(1.5, p_vol * 0.15) and c_c >= c_o and ((min(c_o, c_c) - c_l) / c_rng) >= 0.30:
        absorption = "BUY_ABSORPTION"
    elif prev_delta > max(1.5, p_vol * 0.15) and c_c <= c_o and ((c_h - max(c_o, c_c)) / c_rng) >= 0.30:
        absorption = "SELL_ABSORPTION"

    # Auction Exhaustion (volume at bar high/low extreme < 25% of POC cluster volume)
    exhaustion = "NONE"
    cl_map = prev.get("clusters") or {}
    if len(cl_map) >= 4:
        sorted_cl = sorted(cl_map.values(), key=lambda x: float(x.get("price", 0.0)))
        max_cl_v = max(float(x.get("total", 0.0)) for x in sorted_cl) or 1.0
        top_cl = sorted_cl[-1]
        bot_cl = sorted_cl[0]
        if float(top_cl.get("ask", 0.0)) < max_cl_v * 0.22 and c_c < c_h - c_rng * 0.35:
            exhaustion = "BUY_EXHAUSTION"
        elif float(bot_cl.get("bid", 0.0)) < max_cl_v * 0.22 and c_c > c_l + c_rng * 0.35:
            exhaustion = "SELL_EXHAUSTION"

    # Delta Divergence across last 6 closed bars (no repaint: uses bars[:-1])
    delta_div = "NONE"
    closed = bars[:-1] if len(bars) >= 6 else bars
    if len(closed) >= 5:
        first_half = closed[:-2]
        last_two = closed[-2:]
        hi1 = max(float(b.get("high", 0.0)) for b in first_half)
        hi2 = max(float(b.get("high", 0.0)) for b in last_two)
        lo1 = min(float(b.get("low", 999999.0)) for b in first_half)
        lo2 = min(float(b.get("low", 999999.0)) for b in last_two)
        d1_max = max(float(b.get("delta", 0.0)) for b in first_half)
        d2_max = max(float(b.get("delta", 0.0)) for b in last_two)
        d1_min = min(float(b.get("delta", 0.0)) for b in first_half)
        d2_min = min(float(b.get("delta", 0.0)) for b in last_two)
        if hi2 > hi1 and d2_max < d1_max * 0.65 and d2_max <= 0:
            delta_div = "BEARISH_DIVERGENCE"
        elif lo2 < lo1 and d2_min > d1_min * 0.65 and d2_min >= 0:
            delta_div = "BULLISH_DIVERGENCE"

    # Overall Footprint State & Bias
    combined_delta = round(delta + prev_delta * 0.5, 2)
    if combined_delta > 0.5 or (absorption == "BUY_ABSORPTION") or (stacked_buy > stacked_sell):
        fp_state = "POSITIVE DELTA"
        fp_bias = "BULLISH"
    elif combined_delta < -0.5 or (absorption == "SELL_ABSORPTION") or (stacked_sell > stacked_buy):
        fp_state = "NEGATIVE DELTA"
        fp_bias = "BEARISH"
    else:
        fp_state = "NEUTRAL DELTA"
        fp_bias = "NEUTRAL"

    return {
        "state": fp_state,
        "bias": fp_bias,
        "bid_vol": bid_v,
        "ask_vol": ask_v,
        "delta": delta,
        "prev_delta": prev_delta,
        "cvd_trend": cvd_trend,
        "cvd_slope": cvd_slope,
        "poc": poc,
        "diag_buy_imbalances": diag_buy,
        "diag_sell_imbalances": diag_sell,
        "stacked_buy": stacked_buy,
        "stacked_sell": stacked_sell,
        "absorption": absorption,
        "exhaustion": exhaustion,
        "delta_divergence": delta_div,
        "data_real": bool(real_trades_count > 0 or bool(cur.get("real_delta", False)) or bool(prev.get("real_delta", False))),
    }


def get_comex_gc_adapter_status() -> Dict[str, Any]:
    """
    v218.0 Module 10 & 14: Honest COMEX GC / Official Bookmap API Adapter Interface.
    Never fabricates CME COMEX GC futures depth or institutional order flow.
    Reports NOT CONNECTED until official CME/Rithmic/CQG/Bookmap API credentials are provided.
    """
    import os
    api_url = str(os.getenv("BOOKMAP_COMEX_API_URL", "") or "").strip()
    api_key = str(os.getenv("BOOKMAP_COMEX_API_KEY", "") or "").strip()
    if api_url and api_key:
        return {
            "connected": False,
            "status": "CONFIGURED_PENDING_HANDSHAKE",
            "instrument": "COMEX GC (Gold Futures)",
            "active_fallback_feed": "SWISSQUOTE XAUUSD SPOT + BINANCE PAXG EXCHANGE L2",
            "reason": "Adapter sedia berhubung apabila pelayan rasmi Bookmap/CME aktif",
            "comex_verified": False,
        }
    return {
        "connected": False,
        "status": "NOT CONNECTED",
        "instrument": "COMEX GC (Gold Futures)",
        "active_fallback_feed": "SWISSQUOTE XAUUSD SPOT + BINANCE PAXG EXCHANGE L2",
        "reason": "Memerlukan lesen CME Market Data / Rithmic / Bookmap API Key rasmi (tiada data rekaan digunakan)",
        "comex_verified": False,
    }
