"""
institutional_risk_martingale_engine.py — v198.0
GRINGGO ORDER FLOW AI PRO — Central Backend Risk Controller, Emergency Kill Switch,
Independent Strategy Scanner Toggles, Configurable Large Lot Detector & Optional
Controlled Martingale Layer Engine (DISABLED BY DEFAULT).
"""
from __future__ import annotations

import copy
import json
import os
import threading
import time
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

_LOCK = threading.RLock()
_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "institutional_control_config.json")
_MYT = timezone(timedelta(hours=8))

LARGE_LOT_BANDS = (10, 20, 30, 50, 75, 100)
MARTINGALE_MODES = ("FIXED_LOT", "CONTROLLED_MULTIPLIER", "ATR_DISTANCE", "STRUCTURE_BASED")

DEFAULT_STRATEGY_TOGGLES: Dict[str, bool] = {
    "ai_snr_sniper": True,             # ELITE PF 4.29: AI Precision SNR Sniper (H1/H4/D1 + Double-Wick)
    "snd_4pattern": True,              # ELITE PF 2.17: SND 4-Corak (RBR · DBR · DBD · RBD + Liquidity)
    "smc_crt_fvg": True,               # ELITE PF 1.92: SMC CRT+FVG Reversal (M15 -> M5)
    "sop_gringgo_mtf": True,           # LIVE PF 10.19: SOP Gringgo MTF (H1 -> M15 -> M5)
    "sweep_mean_reversion": True,      # Liquidity Sweep & Mean Reversion
    "marubozu_ob": True,               # PASS PF 1.26: Marubozu Displacement + Order Block
    "session_breakouts": True,         # PASS PF 1.43-1.63: Asian Box · PDH/PDL · ORB 9AM · NY Silver Bullet
    "ma_fractal_vp": True,             # PASS PF 1.18-1.22: MA Fractal & Volume Profile Escape
    "donchian_55_turtle": True,        # v209.0 CHAMPION (2yr +7,165p | PF 1.49 | OOS PF 1.37): H1 Donchian 55 Turtle
    "h1_bsl_ssl_sweep": True,          # v209.0 ELITE (2yr +1,476p | WR 59.7% | PF 1.42): H1 BSL/SSL Sweep With-Trend
    "cmf20_smart_flow": True,          # v210.0 CHAMPION #1 (2yr +7,637p | WR 60.5% | PF 1.65): H1 CMF(20) Smart Money Flow
    "aroon25_ignition": True,          # v210.0 CHAMPION #2 (2yr +7,865p | WR 57.9% | PF 1.41): H1 Aroon(25) Trend Ignition
    "donchian_20_h4": True,            # v210.0 CHAMPION #3 (2yr +4,271p | WR 59.1% | PF 1.49): H4 Donchian 20 Turtle Swing
    "cmf20_smart_flow_h4": True,       # v211.0 SUPER-CHAMPION #1 (2yr +4,728p | WR 63.7% | PF 1.75 | OOS PF 1.56): H4 CMF20
    "elder_force13_h1": True,          # v211.0 CHAMPION (2yr +7,480p | WR 57.7% | PF 1.41 | OOS PF 1.27): H1 Elder Force 13
    "mfi14_flow_h1": True,             # v211.0 CHAMPION (2yr +5,803p | WR 55.6% | PF 1.33 | OOS PF 1.27): H1 MFI14 Flow
    "ad_line_swing_h4": True,          # v213.0 ALL-TIME #1 MEGA-CHAMPION (2yr WR 69.4% | PF 2.16 | OOS PF 2.45): H4 AD-Line+CMF+ADX
    "arms_emv14_h1": True,             # v212.0 CHAMPION (2yr +6,539p | WR 57.1% | OOS PF 1.41): H1 Arms EMV14
    "sharpe_mom_h1": True,             # v213.0 RECORD #1 NET (2yr +10,221p | Ret/DD 13.6x | OOS PF 1.61): H1 Sharpe-Momentum+H4
    "chaikin_osc_h4": True,            # v213.0 MEGA-CHAMPION (2yr +6,118p | WR 63.2% | PF 1.85 | OOS PF 1.88): H4 Chaikin Osc
    "klinger_kvo_h1": True,            # v217.0 RECORD Ret/DD 14.2x (2yr +9,181p | WR 64.9% | PF 1.86 | DD 649p): H1 GainToPain+KVO+H4
    "twiggs_mf21_h4": True,            # v217.0 RECORD OOS PF 3.08 (2yr +5,182p | WR 66.7% | PF 2.09): H4 Twiggs MF+IntradayInt21
    "kaufman_er14_h1": True,           # v214.0 FRACTAL MEGA (2yr +9,234p | WR 60.8% | PF 1.75 | OOS PF 1.61): H1 Kaufman ER(14)+H4
    "keltner_tmf_h4": True,            # v214.0 MEGA-CHAMPION (2yr +5,739p | WR 62.2% | PF 1.81 | OOS PF 1.57): H4 Keltner+Twiggs MF
    "pvi_mom_h4": True,                # v215.0 MEGA-CHAMPION (2yr +6,050p | WR 62.5% | PF 1.82 | OOS PF 1.76 | DD 898p): H4 PVI
    "nvi_smart_h4": True,              # v216.0 DUAL-SYNC (2yr +4,951p | PF 1.79 | OOS +2,293p PF 2.07 | DD 886p): H4 PVI+NVI Sync
    "zscore_mom20_h4": True,           # v215.0 STATISTICAL (2yr +5,366p | WR 64.7% | PF 1.87 | OOS PF 1.47): H4 Z-Score(20)
    "linreg_ch_tmf_h4": True,          # v216.0 RECORD H4 OOS NET (2yr +6,457p | PF 2.01 | OOS +2,896p PF 2.41): H4 LinReg 1.5s+TMF
    "ehlers_fisher_h1": True,          # v217.0 RECORD H1 PF 2.06 (2yr +7,358p | WR 64.6% | OOS PF 1.86 | DD 752p): H1 Fisher+KVO+H4
    "clv_pressure_h1": True,           # v216.0 LOWEST DD 564p (2yr +2,929p | PF 1.68 | OOS PF 2.39): H1 CLV Close-Dominance
    "skewness_h4": True,               # v217.0 RECORD H4 DD 572p (2yr +3,528p | WR 63.3% | PF 2.01 | OOS PF 2.49): H4 Skewness(14)
    "spearman_rank_h4": True,          # v217.0 GOD-TIER DNA (2yr +4,049p | WR 65.6% | PF 1.91 | OOS PF 2.32): H4 Spearman Rank(15)
    "omega_ratio_h4": True,            # v217.0 GOD-TIER DNA (2yr +4,914p | WR 64.0% | PF 1.90 | DD 742p 6.6x): H4 Omega Ratio(14)
    "bookmap_ai_sniper": True,         # v218.0 BOOKMAP AI PRO >=80/100 (Backtest WR 83.3% | PF 7.80 | DD 43p): Ultra-Confluence M5+H1
    # v207.0 Backtest Audit: OFF by default (PF < 0.85); Admin can re-enable anytime
    "institutional_smc_wyckoff": False, # Backtest PF 0.76 — OFF default
    "cta_squeeze": False,               # Backtest PF 0.84 — OFF default
    "ml_smc_knn": False,                # Backtest PF 0.07 — OFF default (Chart overlay stays available)
    "harmonic_prz": False,              # Backtest PF 0.04 — OFF default (Chart overlay stays available)
    "legacy_ai_precision_v89": False,   # v207.2: Legacy Eng 8/9 Backtest PF 0.87 — OFF default (replaced by aisnr_ PF 4.29 & sopmtf_)
    "legacy_lilin_snr": False,          # v216.1: Legacy ln_ LILIN SNR (Live WR 25% PF 0.22, -180p) — OFF default (replaced by aisnr_ + Harami)
    "legacy_cluster": False,            # v217.1: Legacy cl_ CLUSTER (Live 0W/2L -150p, no LN confirmation) — OFF default (s5m_ uses Cluster at 100% WR)
    "vp_escape_h1": False,              # v217.1: vpe1_ VP ESCAPE H1 (2-day live 0W/2L -472.3p giant SL 228-244p) — OFF default
}

_CONFIG_SCHEMA_VERSION = 217
_MIGRATE_OFF_SCANNERS = (
    "institutional_smc_wyckoff",
    "cta_squeeze",
    "ml_smc_knn",
    "harmonic_prz",
    "legacy_ai_precision_v89",
    "legacy_lilin_snr",
    "legacy_cluster",
    "vp_escape_h1",
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "ai_enabled": True,
    "auto_trade_enabled": False,       # Always OFF by default; DEV_DISABLE_LIVE_AUTOTRADE also enforced
    "kill_switch_active": False,       # 1-click Emergency Kill Switch
    "large_lot_min_band": 20,          # Configurable: 10 | 20 | 30 | 50 | 75 | 100 lots
    "risk": {
        "risk_per_trade_pct": 0.50,
        "max_daily_loss_pct": 2.00,
        "max_weekly_loss_pct": 5.00,
        "max_drawdown_pct": 8.00,
        "max_open_trades": 3,
        "max_spread": 0.85,
        "max_slippage": 0.50,
        "pre_news_min": 15,
        "post_news_min": 15,
        "min_margin_level_pct": 300.0,
    },
    "martingale": {
        "enabled": False,              # MANDATORY: DISABLED BY DEFAULT
        "mode": "FIXED_LOT",           # FIXED_LOT | CONTROLLED_MULTIPLIER | ATR_DISTANCE | STRUCTURE_BASED
        "max_layers": 3,               # Default 3, hard cap 1..5
        "initial_lot": 0.01,
        "multiplier": 1.00,            # Default 1.0 (no auto lot escalation), hard cap 1.0..1.5
        "layer_distance_pts": 25.0,    # 25 points ($2.50) or ATR-based
        "max_basket_loss_usd": 50.0,
        "max_total_lots": 0.10,
        "basket_tp_usd": 25.0,
        "basket_be_trigger_usd": 12.0,
        "max_holding_hours": 12.0,
        "emergency_basket_close": True,
    },
    "scanners": copy.deepcopy(DEFAULT_STRATEGY_TOGGLES),
    "audit_log": [],
}

_STATE: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)


def _now_myt_str() -> str:
    return datetime.now(tz=_MYT).strftime("%Y-%m-%d %H:%M:%S MYT")


def _deep_merge(base: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (incoming or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _sanitize_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    c = _deep_merge(DEFAULT_CONFIG, cfg)
    c["ai_enabled"] = bool(c.get("ai_enabled", True))
    c["auto_trade_enabled"] = bool(c.get("auto_trade_enabled", False))
    c["kill_switch_active"] = bool(c.get("kill_switch_active", False))

    band = int(c.get("large_lot_min_band", 20) or 20)
    c["large_lot_min_band"] = band if band in LARGE_LOT_BANDS else 20

    r = c["risk"]
    r["risk_per_trade_pct"] = round(max(0.10, min(2.00, float(r.get("risk_per_trade_pct", 0.50)))), 2)
    r["max_daily_loss_pct"] = round(max(0.50, min(10.0, float(r.get("max_daily_loss_pct", 2.00)))), 2)
    r["max_weekly_loss_pct"] = round(max(1.00, min(20.0, float(r.get("max_weekly_loss_pct", 5.00)))), 2)
    r["max_drawdown_pct"] = round(max(2.00, min(30.0, float(r.get("max_drawdown_pct", 8.00)))), 2)
    r["max_open_trades"] = max(1, min(10, int(r.get("max_open_trades", 3))))
    r["max_spread"] = round(max(0.20, min(2.50, float(r.get("max_spread", 0.85)))), 2)
    r["max_slippage"] = round(max(0.10, min(2.00, float(r.get("max_slippage", 0.50)))), 2)
    r["pre_news_min"] = max(0, min(60, int(r.get("pre_news_min", 15))))
    r["post_news_min"] = max(0, min(60, int(r.get("post_news_min", 15))))
    r["min_margin_level_pct"] = round(max(150.0, min(2000.0, float(r.get("min_margin_level_pct", 300.0)))), 1)

    m = c["martingale"]
    m["enabled"] = bool(m.get("enabled", False))
    mode = str(m.get("mode", "FIXED_LOT") or "FIXED_LOT").upper()
    m["mode"] = mode if mode in MARTINGALE_MODES else "FIXED_LOT"
    m["max_layers"] = max(1, min(5, int(m.get("max_layers", 3))))
    m["initial_lot"] = round(max(0.01, min(1.00, float(m.get("initial_lot", 0.01)))), 2)
    m["multiplier"] = round(max(1.00, min(1.50, float(m.get("multiplier", 1.00)))), 2)
    m["layer_distance_pts"] = round(max(10.0, min(200.0, float(m.get("layer_distance_pts", 25.0)))), 1)
    m["max_basket_loss_usd"] = round(max(10.0, min(2000.0, float(m.get("max_basket_loss_usd", 50.0)))), 2)
    m["max_total_lots"] = round(max(0.01, min(5.00, float(m.get("max_total_lots", 0.10)))), 2)
    m["basket_tp_usd"] = round(max(5.0, min(5000.0, float(m.get("basket_tp_usd", 25.0)))), 2)
    m["basket_be_trigger_usd"] = round(max(2.0, min(2000.0, float(m.get("basket_be_trigger_usd", 12.0)))), 2)
    m["max_holding_hours"] = round(max(1.0, min(72.0, float(m.get("max_holding_hours", 12.0)))), 1)
    m["emergency_basket_close"] = bool(m.get("emergency_basket_close", True))

    sc = c["scanners"]
    for k, dv in DEFAULT_STRATEGY_TOGGLES.items():
        sc[k] = bool(sc.get(k, dv))

    if not isinstance(c.get("audit_log"), list):
        c["audit_log"] = []
    c["audit_log"] = c["audit_log"][-50:]
    return c


def _load_state() -> None:
    global _STATE
    with _LOCK:
        try:
            if os.path.exists(_CONFIG_PATH):
                with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                prev_ver = int(raw.get("config_schema_version", 0) or 0)
                _STATE = _sanitize_config(raw)
                # v216.1: One-time migration for older server configs so backtest-failing legacy scanners default OFF
                if prev_ver < _CONFIG_SCHEMA_VERSION:
                    for sk in _MIGRATE_OFF_SCANNERS:
                        _STATE["scanners"][sk] = False
                    _STATE["config_schema_version"] = _CONFIG_SCHEMA_VERSION
                    _save_state()
                else:
                    _STATE["config_schema_version"] = prev_ver
                return
        except Exception:
            pass
        _STATE = _sanitize_config(DEFAULT_CONFIG)
        _STATE["config_schema_version"] = _CONFIG_SCHEMA_VERSION


def _save_state() -> None:
    with _LOCK:
        try:
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(_STATE, f, indent=2)
        except Exception:
            pass


_load_state()


def get_control_config() -> Dict[str, Any]:
    with _LOCK:
        return copy.deepcopy(_STATE)


def get_public_status() -> Dict[str, Any]:
    """Read-only summary safe to broadcast in WebSocket snapshots."""
    with _LOCK:
        sc = _STATE.get("scanners", {})
        return {
            "ai_enabled": bool(_STATE.get("ai_enabled", True)),
            "kill_switch_active": bool(_STATE.get("kill_switch_active", False)),
            "large_lot_min_band": int(_STATE.get("large_lot_min_band", 20)),
            "max_spread": float(_STATE["risk"]["max_spread"]),
            "martingale_enabled": bool(_STATE["martingale"]["enabled"]),
            "martingale_mode": str(_STATE["martingale"]["mode"]),
            "martingale_max_layers": int(_STATE["martingale"]["max_layers"]),
            "scanners_enabled": sum(1 for v in sc.values() if v),
            "scanners_total": len(sc),
        }


def is_scanner_enabled(scanner_key: str) -> bool:
    with _LOCK:
        if not _STATE.get("ai_enabled", True):
            return False
        return bool(_STATE.get("scanners", {}).get(scanner_key, True))


def update_control_config(patch: Dict[str, Any], actor: str = "admin") -> Dict[str, Any]:
    global _STATE
    with _LOCK:
        before = copy.deepcopy(_STATE)
        merged = _deep_merge(before, patch or {})
        cleaned = _sanitize_config(merged)

        # Build concise audit summary
        changes: List[str] = []
        for top_k in ("ai_enabled", "auto_trade_enabled", "kill_switch_active", "large_lot_min_band"):
            if before.get(top_k) != cleaned.get(top_k):
                changes.append(f"{top_k}: {before.get(top_k)} -> {cleaned.get(top_k)}")
        for sec in ("risk", "martingale", "scanners"):
            for k, v in cleaned[sec].items():
                if before[sec].get(k) != v:
                    changes.append(f"{sec}.{k}: {before[sec].get(k)} -> {v}")

        if changes:
            cleaned["audit_log"].append({
                "time": _now_myt_str(),
                "actor": str(actor or "admin"),
                "summary": "; ".join(changes[:6]) + (f" (+{len(changes)-6} lagi)" if len(changes) > 6 else ""),
            })
            cleaned["audit_log"] = cleaned["audit_log"][-50:]

        _STATE = cleaned
        _save_state()
        return copy.deepcopy(_STATE)


def set_kill_switch(active: bool, actor: str = "admin", reason: str = "") -> Dict[str, Any]:
    global _STATE
    with _LOCK:
        _STATE["kill_switch_active"] = bool(active)
        if active:
            _STATE["auto_trade_enabled"] = False
            _STATE["martingale"]["enabled"] = False
        _STATE["audit_log"].append({
            "time": _now_myt_str(),
            "actor": str(actor or "admin"),
            "summary": f"EMERGENCY KILL SWITCH -> {'AKTIF (SEMUA AUTO-TRADE DISEKAT)' if active else 'DIBUKA'}" + (f" ({reason})" if reason else ""),
        })
        _STATE["audit_log"] = _STATE["audit_log"][-50:]
        _save_state()
        return copy.deepcopy(_STATE)


def calculate_risk_position_size(
    equity_usd: Optional[float],
    risk_pct: Optional[float],
    entry_price: float,
    stop_loss: float,
    tick_size: float = 0.01,
    tick_value: Optional[float] = 1.0,
    min_lot: float = 0.01,
    max_lot: float = 10.0,
    vol_step: float = 0.01,
) -> Dict[str, Any]:
    """
    Central risk-based position sizing.
    Blocks automated execution if equity or tick_value is unavailable or SL distance is invalid.
    """
    if equity_usd is None or float(equity_usd) <= 0.0:
        return {"ok": False, "lot": 0.0, "reason": "Ekuiti akaun tidak tersedia — pelaksanaan disekat"}
    if tick_value is None or float(tick_value) <= 0.0 or tick_size <= 0.0:
        return {"ok": False, "lot": 0.0, "reason": "Tick value broker tidak tersedia — pelaksanaan disekat"}
    sl_dist = abs(float(entry_price) - float(stop_loss))
    if sl_dist < 0.50:
        return {"ok": False, "lot": 0.0, "reason": f"Jarak SL terlalu kecil (${sl_dist:.2f})"}

    cfg = get_control_config()
    rp = float(risk_pct if risk_pct is not None else cfg["risk"]["risk_per_trade_pct"])
    rp = max(0.10, min(2.00, rp))
    risk_usd = float(equity_usd) * (rp / 100.0)
    usd_per_price_unit_per_lot = float(tick_value) / float(tick_size)
    raw_lot = risk_usd / max(1e-6, sl_dist * usd_per_price_unit_per_lot)
    step = max(0.01, float(vol_step))
    stepped = round(int(raw_lot / step) * step, 2)
    final_lot = max(float(min_lot), min(float(max_lot), stepped))
    return {
        "ok": True,
        "lot": round(final_lot, 2),
        "risk_usd": round(risk_usd, 2),
        "risk_pct": rp,
        "sl_dist": round(sl_dist, 2),
        "reason": "OK",
    }


def validate_execution_gate(
    spread: float,
    open_trades: int = 0,
    daily_loss_pct: float = 0.0,
    weekly_loss_pct: float = 0.0,
    drawdown_pct: float = 0.0,
    news_blocked: bool = False,
    data_stale: bool = False,
    margin_level_pct: float = 1000.0,
    dev_lock: bool = True,
) -> Tuple[bool, List[str]]:
    """Backend execution risk controller — EVERY automated trade must pass this gate."""
    cfg = get_control_config()
    r = cfg["risk"]
    blocks: List[str] = []
    if dev_lock:
        blocks.append("DEV_DISABLE_LIVE_AUTOTRADE aktif (mod ujian selamat)")
    if cfg["kill_switch_active"]:
        blocks.append("EMERGENCY KILL SWITCH AKTIF — semua dagangan disekat")
    if not cfg["ai_enabled"]:
        blocks.append("AI Engine dimatikan oleh Admin")
    if not cfg["auto_trade_enabled"]:
        blocks.append("Auto-Trade dimatikan dalam Admin Control Center")
    if float(spread or 0.0) > float(r["max_spread"]):
        blocks.append(f"Spread ${float(spread):.2f} melebihi had ${r['max_spread']:.2f}")
    if int(open_trades) >= int(r["max_open_trades"]):
        blocks.append(f"Had posisi terbuka dicapai ({open_trades}/{r['max_open_trades']})")
    if float(daily_loss_pct) >= float(r["max_daily_loss_pct"]):
        blocks.append(f"Had rugi harian dicapai ({daily_loss_pct:.2f}% >= {r['max_daily_loss_pct']:.2f}%)")
    if float(weekly_loss_pct) >= float(r["max_weekly_loss_pct"]):
        blocks.append(f"Had rugi mingguan dicapai ({weekly_loss_pct:.2f}% >= {r['max_weekly_loss_pct']:.2f}%)")
    if float(drawdown_pct) >= float(r["max_drawdown_pct"]):
        blocks.append(f"Had drawdown maksimum dicapai ({drawdown_pct:.2f}% >= {r['max_drawdown_pct']:.2f}%)")
    if news_blocked:
        blocks.append("Sekatan Berita Berimpak Tinggi aktif")
    if data_stale:
        blocks.append("Data pasaran lewat / terputus (stale feed)")
    if float(margin_level_pct) < float(r["min_margin_level_pct"]):
        blocks.append(f"Tahap margin terlalu rendah ({margin_level_pct:.0f}% < {r['min_margin_level_pct']:.0f}%)")
    return (len(blocks) == 0), blocks


def evaluate_martingale_layer_decision(
    direction: str,
    current_price: float,
    last_layer_price: float,
    current_layers: int,
    current_total_lots: float,
    basket_floating_usd: float,
    atr_value: float = 2.0,
    spread: float = 0.50,
    news_blocked: bool = False,
    data_stale: bool = False,
    structure_invalidated: bool = False,
    margin_level_pct: float = 1000.0,
    holding_hours: float = 0.0,
) -> Dict[str, Any]:
    """
    Controlled Martingale Layer Controller (DISABLED BY DEFAULT).
    Enforces every hard stop: Kill Switch, structure invalidation, spread, news, stale data,
    margin safety, max layers, max total lots, max basket loss, max holding duration,
    and basket TP / Break-even actions.
    """
    cfg = get_control_config()
    m = cfg["martingale"]
    r = cfg["risk"]
    res: Dict[str, Any] = {
        "action": "HOLD",
        "next_lot": 0.0,
        "layer_number": current_layers,
        "reasons": [],
    }

    # Emergency basket close / TP / BE checks FIRST
    if m["emergency_basket_close"] and float(basket_floating_usd) <= -abs(float(m["max_basket_loss_usd"])):
        res["action"] = "EMERGENCY_CLOSE_BASKET"
        res["reasons"].append(f"Had rugi bakul dicapai (${basket_floating_usd:.2f} <= -${m['max_basket_loss_usd']:.2f})")
        return res
    if float(basket_floating_usd) >= float(m["basket_tp_usd"]):
        res["action"] = "CLOSE_BASKET_TP"
        res["reasons"].append(f"Sasaran Basket TP dicapai (+${basket_floating_usd:.2f} >= +${m['basket_tp_usd']:.2f})")
        return res
    if float(basket_floating_usd) >= float(m["basket_be_trigger_usd"]):
        res["action"] = "MOVE_BASKET_BE"
        res["reasons"].append(f"Trigger Basket Break-Even (+${basket_floating_usd:.2f} >= +${m['basket_be_trigger_usd']:.2f})")
        return res

    # Hard blocks against adding any new layer
    blocks: List[str] = []
    if not m["enabled"]:
        blocks.append("Martingale DIMATIKAN (tetapan keselamatan lalai)")
    if cfg["kill_switch_active"]:
        blocks.append("Emergency Kill Switch aktif")
    if structure_invalidated:
        blocks.append("Struktur pasaran asal telah batal (invalidation)")
    if float(spread) > float(r["max_spread"]):
        blocks.append(f"Spread ${spread:.2f} melebihi had ${r['max_spread']:.2f}")
    if news_blocked:
        blocks.append("Berita berimpak tinggi aktif")
    if data_stale:
        blocks.append("Suapan data pasaran lewat (stale)")
    if float(margin_level_pct) < float(r["min_margin_level_pct"]):
        blocks.append(f"Tahap margin rendah ({margin_level_pct:.0f}%)")
    if int(current_layers) >= int(m["max_layers"]):
        blocks.append(f"Had lapisan maksimum dicapai ({current_layers}/{m['max_layers']})")
    if float(holding_hours) >= float(m["max_holding_hours"]):
        blocks.append(f"Had masa pegangan dicapai ({holding_hours:.1f}j >= {m['max_holding_hours']:.1f}j)")

    if blocks:
        res["action"] = "BLOCK_NEW_LAYER"
        res["reasons"] = blocks
        return res

    # Distance check (adverse move required before adding layer)
    req_dist = max(1.0, float(m["layer_distance_pts"]) * 0.10)  # points -> USD (25 pts = $2.50)
    if m["mode"] == "ATR_DISTANCE":
        req_dist = max(1.5, float(atr_value or 2.0) * 1.5)
    adverse_move = (float(last_layer_price) - float(current_price)) if str(direction).upper() == "BUY" else (float(current_price) - float(last_layer_price))
    if adverse_move < req_dist:
        res["action"] = "WAIT_DISTANCE"
        res["reasons"].append(f"Jarak lapisan belum cukup (${adverse_move:.2f} < ${req_dist:.2f})")
        return res

    # Compute controlled lot size (multiplier=1.0 for FIXED_LOT)
    mult = 1.0 if m["mode"] == "FIXED_LOT" else float(m["multiplier"])
    next_lot = round(float(m["initial_lot"]) * (mult ** int(current_layers)), 2)
    next_lot = max(0.01, next_lot)
    if (float(current_total_lots) + next_lot) > float(m["max_total_lots"]) + 1e-6:
        res["action"] = "BLOCK_NEW_LAYER"
        res["reasons"].append(f"Had jumlah lot bakul akan melebihi {m['max_total_lots']:.2f}L")
        return res

    res["action"] = "ADD_LAYER"
    res["next_lot"] = next_lot
    res["layer_number"] = int(current_layers) + 1
    res["reasons"].append(f"Lapisan #{res['layer_number']} diluluskan ({next_lot:.2f}L, mod {m['mode']}, jarak ${adverse_move:.2f})")
    return res
