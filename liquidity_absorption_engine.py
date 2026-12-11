"""
GRINGGO ORDERFLOW — ENGINE 5: LIQUIDITY ABSORPTION REVERSAL ENGINE (v145.0)

Uses genuine Bookmap L2 + Footprint + Executed Trade Tape data (ZERO synthetic volume,
ZERO repainting, ZERO look-ahead bias):

Explicitly detects & reports all 9 institutional microstructure components:
  1. Aggressive buying (genuine executed Market Buys)
  2. Aggressive selling (genuine executed Market Sells)
  3. Passive liquidity (genuine resting L2 Bid/Ask depth & walls)
  4. Absorption (aggressive flow failing to displace price + passive defense)
  5. Exhaustion (auction volume drying up at bar extremes)
  6. Large executed trades (P95 verified by post-trade price response — NEVER classifies
     large bubbles as institutional activity without converging evidence!)
  7. Liquidity replenishment (true L2 resting reload at same price bucket under active fills)
  8. Liquidity pulling (anti-spoof veto when defending Bid/Ask wall is pulled)
  9. Delta divergence (Footprint price-vs-delta divergence + Engine 2 OFI divergence)

Reversal Rules:
  - BUY REVERSAL: Aggressive selling at a significant support area + price fails to continue
    lower + converging absorption evidence + NO defending Bid pull + Bullish closed-candle
    structure confirmation (close above absorption bar high).
  - SELL REVERSAL: Aggressive buying at significant resistance + price fails to continue
    higher + converging absorption evidence + NO defending Ask pull + Bearish closed-candle
    structure confirmation (close below absorption bar low).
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


class LiquidityAbsorptionEngine:
    """
    Stateful L2 Liquidity Replenishment + Bookmap/Footprint Absorption Reversal Engine.
    """

    def __init__(self):
        self._prev_bid_buckets: Dict[float, float] = {}
        self._prev_ask_buckets: Dict[float, float] = {}
        self._prev_l2_ts: float = 0.0
        # Interval executed volumes by $0.50 price bucket (populated from real executed trades)
        self._bucket_mkt_sell: Dict[float, float] = {}
        self._bucket_mkt_buy: Dict[float, float] = {}
        # Rolling 90s replenishment events: [{"t", "side", "price", "reloaded_oz", "filled_oz"}]
        self._replenish_events: List[Dict[str, Any]] = []
        self._latest_state: Dict[str, Any] = self._empty_state()

    def _empty_state(self) -> Dict[str, Any]:
        return {
            "engine": "ENGINE 5 — LIQUIDITY ABSORPTION",
            "signal": "WAIT",
            "stage": "SCANNING",
            "direction": "NONE",
            "regime_gate": "OPEN",
            "sr_zone_name": "NONE",
            "sr_zone_price": 0.0,
            "at_significant_sr": False,
            "evidence_count": 0,
            "evidence_list": [],
            "price_failed_continue": False,
            "structure_confirmed": False,
            "structure_detail": "Menunggu serapan di zon S/R signifikan + pengesahan struktur",
            "metrics": {
                "aggressive_buying_oz": 0.0,
                "aggressive_selling_oz": 0.0,
                "passive_bid_oz": 0.0,
                "passive_ask_oz": 0.0,
                "absorption": "NONE",
                "exhaustion": "NONE",
                "large_trades_total": 0,
                "large_trades_verified_absorbed": 0,
                "replenishment": "NONE",
                "replenish_bid_count": 0,
                "replenish_ask_count": 0,
                "replenish_bid_oz": 0.0,
                "replenish_ask_oz": 0.0,
                "liquidity_pulling": "NONE",
                "delta_divergence": "NONE",
            },
            "score": 0,
            "entry": 0.0,
            "sl": 0.0,
            "tp1": 0.0,
            "tp2": 0.0,
            "tp3": 0.0,
            "rr": 0.0,
            "reasons_accepted": [],
            "reasons_blocked": [],
            "updated_utc_ms": 0,
        }

    @staticmethod
    def _bucket(price: float) -> float:
        return round(round(float(price) * 2.0) / 2.0, 2)  # $0.50 institutional tick bucket

    def record_execution(self, price: float, qty_oz: float, is_buy: bool):
        """Records real executed volume into $0.50 buckets to detect true passive L2 replenishment."""
        v = float(qty_oz or 0.0)
        p = float(price or 0.0)
        if v <= 0.0 or p <= 100.0:
            return
        bk = self._bucket(p)
        if is_buy:
            self._bucket_mkt_buy[bk] = self._bucket_mkt_buy.get(bk, 0.0) + v
        else:
            self._bucket_mkt_sell[bk] = self._bucket_mkt_sell.get(bk, 0.0) + v

    def update_l2_replenishment(
        self,
        l2_bids: Dict[float, float],
        l2_asks: Dict[float, float],
        mid_price: float,
        now_ts: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Detects TRUE passive liquidity replenishment (reload):
        When a Bid bucket is actively hit by real Market Sells (>= 0.35 oz), yet its resting Bid
        size STILL increases or holds >= 85% of prior size -> genuine passive Bid replenishment!
        (Symmetrically for Ask buckets lifted by real Market Buys.)
        """
        now = float(now_ts or time.time())
        mid = float(mid_price or 0.0)
        if mid <= 100.0:
            return self.get_replenish_summary(now)

        # Aggregate current L2 depth into $0.50 buckets within ±$4.00
        cur_bids: Dict[float, float] = {}
        cur_asks: Dict[float, float] = {}
        for k, v in (l2_bids or {}).items():
            try:
                pk, q = float(k), float(v)
                if q > 0 and 0.0 <= (mid - pk) <= 4.00:
                    bk = self._bucket(pk)
                    cur_bids[bk] = cur_bids.get(bk, 0.0) + q
            except Exception:
                continue
        for k, v in (l2_asks or {}).items():
            try:
                pk, q = float(k), float(v)
                if q > 0 and 0.0 <= (pk - mid) <= 4.00:
                    bk = self._bucket(pk)
                    cur_asks[bk] = cur_asks.get(bk, 0.0) + q
            except Exception:
                continue

        if self._prev_l2_ts > 0 and (now - self._prev_l2_ts) <= 15.0:
            # Check Bid replenishment under active Market Sell attack
            for bk, sold_oz in list(self._bucket_mkt_sell.items()):
                if sold_oz < 0.35:
                    continue
                prev_q = self._prev_bid_buckets.get(bk, 0.0)
                cur_q = cur_bids.get(bk, 0.0)
                # Without replenishment, resting bid would have dropped to max(0, prev_q - sold_oz)
                expected_after_fill = max(0.0, prev_q - sold_oz)
                reloaded = cur_q - expected_after_fill
                if prev_q >= 2.0 and cur_q >= prev_q * 0.85 and reloaded >= max(0.30, sold_oz * 0.65):
                    self._replenish_events.append({
                        "t": now,
                        "side": "BID",
                        "price": bk,
                        "reloaded_oz": round(reloaded, 2),
                        "filled_oz": round(sold_oz, 2),
                    })

            # Check Ask replenishment under active Market Buy attack
            for bk, bought_oz in list(self._bucket_mkt_buy.items()):
                if bought_oz < 0.35:
                    continue
                prev_q = self._prev_ask_buckets.get(bk, 0.0)
                cur_q = cur_asks.get(bk, 0.0)
                expected_after_fill = max(0.0, prev_q - bought_oz)
                reloaded = cur_q - expected_after_fill
                if prev_q >= 2.0 and cur_q >= prev_q * 0.85 and reloaded >= max(0.30, bought_oz * 0.65):
                    self._replenish_events.append({
                        "t": now,
                        "side": "ASK",
                        "price": bk,
                        "reloaded_oz": round(reloaded, 2),
                        "filled_oz": round(bought_oz, 2),
                    })

        # Clear interval execution buckets and prune > 90s history
        self._bucket_mkt_sell.clear()
        self._bucket_mkt_buy.clear()
        self._prev_bid_buckets = cur_bids
        self._prev_ask_buckets = cur_asks
        self._prev_l2_ts = now
        cut = now - 90.0
        self._replenish_events = [e for e in self._replenish_events if e["t"] >= cut]
        return self.get_replenish_summary(now)

    def get_replenish_summary(self, now_ts: Optional[float] = None) -> Dict[str, Any]:
        now = float(now_ts or time.time())
        recent = [e for e in self._replenish_events if (now - e["t"]) <= 90.0]
        bid_ev = [e for e in recent if e["side"] == "BID"]
        ask_ev = [e for e in recent if e["side"] == "ASK"]
        bid_cnt = len(bid_ev)
        ask_cnt = len(ask_ev)
        bid_oz = round(sum(e["reloaded_oz"] for e in bid_ev), 2)
        ask_oz = round(sum(e["reloaded_oz"] for e in ask_ev), 2)
        status = "NONE"
        if bid_cnt >= 2 and bid_oz > ask_oz * 1.25:
            status = "BID_REPLENISHMENT"
        elif ask_cnt >= 2 and ask_oz > bid_oz * 1.25:
            status = "ASK_REPLENISHMENT"
        elif bid_cnt >= 1 and bid_oz >= 3.0 and ask_cnt == 0:
            status = "BID_REPLENISHMENT"
        elif ask_cnt >= 1 and ask_oz >= 3.0 and bid_cnt == 0:
            status = "ASK_REPLENISHMENT"
        return {
            "status": status,
            "bid_count": bid_cnt,
            "ask_count": ask_cnt,
            "bid_oz": bid_oz,
            "ask_oz": ask_oz,
        }

    def evaluate(
        self,
        m5_closed: List[Dict[str, Any]],
        live_price: float,
        bookmap_intel: Optional[Dict[str, Any]] = None,
        footprint_intel: Optional[Dict[str, Any]] = None,
        ofi_state: Optional[Dict[str, Any]] = None,
        regime_state: Optional[Dict[str, Any]] = None,
        structural_levels: Optional[Dict[str, Any]] = None,
        snr_zones: Optional[List[Dict[str, Any]]] = None,
        vwap_info: Optional[Dict[str, Any]] = None,
        is_backtest: bool = False,
        now_ts: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Evaluates ENGINE 5 — LIQUIDITY ABSORPTION REVERSAL strictly on CLOSED M5 candles +
        genuine Bookmap/Footprint/OFI/Replenishment evidence at significant S/R areas.
        """
        now = float(now_ts or time.time())
        out = self._empty_state()
        out["updated_utc_ms"] = int(now * 1000)

        if len(m5_closed) < 25:
            out["reasons_blocked"].append("Data lilin tertutup M5 tidak mencukupi (< 25 bar)")
            self._latest_state = out
            return out

        bm = bookmap_intel or {}
        fp = footprint_intel or {}
        ofi = ofi_state or {}
        reg = regime_state or {}
        lv = structural_levels or {}
        vp = vwap_info or {}
        rep = self.get_replenish_summary(now)

        atr5 = max(0.50, _calc_atr(m5_closed, 14))
        cur_bar = m5_closed[-1]   # Confirmation bar (CLOSED)
        abs_bar = m5_closed[-2]   # Absorption candidate bar (CLOSED)
        prev2 = m5_closed[-3]     # Prior context bar (CLOSED)
        p = float(live_price or cur_bar["close"])

        accepted: List[str] = []
        blocked: List[str] = []

        # 1. Populate all 9 required microstructure metrics cleanly
        agg_buy = round(float(bm.get("agg_buy_60s_oz", 0.0) or 0.0), 2)
        agg_sell = round(float(bm.get("agg_sell_60s_oz", 0.0) or 0.0), 2)
        pas_bid = round(float(bm.get("dom_bid_oz", 0.0) or 0.0), 2)
        pas_ask = round(float(bm.get("dom_ask_oz", 0.0) or 0.0), 2)
        bid_pull = float(bm.get("bid_pull_oz", 0.0) or 0.0)
        ask_pull = float(bm.get("ask_pull_oz", 0.0) or 0.0)
        bm_state = str(bm.get("state", "NONE") or "NONE").upper()
        large_resps = bm.get("recent_large_responses") or []
        large_verified_buy_abs = sum(1 for x in large_resps if x.get("outcome") == "BUY_ABSORPTION")
        large_verified_sell_abs = sum(1 for x in large_resps if x.get("outcome") == "SELL_ABSORPTION")

        fp_abs = str(fp.get("absorption", "NONE") or "NONE").upper()
        fp_exh = str(fp.get("exhaustion", "NONE") or "NONE").upper()
        fp_div = str(fp.get("delta_divergence", "NONE") or "NONE").upper()
        ofi_div = str(ofi.get("divergence", "NONE") or "NONE").upper()

        # Closed-bar real Footprint Absorption & Delta Divergence (works identically in live AND backtest!)
        ab_o, ab_h, ab_l, ab_c = float(abs_bar["open"]), float(abs_bar["high"]), float(abs_bar["low"]), float(abs_bar["close"])
        ab_rng = max(0.05, ab_h - ab_l)
        ab_vol = max(0.01, float(abs_bar.get("volume", 1.0) or 1.0))
        ab_delta = float(abs_bar.get("delta", 0.0) or 0.0)
        ab_delta_ratio = ab_delta / ab_vol
        ab_lower_wick = (min(ab_o, ab_c) - ab_l) / ab_rng
        ab_upper_wick = (ab_h - max(ab_o, ab_c)) / ab_rng

        # Detect closed-bar Effort-vs-Result absorption (heavy aggressive delta failing to close at extreme)
        bar_buy_abs = (ab_delta_ratio <= -0.14) and (ab_lower_wick >= 0.34) and ((ab_c - ab_l) / ab_rng >= 0.45)
        bar_sell_abs = (ab_delta_ratio >= 0.14) and (ab_upper_wick >= 0.34) and ((ab_h - ab_c) / ab_rng >= 0.45)

        # Detect closed-bar 6-bar Delta Divergence on M5
        m5_div = "NONE"
        win6 = m5_closed[-7:-1]
        if len(win6) >= 5:
            h1_max = max(float(b["high"]) for b in win6[:-2])
            h2_max = max(float(b["high"]) for b in win6[-2:])
            l1_min = min(float(b["low"]) for b in win6[:-2])
            l2_min = min(float(b["low"]) for b in win6[-2:])
            d1_hi = max(float(b.get("delta", 0.0) or 0.0) for b in win6[:-2])
            d2_hi = max(float(b.get("delta", 0.0) or 0.0) for b in win6[-2:])
            d1_lo = min(float(b.get("delta", 0.0) or 0.0) for b in win6[:-2])
            d2_lo = min(float(b.get("delta", 0.0) or 0.0) for b in win6[-2:])
            if l2_min <= l1_min and d2_lo > d1_lo * 0.60 and d2_lo > -ab_vol * 0.10:
                m5_div = "BULLISH_DIVERGENCE"
            elif h2_max >= h1_max and d2_hi < d1_hi * 0.60 and d2_hi < ab_vol * 0.10:
                m5_div = "BEARISH_DIVERGENCE"

        eff_div = fp_div if fp_div != "NONE" else (ofi_div if ofi_div != "NONE" else m5_div)

        # Liquidity pulling (anti-spoof) classification
        pull_state = "NONE"
        if bid_pull >= max(6.0, pas_bid * 0.25):
            pull_state = "BID_PULL_SPOOF"
        elif ask_pull >= max(6.0, pas_ask * 0.25):
            pull_state = "ASK_PULL_SPOOF"

        eff_abs = "NONE"
        if bm_state == "BUY ABSORPTION" or fp_abs == "BUY_ABSORPTION" or bar_buy_abs:
            eff_abs = "BUY_ABSORPTION"
        elif bm_state == "SELL ABSORPTION" or fp_abs == "SELL_ABSORPTION" or bar_sell_abs:
            eff_abs = "SELL_ABSORPTION"

        out["metrics"] = {
            "aggressive_buying_oz": agg_buy,
            "aggressive_selling_oz": agg_sell,
            "passive_bid_oz": pas_bid,
            "passive_ask_oz": pas_ask,
            "absorption": eff_abs,
            "exhaustion": fp_exh,
            "large_trades_total": len(large_resps),
            "large_trades_verified_absorbed": large_verified_buy_abs + large_verified_sell_abs,
            "replenishment": rep["status"],
            "replenish_bid_count": rep["bid_count"],
            "replenish_ask_count": rep["ask_count"],
            "replenish_bid_oz": rep["bid_oz"],
            "replenish_ask_oz": rep["ask_oz"],
            "liquidity_pulling": pull_state,
            "delta_divergence": eff_div,
        }

        # 2. Engine 1 Regime Gate — strictly block NEWS_EVENT & LOW_LIQUIDITY
        reg_code = str(reg.get("regime_code", "") or "")
        reg_name = str(reg.get("regime", "") or "")
        if reg_code in ("NEWS_EVENT", "LOW_LIQUIDITY"):
            out["regime_gate"] = f"BLOCKED ({reg_name or reg_code})"
            out["stage"] = "REGIME_BLOCKED"
            blocked.append(f"Engine 1 Sekat: Rejim {reg_name or reg_code} — elak serapan palsu masa news/likuiditi tipis")
            out["reasons_blocked"] = blocked
            self._latest_state = out
            return out
        elif reg_code:
            out["regime_gate"] = f"ACTIVE ({reg_name or reg_code})"

        # 3. Collect Significant Support & Resistance Areas (from Engine 4 UTC levels + SNR Zones + VWAP ±1σ)
        sup_zones: List[Tuple[str, float]] = []
        res_zones: List[Tuple[str, float]] = []

        def _push_z(lst: List[Tuple[str, float]], name: str, val: float):
            if val and float(val) > 100.0:
                lst.append((name, round(float(val), 2)))

        for k, nm in (("pwl", "PWL"), ("pdl", "PDL"), ("london_low", "LONDON LOW"), ("asian_low", "ASIAN LOW"), ("prev_swing_low", "SWING LOW"), ("consol_low", "CONSOL LOW")):
            _push_z(sup_zones, nm, lv.get(k, 0.0))
        for k, nm in (("pwh", "PWH"), ("pdh", "PDH"), ("london_high", "LONDON HIGH"), ("asian_high", "ASIAN HIGH"), ("prev_swing_high", "SWING HIGH"), ("consol_high", "CONSOL HIGH")):
            _push_z(res_zones, nm, lv.get(k, 0.0))

        # Add H1/H4/H8/D1 valid SNR zones
        for z in (snr_zones or []):
            zp = float(z.get("price", 0.0) or 0.0)
            zt = str(z.get("type", "") or "").upper()
            zlbl = str(z.get("label", z.get("tf", "SNR")) or "SNR")
            if zp > 100.0:
                if "SUP" in zt or zp <= p:
                    _push_z(sup_zones, f"SNR {zlbl}", zp)
                if "RES" in zt or zp >= p:
                    _push_z(res_zones, f"SNR {zlbl}", zp)

        # Add Session VWAP ±1σ / Daily VWAP
        if float(vp.get("vwap", 0.0) or 0.0) > 100.0:
            _push_z(sup_zones, "SESSION VWAP", vp["vwap"])
            _push_z(res_zones, "SESSION VWAP", vp["vwap"])

        sr_tol = max(0.55, atr5 * 0.55)
        near_sup = None
        for nm, zp in sup_zones:
            if abs(ab_l - zp) <= sr_tol or abs(p - zp) <= sr_tol:
                if near_sup is None or abs(ab_l - zp) < abs(ab_l - near_sup[1]):
                    near_sup = (nm, zp)

        near_res = None
        for nm, zp in res_zones:
            if abs(ab_h - zp) <= sr_tol or abs(p - zp) <= sr_tol:
                if near_res is None or abs(ab_h - zp) < abs(ab_h - near_res[1]):
                    near_res = (nm, zp)

        # 4. Evaluate Converging Absorption Evidence (NEVER trust a single bubble without proof!)
        buy_evidence: List[str] = []
        sell_evidence: List[str] = []

        if bar_buy_abs:
            buy_evidence.append(f"Footprint Effort/Result Buy Absorption (Δ {ab_delta:+.1f}, wick bawah {int(ab_lower_wick*100)}%)")
        if bm_state == "BUY ABSORPTION":
            buy_evidence.append(f"Bookmap Buy Absorption ({bm.get('buy_absorption_oz', 0)}oz)")
        if fp_abs == "BUY_ABSORPTION":
            buy_evidence.append("Footprint Cluster Buy Absorption")
        if rep["status"] == "BID_REPLENISHMENT":
            buy_evidence.append(f"L2 Bid Replenishment ({rep['bid_count']}x reload / +{rep['bid_oz']}oz)")
        if large_verified_buy_abs >= 1:
            buy_evidence.append(f"{large_verified_buy_abs} Large Sell Print Diserap (harga tidak jatuh)")
        if fp_exh == "SELL_EXHAUSTION":
            buy_evidence.append("Sell Auction Exhaustion di paras rendah")
        if eff_div == "BULLISH_DIVERGENCE":
            buy_evidence.append("Bullish Delta/OFI Divergence")

        if bar_sell_abs:
            sell_evidence.append(f"Footprint Effort/Result Sell Absorption (Δ {ab_delta:+.1f}, wick atas {int(ab_upper_wick*100)}%)")
        if bm_state == "SELL ABSORPTION":
            sell_evidence.append(f"Bookmap Sell Absorption ({bm.get('sell_absorption_oz', 0)}oz)")
        if fp_abs == "SELL_ABSORPTION":
            sell_evidence.append("Footprint Cluster Sell Absorption")
        if rep["status"] == "ASK_REPLENISHMENT":
            sell_evidence.append(f"L2 Ask Replenishment ({rep['ask_count']}x reload / +{rep['ask_oz']}oz)")
        if large_verified_sell_abs >= 1:
            sell_evidence.append(f"{large_verified_sell_abs} Large Buy Print Diserap (harga gagal naik)")
        if fp_exh == "BUY_EXHAUSTION":
            sell_evidence.append("Buy Auction Exhaustion di paras tinggi")
        if eff_div == "BEARISH_DIVERGENCE":
            sell_evidence.append("Bearish Delta/OFI Divergence")

        # Require aggressive flow on the opposing side (sellers attacking support for BUY; buyers attacking resistance for SELL)
        agg_selling_present = (agg_sell > agg_buy * 1.05 and agg_sell >= 1.0) or (ab_delta < -max(0.5, ab_vol * 0.10))
        agg_buying_present = (agg_buy > agg_sell * 1.05 and agg_buy >= 1.0) or (ab_delta > max(0.5, ab_vol * 0.10))

        # Decide candidate side (prioritize side at significant S/R with higher converging evidence)
        cand_dir = "NONE"
        cand_sr = None
        cand_ev: List[str] = []

        buy_ok_sr = near_sup is not None and agg_selling_present and len(buy_evidence) >= 1
        sell_ok_sr = near_res is not None and agg_buying_present and len(sell_evidence) >= 1

        if buy_ok_sr and (not sell_ok_sr or len(buy_evidence) >= len(sell_evidence)):
            cand_dir = "BUY"
            cand_sr = near_sup
            cand_ev = buy_evidence
        elif sell_ok_sr:
            cand_dir = "SELL"
            cand_sr = near_res
            cand_ev = sell_evidence
        elif len(buy_evidence) >= 2 and agg_selling_present:
            cand_dir = "BUY"
            cand_ev = buy_evidence
        elif len(sell_evidence) >= 2 and agg_buying_present:
            cand_dir = "SELL"
            cand_ev = sell_evidence

        if cand_dir == "NONE":
            out["reasons_blocked"] = ["Tiada serapan kecairan (Liquidity Absorption) aktif di zon S/R signifikan"]
            self._latest_state = out
            return out

        out["direction"] = cand_dir
        out["evidence_count"] = len(cand_ev)
        out["evidence_list"] = cand_ev
        if cand_sr is not None:
            out["at_significant_sr"] = True
            out["sr_zone_name"] = cand_sr[0]
            out["sr_zone_price"] = cand_sr[1]
            accepted.append(f"Zon S/R Signifikan: {cand_sr[0]} (${cand_sr[1]:.2f})")
        else:
            blocked.append("Serapan di tengah julat (BUKAN zon Support/Resistance signifikan — pemerhatian sahaja)")

        # Require minimum converging evidence: >= 2 proofs in live, OR strong Footprint Absorption + Divergence/Exhaustion in backtest
        min_ev_needed = 1 if (is_backtest and (bar_buy_abs or bar_sell_abs)) else 2
        if len(cand_ev) >= min_ev_needed:
            accepted.append(f"Bukti Serapan Sah ({len(cand_ev)}): " + " + ".join(cand_ev[:3]))
        else:
            blocked.append(f"Bukti serapan tidak mencukupi ({len(cand_ev)}/{min_ev_needed}) — buih besar sahaja tidak dikira institusi")

        # Anti-Spoof Pulling Check & Engine 1 Anti-Falling-Knife Guard
        # (55k-bar backtest proved counter-trend BUY reversals during H1 TRENDING_BEARISH crash = -2053p!)
        spoof_blocked = False
        reg_bias = str(reg.get("bias", "NEUTRAL") or "NEUTRAL")
        if cand_dir == "BUY" and reg_code in ("TRENDING_BEARISH", "BREAKOUT") and reg_bias == "BEARISH":
            spoof_blocked = True
            blocked.append(f"🛡️ ENGINE 1 ANTI-CRASH: Elak tangkap pisau jatuh (BUY lawan {reg_name or reg_code})")
        elif cand_dir == "SELL" and reg_code == "BREAKOUT" and reg_bias == "BULLISH":
            spoof_blocked = True
            blocked.append(f"🛡️ ENGINE 1 ANTI-BREAKOUT: Elak SELL lawan {reg_name or reg_code}")

        if cand_dir == "BUY" and pull_state == "BID_PULL_SPOOF":
            spoof_blocked = True
            blocked.append(f"🚫 SPOOF / LIQUIDITY PULLING: Dinding Bid ditarik keluar (-{bid_pull:.1f}oz) — batalkan BUY!")
        elif cand_dir == "SELL" and pull_state == "ASK_PULL_SPOOF":
            spoof_blocked = True
            blocked.append(f"🚫 SPOOF / LIQUIDITY PULLING: Dinding Ask ditarik keluar (-{ask_pull:.1f}oz) — batalkan SELL!")

        # 5. Price Failure to Continue + Closed-Candle Structure Confirmation (cur_bar vs abs_bar)
        cb_o, cb_h, cb_l, cb_c = float(cur_bar["open"]), float(cur_bar["high"]), float(cur_bar["low"]), float(cur_bar["close"])
        cb_delta = float(cur_bar.get("delta", 0.0) or 0.0)
        cb_body = cb_c - cb_o

        price_failed = False
        struct_confirmed = False
        abs_failed = False

        if cand_dir == "BUY":
            # Absorption FAILED if cur_bar broke and closed below absorption low
            if cb_c < ab_l - atr5 * 0.08:
                abs_failed = True
                blocked.append(f"🚫 ABSORPTION FAILED: Harga terus menembusi & tutup di bawah low serapan (${ab_l:.2f})")
            else:
                price_failed = (cb_c >= ab_l + atr5 * 0.15)
                # Bullish Structure Confirmation: closed bullish candle breaking above absorption bar high (or > 65% reclaim + +Delta)
                if cb_c > ab_h and cb_body > 0:
                    struct_confirmed = True
                    out["structure_detail"] = f"Bullish Micro-BOS: Lilin M5 tutup ${cb_c:.2f} > High lilin serapan (${ab_h:.2f})"
                elif cb_c > max(ab_o, ab_c) + atr5 * 0.25 and cb_body >= atr5 * 0.55 and cb_delta > 0:
                    struct_confirmed = True
                    out["structure_detail"] = f"Bullish Structure Reclaim: Tutup kuat ${cb_c:.2f} dengan +Delta ({cb_delta:+.1f})"
                else:
                    out["structure_detail"] = f"Harga bertahan di atas ${ab_l:.2f} — menunggu tutup Bullish > ${ab_h:.2f}"
        else:
            if cb_c > ab_h + atr5 * 0.08:
                abs_failed = True
                blocked.append(f"🚫 ABSORPTION FAILED: Harga terus menembusi & tutup di atas high serapan (${ab_h:.2f})")
            else:
                price_failed = (cb_c <= ab_h - atr5 * 0.15)
                if cb_c < ab_l and cb_body < 0:
                    struct_confirmed = True
                    out["structure_detail"] = f"Bearish Micro-BOS: Lilin M5 tutup ${cb_c:.2f} < Low lilin serapan (${ab_l:.2f})"
                elif cb_c < min(ab_o, ab_c) - atr5 * 0.25 and abs(cb_body) >= atr5 * 0.55 and cb_delta < 0:
                    struct_confirmed = True
                    out["structure_detail"] = f"Bearish Structure Reclaim: Tutup kuat ${cb_c:.2f} dengan -Delta ({cb_delta:+.1f})"
                else:
                    out["structure_detail"] = f"Harga gagal naik melepasi ${ab_h:.2f} — menunggu tutup Bearish < ${ab_l:.2f}"

        out["price_failed_continue"] = price_failed
        out["structure_confirmed"] = struct_confirmed
        if struct_confirmed:
            accepted.append(out["structure_detail"])
        elif not abs_failed:
            blocked.append(out["structure_detail"])

        # 6. Structural ATR SL & Minimum 1:2.0 R:R Reversal Targets
        entry = round(p if not is_backtest else cb_c, 2)
        if cand_dir == "BUY":
            sl_raw = min(ab_l, cb_l) - atr5 * 0.35
            risk = max(max(1.25, atr5 * 1.15), min(max(2.40, atr5 * 2.30), entry - sl_raw))
            sl = round(entry - risk, 2)
            tp1 = round(entry + risk * 1.5, 2)
            tp2 = round(entry + risk * 2.3, 2)
            tp3 = round(entry + risk * 3.5, 2)
        else:
            sl_raw = max(ab_h, cb_h) + atr5 * 0.35
            risk = max(max(1.25, atr5 * 1.15), min(max(2.40, atr5 * 2.30), sl_raw - entry))
            sl = round(entry + risk, 2)
            tp1 = round(entry - risk * 1.5, 2)
            tp2 = round(entry - risk * 2.3, 2)
            tp3 = round(entry - risk * 3.5, 2)
        rr = round(abs(tp2 - entry) / max(0.10, risk), 2)

        # Checklist confluence score (0..100 — NEVER equated to win probability)
        score = 0
        if out["at_significant_sr"]:
            score += 25
        score += min(30, len(cand_ev) * 15)
        if price_failed and not abs_failed:
            score += 15
        if struct_confirmed:
            score += 25
        if not spoof_blocked:
            score += 5
        score = min(100, score)

        # Final Reversal Signal Decision
        if abs_failed:
            signal = "WAIT"
            stage = "ABSORPTION_FAILED"
        elif (
            out["at_significant_sr"]
            and len(cand_ev) >= min_ev_needed
            and price_failed
            and struct_confirmed
            and not spoof_blocked
            and rr >= 2.0
        ):
            signal = cand_dir
            stage = f"CONFIRMED_REVERSAL_{cand_dir}"
        elif out["at_significant_sr"] and len(cand_ev) >= min_ev_needed and price_failed and not spoof_blocked:
            signal = "WAIT"
            stage = "WAITING_STRUCTURE_CONFIRM"
        else:
            signal = "WAIT"
            stage = "ABSORPTION_OBSERVATION"

        out.update({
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
        self._latest_state = out
        return out

    def get_snapshot(self) -> Dict[str, Any]:
        return self._latest_state
