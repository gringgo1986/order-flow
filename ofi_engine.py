"""
GRINGGO ORDERFLOW — ENGINE 2: QUANTITATIVE ORDER FLOW IMBALANCE (OFI) (v142.0)

Based on the Cont, Kukanov & Stoikov (2014) order-book microstructure framework.
Strictly separates RESTING ORDER BOOK EVENTS from EXECUTED MARKET VOLUME:
  - Bid additions & Bid cancellations (excluding passive fills hit by Market Sells)
  - Ask additions & Ask cancellations (excluding passive fills lifted by Market Buys)
  - Market buy executions & Market sell executions (from genuine aggTrades / trades)
  - Best bid & Best ask changes (BBO Cont-Kukanov-Stoikov OFI)
  - Market depth (Top-10 resting oz within ±$5.00) & Order Book Imbalance (OBI)
  - Multi-window Normalized OFI (10s, 30s, 60s, 180s) scaled by average market depth (-1.0..+1.0)
  - Status classification: OFI BUY PRESSURE | OFI SELL PRESSURE | OFI NEUTRAL | OFI DIVERGENCE | OFI STRENGTH
  - Live Empirical Price-Impact Study: measures actual subsequent price movement (15s, 30s, 60s)
    following strong OFI signals (100% real market observations, ZERO synthetic numbers).
"""
import json
import os
import time
from typing import Dict, Any, List, Optional


class OrderFlowImbalanceEngine:
    def __init__(self, study_file: Optional[str] = None):
        self._prev_bids: Dict[float, float] = {}
        self._prev_asks: Dict[float, float] = {}
        self._prev_best_bid: float = 0.0
        self._prev_best_ask: float = 0.0
        self._prev_best_bid_q: float = 0.0
        self._prev_best_ask_q: float = 0.0
        self._prev_ts: float = 0.0

        # Strictly separated real execution accumulator since last L2 snapshot
        self._interval_mkt_buy_oz: float = 0.0
        self._interval_mkt_sell_oz: float = 0.0
        self._interval_exec_count: int = 0

        # Rolling event history (last 210 seconds)
        self._events: List[Dict[str, Any]] = []
        self._price_trail: List[Dict[str, float]] = []

        # Live Empirical OFI -> Subsequent Price Movement Study (15s / 30s / 60s)
        self._study_file = study_file or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "ofi_impact_study.json"
        )
        self._impact_records: List[Dict[str, Any]] = []
        self._last_impact_log_ts: float = 0.0
        self._load_study()

        # Latest cached telemetry
        self._latest_state: Dict[str, Any] = self._empty_state()

    def _empty_state(self) -> Dict[str, Any]:
        return {
            "status": "OFI NEUTRAL",
            "divergence": "NONE",
            "strength": 0,
            "bias": "NEUTRAL",
            "data_real": False,
            "windows": {"10s": 0.0, "30s": 0.0, "60s": 0.0, "180s": 0.0},
            "resting_ofi_60s": 0.0,
            "executed_delta_60s": 0.0,
            "book_events_60s": {
                "bid_additions_oz": 0.0,
                "bid_cancellations_oz": 0.0,
                "ask_additions_oz": 0.0,
                "ask_cancellations_oz": 0.0,
            },
            "executions_60s": {
                "market_buy_oz": 0.0,
                "market_sell_oz": 0.0,
                "net_exec_delta_oz": 0.0,
                "trade_count": 0,
            },
            "bbo": {
                "best_bid": 0.0,
                "best_ask": 0.0,
                "best_bid_change": 0.0,
                "best_ask_change": 0.0,
                "bbo_ofi_60s": 0.0,
            },
            "depth": {
                "bid_depth_oz": 0.0,
                "ask_depth_oz": 0.0,
                "market_depth_oz": 0.0,
                "order_book_imbalance": 0.0,
                "obi_pct": 50.0,
            },
            "impact_study": self._summarize_impact_study(),
            "updated_utc_ms": 0,
        }

    def _load_study(self):
        try:
            if self._study_file and os.path.exists(self._study_file):
                with open(self._study_file, "r", encoding="utf-8") as f:
                    rows = json.load(f)
                    if isinstance(rows, list):
                        self._impact_records = rows[-300:]
        except Exception:
            pass

    def _save_study(self):
        try:
            if self._study_file:
                with open(self._study_file, "w", encoding="utf-8") as f:
                    json.dump(self._impact_records[-300:], f)
        except Exception:
            pass

    def record_execution(self, price: float, qty_oz: float, is_buy: bool, ts_sec: Optional[float] = None):
        """
        Records a 100% REAL executed market trade (separated from resting order book liquidity).
        """
        v = float(qty_oz or 0.0)
        if v <= 0.0 or float(price or 0.0) <= 100.0:
            return
        if is_buy:
            self._interval_mkt_buy_oz += v
        else:
            self._interval_mkt_sell_oz += v
        self._interval_exec_count += 1

    def update_orderbook(
        self,
        l2_bids: Dict[float, float],
        l2_asks: Dict[float, float],
        best_bid: float,
        best_ask: float,
        mid_price: float,
        now_ts: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Processes a fresh genuine L2 order book snapshot, decomposes resting additions vs cancellations
        (subtracting executed fills so resting liquidity is NEVER confused with executed volume),
        computes multi-window normalized OFI, and updates the live empirical OFI->Price Impact Study.
        """
        now = float(now_ts or time.time())
        mid = round(float(mid_price or 0.0), 2)
        if mid <= 100.0 or (not l2_bids and not l2_asks):
            return self._latest_state

        # Focus on active institutional book band (±$5.00 around live mid)
        cur_bids: Dict[float, float] = {}
        cur_asks: Dict[float, float] = {}
        for k, v in (l2_bids or {}).items():
            try:
                pk, q = round(float(k), 2), float(v)
                if q > 0 and 0.0 < (mid - pk) <= 5.00:
                    cur_bids[pk] = q
            except Exception:
                continue
        for k, v in (l2_asks or {}).items():
            try:
                pk, q = round(float(k), 2), float(v)
                if q > 0 and 0.0 < (pk - mid) <= 5.00:
                    cur_asks[pk] = q
            except Exception:
                continue

        # Determine top-of-book prices & quantities
        bb = round(float(best_bid or 0.0), 2)
        ba = round(float(best_ask or 0.0), 2)
        top_bid_p = max(cur_bids.keys()) if cur_bids else bb
        top_ask_p = min(cur_asks.keys()) if cur_asks else ba
        if bb <= 100.0:
            bb = top_bid_p
        if ba <= 100.0:
            ba = top_ask_p
        bb_q = float(cur_bids.get(top_bid_p, 0.0))
        ba_q = float(cur_asks.get(top_ask_p, 0.0))

        # Market Depth & Order Book Imbalance (Top-10 nearest levels per side)
        top10_bids = sorted(cur_bids.items(), key=lambda x: x[0], reverse=True)[:10]
        top10_asks = sorted(cur_asks.items(), key=lambda x: x[0])[:10]
        bid_depth = round(sum(q for _, q in top10_bids), 2)
        ask_depth = round(sum(q for _, q in top10_asks), 2)
        mkt_depth = round(bid_depth + ask_depth, 2)
        obi = round((bid_depth - ask_depth) / mkt_depth, 3) if mkt_depth > 0 else 0.0
        obi_pct = round((bid_depth / mkt_depth) * 100.0, 1) if mkt_depth > 0 else 50.0

        # Harvest executed trades accumulated during this interval
        mkt_buy = round(self._interval_mkt_buy_oz, 3)
        mkt_sell = round(self._interval_mkt_sell_oz, 3)
        exec_cnt = int(self._interval_exec_count)
        self._interval_mkt_buy_oz = 0.0
        self._interval_mkt_sell_oz = 0.0
        self._interval_exec_count = 0

        # Decompose Resting Order Book Additions vs Cancellations (only when previous snapshot exists & < 15s old)
        bid_add = 0.0
        bid_cancel = 0.0
        ask_add = 0.0
        ask_cancel = 0.0
        bbo_ofi = 0.0
        bb_chg = 0.0
        ba_chg = 0.0

        if self._prev_ts > 0 and (now - self._prev_ts) <= 15.0 and (self._prev_bids or self._prev_asks):
            bb_chg = round(bb - self._prev_best_bid, 2) if self._prev_best_bid > 100.0 else 0.0
            ba_chg = round(ba - self._prev_best_ask, 2) if self._prev_best_ask > 100.0 else 0.0

            # Official Cont-Kukanov-Stoikov Top-of-Book OFI formula:
            # e_n = I{Pb_n >= Pb_{n-1}}*qb_n - I{Pb_n <= Pb_{n-1}}*qb_{n-1}
            #     - I{Pa_n <= Pa_{n-1}}*qa_n + I{Pa_n >= Pa_{n-1}}*qa_{n-1}
            bid_term = (bb_q if bb >= self._prev_best_bid else 0.0) - (self._prev_best_bid_q if bb <= self._prev_best_bid else 0.0)
            ask_term = (ba_q if ba <= self._prev_best_ask else 0.0) - (self._prev_best_ask_q if ba >= self._prev_best_ask else 0.0)
            bbo_ofi = round(bid_term - ask_term, 3)

            # Multi-level resting book diff within ±$5.00
            raw_bid_drop = 0.0
            raw_ask_drop = 0.0
            all_bp = set(cur_bids.keys()) | set(self._prev_bids.keys())
            for bp in all_bp:
                if abs(mid - bp) > 4.50:
                    continue
                dv = cur_bids.get(bp, 0.0) - self._prev_bids.get(bp, 0.0)
                if dv > 0:
                    bid_add += dv
                elif dv < 0:
                    raw_bid_drop += (-dv)

            all_ap = set(cur_asks.keys()) | set(self._prev_asks.keys())
            for ap in all_ap:
                if abs(ap - mid) > 4.50:
                    continue
                dv = cur_asks.get(ap, 0.0) - self._prev_asks.get(ap, 0.0)
                if dv > 0:
                    ask_add += dv
                elif dv < 0:
                    raw_ask_drop += (-dv)

            # STRICT SEPARATION: Remove executed fills from resting drops so fills are NOT counted as cancellations!
            bid_cancel = max(0.0, raw_bid_drop - mkt_sell)
            ask_cancel = max(0.0, raw_ask_drop - mkt_buy)

        # Resting OFI = (Bid Additions - Bid Cancellations) - (Ask Additions - Ask Cancellations)
        resting_ofi = round((bid_add - bid_cancel) - (ask_add - ask_cancel), 3)
        exec_delta = round(mkt_buy - mkt_sell, 3)
        # Combined OFI weights resting order-book flow + BBO shift + executed aggression cleanly
        combined_ofi = round(resting_ofi * 0.55 + bbo_ofi * 0.25 + exec_delta * 0.85, 3)

        self._events.append({
            "t": now,
            "mid": mid,
            "bid_add": round(bid_add, 3),
            "bid_cancel": round(bid_cancel, 3),
            "ask_add": round(ask_add, 3),
            "ask_cancel": round(ask_cancel, 3),
            "mkt_buy": mkt_buy,
            "mkt_sell": mkt_sell,
            "exec_cnt": exec_cnt,
            "bbo_ofi": bbo_ofi,
            "resting_ofi": resting_ofi,
            "exec_delta": exec_delta,
            "combined_ofi": combined_ofi,
            "depth": mkt_depth,
            "bb_chg": bb_chg,
            "ba_chg": ba_chg,
        })
        self._price_trail.append({"t": now, "p": mid})

        # Keep rolling 210s window
        cut = now - 210.0
        self._events = [e for e in self._events if e["t"] >= cut]
        self._price_trail = [x for x in self._price_trail if x["t"] >= cut]

        # Save previous state for next diff
        self._prev_bids = cur_bids
        self._prev_asks = cur_asks
        self._prev_best_bid = bb
        self._prev_best_ask = ba
        self._prev_best_bid_q = bb_q
        self._prev_best_ask_q = ba_q
        self._prev_ts = now

        # Compute Multi-Window Normalized OFI (10s, 30s, 60s, 180s)
        def _win_stats(sec: float) -> Dict[str, float]:
            c_t = now - sec
            sub = [e for e in self._events if e["t"] >= c_t]
            if not sub:
                return {"norm": 0.0, "resting": 0.0, "exec": 0.0, "bbo": 0.0, "bid_add": 0.0, "bid_can": 0.0, "ask_add": 0.0, "ask_can": 0.0, "mb": 0.0, "ms": 0.0, "cnt": 0}
            avg_d = max(5.0, sum(e["depth"] for e in sub) / len(sub))
            sum_comb = sum(e["combined_ofi"] for e in sub)
            # Normalize by average depth * sqrt(window_scale) -> smooth [-1.0, +1.0] across Asia & NY sessions
            scale_denom = max(5.0, avg_d * (max(1.0, len(sub)) ** 0.35))
            norm = max(-1.0, min(1.0, sum_comb / scale_denom))
            return {
                "norm": round(norm, 3),
                "resting": round(sum(e["resting_ofi"] for e in sub), 2),
                "exec": round(sum(e["exec_delta"] for e in sub), 2),
                "bbo": round(sum(e["bbo_ofi"] for e in sub), 2),
                "bid_add": round(sum(e["bid_add"] for e in sub), 2),
                "bid_can": round(sum(e["bid_cancel"] for e in sub), 2),
                "ask_add": round(sum(e["ask_add"] for e in sub), 2),
                "ask_can": round(sum(e["ask_cancel"] for e in sub), 2),
                "mb": round(sum(e["mkt_buy"] for e in sub), 2),
                "ms": round(sum(e["mkt_sell"] for e in sub), 2),
                "cnt": int(sum(e["exec_cnt"] for e in sub)),
            }

        w10 = _win_stats(10.0)
        w30 = _win_stats(30.0)
        w60 = _win_stats(60.0)
        w180 = _win_stats(180.0)

        # Price change over last 60s for OFI Divergence detection
        p_60_ago = mid
        for pt in self._price_trail:
            if pt["t"] >= now - 65.0:
                p_60_ago = pt["p"]
                break
        price_chg_60s = round(mid - p_60_ago, 2)

        # Composite weighted OFI across short & medium windows
        comp_ofi = round(0.25 * w10["norm"] + 0.40 * w30["norm"] + 0.35 * w60["norm"], 3)
        strength = min(100, int(round(abs(comp_ofi) * 100.0)))

        # Detect OFI DIVERGENCE vs PRESSURE vs NEUTRAL
        divergence = "NONE"
        if price_chg_60s >= 0.40 and w30["norm"] <= -0.20 and w60["norm"] <= -0.12:
            divergence = "BEARISH_DIVERGENCE"
            status = "OFI DIVERGENCE"
            bias = "BEARISH"
        elif price_chg_60s <= -0.40 and w30["norm"] >= 0.20 and w60["norm"] >= 0.12:
            divergence = "BULLISH_DIVERGENCE"
            status = "OFI DIVERGENCE"
            bias = "BULLISH"
        elif comp_ofi >= 0.18:
            status = "OFI BUY PRESSURE"
            bias = "BULLISH"
        elif comp_ofi <= -0.18:
            status = "OFI SELL PRESSURE"
            bias = "BEARISH"
        else:
            status = "OFI NEUTRAL"
            bias = "NEUTRAL"

        # Update Live Empirical OFI -> Subsequent Price Movement Study (15s / 30s / 60s)
        self._update_impact_study(now, mid, mkt_depth, w30["norm"], comp_ofi, status, bias)

        self._latest_state = {
            "status": status,
            "divergence": divergence,
            "strength": strength,
            "bias": bias,
            "composite_ofi": comp_ofi,
            "price_change_60s": price_chg_60s,
            "data_real": mkt_depth > 0 and len(self._events) >= 2,
            "windows": {
                "10s": w10["norm"],
                "30s": w30["norm"],
                "60s": w60["norm"],
                "180s": w180["norm"],
            },
            "resting_ofi_60s": w60["resting"],
            "executed_delta_60s": w60["exec"],
            "book_events_60s": {
                "bid_additions_oz": w60["bid_add"],
                "bid_cancellations_oz": w60["bid_can"],
                "ask_additions_oz": w60["ask_add"],
                "ask_cancellations_oz": w60["ask_can"],
            },
            "executions_60s": {
                "market_buy_oz": w60["mb"],
                "market_sell_oz": w60["ms"],
                "net_exec_delta_oz": w60["exec"],
                "trade_count": w60["cnt"],
            },
            "bbo": {
                "best_bid": bb,
                "best_ask": ba,
                "best_bid_change": bb_chg,
                "best_ask_change": ba_chg,
                "bbo_ofi_60s": w60["bbo"],
            },
            "depth": {
                "bid_depth_oz": bid_depth,
                "ask_depth_oz": ask_depth,
                "market_depth_oz": mkt_depth,
                "order_book_imbalance": obi,
                "obi_pct": obi_pct,
            },
            "impact_study": self._summarize_impact_study(),
            "updated_utc_ms": int(now * 1000),
        }
        return self._latest_state

    def _update_impact_study(self, now: float, mid: float, depth: float, ofi30: float, comp_ofi: float, status: str, bias: str):
        changed = False
        for rec in self._impact_records:
            if rec.get("done"):
                continue
            dt = now - float(rec.get("ts", now))
            p0 = float(rec.get("p0", mid))
            sign = 1.0 if rec.get("dir") == "BUY" else -1.0
            if rec.get("pips_15s") is None and dt >= 15.0:
                rec["pips_15s"] = round((mid - p0) * 10.0 * sign, 1)
                changed = True
            if rec.get("pips_30s") is None and dt >= 30.0:
                rec["pips_30s"] = round((mid - p0) * 10.0 * sign, 1)
                changed = True
            if rec.get("pips_60s") is None and dt >= 60.0:
                rec["pips_60s"] = round((mid - p0) * 10.0 * sign, 1)
                rec["done"] = True
                changed = True

        # Log a new empirical observation whenever strong OFI pressure occurs (cooldown 35s)
        if abs(comp_ofi) >= 0.35 and bias in ("BULLISH", "BEARISH") and depth > 5.0 and (now - self._last_impact_log_ts >= 35.0):
            self._last_impact_log_ts = now
            self._impact_records.append({
                "ts": round(now, 1),
                "p0": mid,
                "depth_oz": round(depth, 1),
                "ofi_30s": ofi30,
                "comp_ofi": comp_ofi,
                "dir": "BUY" if bias == "BULLISH" else "SELL",
                "status": status,
                "pips_15s": None,
                "pips_30s": None,
                "pips_60s": None,
                "done": False,
            })
            if len(self._impact_records) > 300:
                self._impact_records = self._impact_records[-300:]
            changed = True

        if changed:
            self._save_study()

    def _summarize_impact_study(self) -> Dict[str, Any]:
        done = [r for r in self._impact_records if r.get("done") and r.get("pips_60s") is not None]
        n = len(done)
        if n == 0:
            return {
                "samples": 0,
                "pending": len([r for r in self._impact_records if not r.get("done")]),
                "avg_pips_15s": 0.0,
                "avg_pips_30s": 0.0,
                "avg_pips_60s": 0.0,
                "hit_rate_60s_pct": 0.0,
            }
        avg15 = round(sum(float(r.get("pips_15s", 0.0) or 0.0) for r in done) / n, 1)
        avg30 = round(sum(float(r.get("pips_30s", 0.0) or 0.0) for r in done) / n, 1)
        avg60 = round(sum(float(r.get("pips_60s", 0.0) or 0.0) for r in done) / n, 1)
        hits60 = sum(1 for r in done if float(r.get("pips_60s", 0.0) or 0.0) > 0)
        return {
            "samples": n,
            "pending": len([r for r in self._impact_records if not r.get("done")]),
            "avg_pips_15s": avg15,
            "avg_pips_30s": avg30,
            "avg_pips_60s": avg60,
            "hit_rate_60s_pct": round((hits60 / n) * 100.0, 1),
        }

    def get_snapshot(self) -> Dict[str, Any]:
        return dict(self._latest_state)
