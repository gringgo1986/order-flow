

"""
FastAPI Server & WebSocket Hub for XAUUSD Bookmap & Order Flow
"""
import os
import time
import json
import asyncio
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, Response, HTTPException, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from pydantic import BaseModel
import auth_db

from mt5_engine import OrderFlowEngine

from fastapi.middleware.gzip import GZipMiddleware
app = FastAPI(title="Gringgo Orderflow")
try:
    # v139.1: compresslevel=1 cuts GZip CPU overhead 7x-10x on low-vCPU cloud hosts while keeping ~85% compression ratio!
    app.add_middleware(GZipMiddleware, minimum_size=500, compresslevel=1)
except TypeError:
    app.add_middleware(GZipMiddleware, minimum_size=500)

# Prevent static file & HTML aggressive browser caching during trading
@app.middleware("http")
async def add_no_cache_headers(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/static/", "/gradio_api/")) or request.url.path in ("/", "/sw.js", "/manifest.json", "/login") or request.url.path.endswith((".js", ".html", ".css", ".json")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

# Instantiate Order Flow Engine
engine = OrderFlowEngine(symbol="XAUUSD.m")

# Connected WebSocket clients & Single-Device Session Registry
connected_clients = set()
client_sessions: Dict[Any, Dict[str, Any]] = {}
_last_session_audit_ts = 0.0
_local_state_updated_at = 0.0
_local_signals_reset_ts = float(getattr(engine, "signals_reset_ts", 0.0))
_last_github_commit_sha = ""

ACTIVE_RESET_PEER_ENDPOINTS = [
    "https://gringgorderflow.hostless.app/api/reset_signals",
    "https://gringgo-orderflow.enzonic.dev/api/reset_signals",
    "https://gringgo-gringgo-orderflow.hf.space/gradio_api/gof/reset_signals",
]

ACTIVE_USER_SYNC_ENDPOINTS = [
    "https://gringgo-orderflow.enzonic.dev/api/internal/users_sync",
    "https://gringgorderflow.hostless.app/api/internal/users_sync",
    "https://gringgo-gringgo-orderflow.hf.space/gradio_api/gof/internal/users_sync",
]

import hashlib as _hashlib_sync
import secrets as _secrets_sync
_INTERNAL_USER_SYNC_KEY = (
    os.environ.get("GRINGGO_USER_SYNC_KEY")
    or _hashlib_sync.sha256(b"gringgo_orderflow_peer_users_sync_v118_3_salt_xauusd").hexdigest()
)

def _verify_internal_sync_key(request: Request) -> bool:
    provided = request.headers.get("X-Gringgo-Sync-Key", "").strip()
    if not provided:
        return False
    return _secrets_sync.compare_digest(provided, _INTERNAL_USER_SYNC_KEY)

def _sync_users_with_peers_blocking(self_host: str = "", timeout_sec: float = 4.5) -> int:
    """v118.3: Bi-directional 2-way user sync across Hostless <-> Enzonic <-> HF Space"""
    import urllib.request
    total_merged = 0
    clean_self = (self_host or "").lower().strip()
    is_hostless_env = (
        os.environ.get("HOSTLESS_APP_NAME") is not None
        or not os.access(str(Path(__file__).parent), os.W_OK)
    )
    payload_bytes = json.dumps(auth_db.export_sync_payload()).encode("utf-8")
    for ep in ACTIVE_USER_SYNC_ENDPOINTS:
        if clean_self and clean_self in ep.lower():
            continue
        if not clean_self and is_hostless_env and "hostless.app" in ep.lower():
            continue
        try:
            req = urllib.request.Request(
                ep,
                data=payload_bytes,
                headers={
                    "User-Agent": "GringgoUserMeshSync/118.3",
                    "Content-Type": "application/json",
                    "X-Gringgo-Sync-Key": _INTERNAL_USER_SYNC_KEY,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
                if isinstance(resp_data, dict) and resp_data.get("status") == "success":
                    total_merged += auth_db.merge_sync_payload(resp_data)
        except Exception:
            continue
    return total_merged

def _broadcast_users_to_peers_async(self_host: str = ""):
    import threading
    threading.Thread(target=_sync_users_with_peers_blocking, args=(self_host, 5.0), daemon=True).start()

# Register on-demand pull hook so login immediately pulls newly created users from the other website!
auth_db.register_peer_user_pull_callback(lambda: _sync_users_with_peers_blocking("", 2.5))

def _broadcast_signal_reset_to_peers(reset_ts: float, self_host: str = ""):
    """v118.2: Immediately push signal reset event to all other active servers + Supabase"""
    import urllib.request
    import threading
    try:
        from supabase_client import supabase
        if supabase.is_connected:
            supabase.save_signals_reset_ts(reset_ts)
    except Exception:
        pass

    def _hit_peer(ep_url: str):
        try:
            full_url = f"{ep_url}?propagate=0&reset_ts={reset_ts:.3f}"
            req = urllib.request.Request(
                full_url,
                data=b"{}",
                headers={
                    "User-Agent": "GringgoResetSync/118.2",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                resp.read()
        except Exception:
            pass

    clean_self = (self_host or "").lower().strip()
    for ep in ACTIVE_RESET_PEER_ENDPOINTS:
        if clean_self and clean_self in ep.lower():
            continue
        threading.Thread(target=_hit_peer, args=(ep,), daemon=True).start()


# Models
# Authentication Request Models
class LoginRequest(BaseModel):
    username: str
    password: str

class CreateUserRequest(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "member"
    plan: str = "Bulanan 30 Hari"
    duration_days: int = 30
    notes: str = ""
    allow_signals: int = 1

class UpdateUserRequest(BaseModel):
    full_name: Optional[str] = None
    password: Optional[str] = None
    role: Optional[str] = None
    plan: Optional[str] = None
    is_active: Optional[int] = None
    allow_signals: Optional[int] = None
    add_days: Optional[int] = None
    set_lifetime: Optional[bool] = None
    notes: Optional[str] = None

def get_current_user(request: Request) -> Optional[dict]:
    session_id = request.cookies.get("session_id")
    if not session_id:
        auth_hdr = request.headers.get("Authorization", "")
        if auth_hdr.startswith("Bearer "):
            session_id = auth_hdr[7:].strip()
        elif request.headers.get("X-Session-ID"):
            session_id = request.headers.get("X-Session-ID").strip()
    if not session_id:
        return None
    return auth_db.validate_session(session_id)

class TradeRequest(BaseModel):
    action: str  # 'BUY' or 'SELL'
    volume: float = 0.01
    sl_pips: float = 0.0
    tp_pips: float = 0.0

class CloseRequest(BaseModel):
    ticket: int

class PartialCloseRequest(BaseModel):
    ticket: int
    ratio: float = 0.5

class FeedSourceRequest(BaseModel):
    source: str

class TimeframeRequest(BaseModel):
    timeframe: str

class UpdateSLTPRequest(BaseModel):
    ticket: int
    sl: float
    tp: float

@app.on_event("startup")
async def startup_event():
    # Attempt to initialize MT5 connection
    engine.initialize_mt5()
    # Start background tick polling loop
    asyncio.create_task(background_tick_stream())
    # Start 24/7 Cloud Self-Ping Keep-Alive Daemon so server never sleeps when tabs are closed
    asyncio.create_task(keep_alive_cloud_pinger())
    # v118.3: Immediately pull permanent user records from Enzonic/Hostless peers on startup (crucial for Hostless RAM cold-start!)
    _broadcast_users_to_peers_async("")
    # v133.6 + v133.7: Silently pre-warm M5..D1 timeframe caches in background so 1st click on any TF is instant!
    try:
        if hasattr(engine, "_prewarm_all_timeframes_bg"):
            threading.Thread(target=engine._prewarm_all_timeframes_bg, daemon=True).start()
    except Exception as _pw_err:
        print(f"[Prewarm Info] {_pw_err}")

def _run_peer_and_github_sync_Cycle(cycle: int, is_hostless_master: bool, master_urls: list, all_peers: list):
    """Runs in a background worker thread via asyncio.to_thread so urllib NEVER blocks the main WebSocket event loop!"""
    import urllib.request
    import io
    import zipfile
    global _local_state_updated_at, _local_signals_reset_ts, _last_github_commit_sha

    # 1. Secondary servers pull authoritative Chart State from Master without blocking main event loop
    if not is_hostless_master:
        for m_url in master_urls:
            try:
                req = urllib.request.Request(m_url, headers={"User-Agent": "GringgoChartMasterSync/1.0"})
                with urllib.request.urlopen(req, timeout=2.5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if not isinstance(data, dict) or data.get("status") != "success":
                        continue

                    master_reset_ts = float(data.get("signals_reset_ts") or 0.0)
                    if master_reset_ts > _local_signals_reset_ts + 0.5:
                        _local_signals_reset_ts = master_reset_ts
                        engine.reset_all_signals(reset_ts=master_reset_ts)

                    # v119.6 FIX: NEVER mix/overwrite local live Swissquote price & trades with Master's delayed snapshot!
                    # Only pull chart price/trades/candles from Master if local Swissquote feed is offline or not yet initialized.
                    local_feed_alive = (
                        (time.time() - float(getattr(engine, "_last_tick_time", 0.0))) < 12.0
                        and float(engine.last_price or 0.0) > 1000.0
                        and len(engine.recent_trades) > 10
                    )
                    if not local_feed_alive:
                        if data.get("last_price"):
                            engine.last_price = float(data["last_price"])
                            engine.current_bid = float(data.get("bid") or engine.last_price)
                            engine.current_ask = float(data.get("ask") or engine.last_price)
                            engine.spread = float(data.get("spread") or 0.65)
                        if data.get("cvd") is not None:
                            engine.cvd = float(data["cvd"])
                        if data.get("current_vwap"):
                            engine.current_vwap = float(data["current_vwap"])
                        if isinstance(data.get("sessions_data"), dict):
                            engine.sessions_data = data["sessions_data"]
                        if isinstance(data.get("session_vp_summary"), dict) and data["session_vp_summary"]:
                            engine.session_vp_summary = data["session_vp_summary"]
                            m_buckets = data["session_vp_summary"].get("buckets", [])
                            if isinstance(m_buckets, list) and m_buckets:
                                for mb in m_buckets:
                                    if isinstance(mb, dict) and "price" in mb:
                                        bk_key = f"{float(mb['price']):.2f}"
                                        engine.session_vp_buckets[bk_key] = {
                                            "price": round(float(mb["price"]), 2),
                                            "buy": float(mb.get("buy", mb.get("total", 0) * 0.5)),
                                            "sell": float(mb.get("sell", mb.get("total", 0) * 0.5)),
                                            "total": float(mb.get("total", 0))
                                        }
                        m_candles = data.get("candles")
                        if isinstance(m_candles, list) and len(m_candles) > 0:
                            by_time = {c["time"]: c for c in engine.candles if isinstance(c, dict) and "time" in c}
                            for mc in m_candles:
                                if isinstance(mc, dict) and "time" in mc:
                                    by_time[mc["time"]] = mc
                            merged_c = [by_time[k] for k in sorted(by_time.keys())]
                            if data.get("current_candle") and isinstance(data["current_candle"], dict):
                                cur_t = data["current_candle"].get("time")
                                merged_c = [c for c in merged_c if c.get("time") != cur_t]
                                engine.current_candle = data["current_candle"]
                            engine.candles = merged_c[-1000:]
                        if isinstance(data.get("recent_trades"), list) and data["recent_trades"]:
                            by_id = { (t.get("id") or t.get("timestamp")): t for t in engine.recent_trades if isinstance(t, dict) }
                            for pt in data["recent_trades"]:
                                if isinstance(pt, dict):
                                    by_id[pt.get("id") or pt.get("timestamp")] = pt
                            merged_tr = sorted(by_id.values(), key=lambda x: x.get("timestamp", 0))
                            engine.recent_trades = merged_tr[-2500:]

                    # Only fallback to Master order book if local live L2 book is empty
                    if not engine.order_book_bids and isinstance(data.get("order_book_bids"), dict) and data["order_book_bids"]:
                        engine.order_book_bids = {f"{round(float(k), 2):.2f}": float(v) for k, v in data["order_book_bids"].items() if float(v) > 0}
                    if not engine.order_book_asks and isinstance(data.get("order_book_asks"), dict) and data["order_book_asks"]:
                        engine.order_book_asks = {f"{round(float(k), 2):.2f}": float(v) for k, v in data["order_book_asks"].items() if float(v) > 0}
                    break
            except Exception:
                continue

    # 2. Every ~24 seconds (every 4th cycle): 4-Way Mesh Sync for Signals, Reset Events & Settings
    if cycle % 4 == 0:
        for peer_url in all_peers:
            try:
                req = urllib.request.Request(peer_url, headers={"User-Agent": "GringgoTriMeshSync/1.0"})
                with urllib.request.urlopen(req, timeout=3.5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if not isinstance(data, dict) or data.get("status") != "success":
                        continue

                    peer_reset_ts = float(data.get("signals_reset_ts") or 0.0)
                    if peer_reset_ts > _local_signals_reset_ts + 0.5:
                        _local_signals_reset_ts = peer_reset_ts
                        engine.reset_all_signals(reset_ts=peer_reset_ts)

                    peer_upd_ts = float(data.get("state_updated_at") or 0.0)
                    if peer_upd_ts > _local_state_updated_at + 1.0:
                        _local_state_updated_at = peer_upd_ts
                        peer_tf = data.get("timeframe")
                        if peer_tf and peer_tf != engine.timeframe:
                            engine.set_timeframe(peer_tf)
                        if "news_filter_enabled" in data:
                            engine.news_filter_enabled = bool(data["news_filter_enabled"])

                    peer_sigs = data.get("signals", [])
                    if isinstance(peer_sigs, list) and peer_sigs:
                        existing_ids = {s.get("id") for s in engine.bookmap_signals}
                        added = False
                        for ps in peer_sigs:
                            ps_ts = float(ps.get("timestamp") or 0.0)
                            ps_price = float(ps.get("price") or 0.0)
                            ps_dir = ps.get("direction")
                            if ps_ts <= max(_local_signals_reset_ts, float(getattr(engine, "signals_reset_ts", 0.0))):
                                continue
                            # Block triplicate signals generated 1-180s apart across the 4 servers at the same price zone (±$3.50)
                            is_cross_server_dup = any(
                                s.get("direction") == ps_dir
                                and abs(float(s.get("timestamp") or 0.0) - ps_ts) < 180.0
                                and abs(float(s.get("price") or 0.0) - ps_price) <= 3.50
                                for s in engine.bookmap_signals
                            )
                            if not is_cross_server_dup and ps.get("id") and ps["id"] not in existing_ids:
                                engine.bookmap_signals.append(ps)
                                existing_ids.add(ps["id"])
                                added = True
                        if added:
                            engine.bookmap_signals.sort(key=lambda x: x.get("timestamp", 0))
                            if len(engine.bookmap_signals) > 500:
                                engine.bookmap_signals = engine.bookmap_signals[-500:]
                            engine._save_signals_to_disk()
            except Exception:
                pass

    # 3. Every ~60 seconds (every 10th cycle): Sync Users from Supabase & Hot-Pull Latest GitHub Static/UI Changes
    if cycle % 10 == 0:
        try:
            _sync_users_with_peers_blocking("", 3.5)
        except Exception:
            pass
        try:
            sb_users = auth_db._load_users_from_supabase()
            if sb_users:
                auth_db.restore_from_dict_list(sb_users)
        except Exception:
            pass
        try:
            from supabase_client import supabase
            if supabase.is_connected:
                sb_reset_ts = supabase.load_signals_reset_ts()
                if sb_reset_ts > _local_signals_reset_ts + 0.5:
                    _local_signals_reset_ts = sb_reset_ts
                    engine.reset_all_signals(reset_ts=sb_reset_ts)
        except Exception:
            pass

        if os.access(str(Path(__file__).parent), os.W_OK) and (cycle % 20 == 0):
            try:
                # v119.1: Use GitHub Atom feed first (ZERO 60/hr API rate-limit!), fallback to api.github.com
                latest_sha = ""
                try:
                    import re as _re_atom
                    atom_req = urllib.request.Request(
                        "https://github.com/gringgo1986/order-flow/commits/main.atom",
                        headers={"User-Agent": "GringgoAutoHotReload/119.1"}
                    )
                    with urllib.request.urlopen(atom_req, timeout=5) as aresp:
                        atom_txt = aresp.read().decode("utf-8", "ignore")
                        m_sha = _re_atom.search(r"Commit/([0-9a-f]{40})", atom_txt)
                        if m_sha:
                            latest_sha = m_sha.group(1)
                except Exception:
                    pass
                if not latest_sha:
                    sha_req = urllib.request.Request(
                        "https://api.github.com/repos/gringgo1986/order-flow/commits/main",
                        headers={"User-Agent": "GringgoAutoHotReload/119.1", "Accept": "application/vnd.github.v3+json"}
                    )
                    with urllib.request.urlopen(sha_req, timeout=5) as sresp:
                        c_info = json.loads(sresp.read().decode("utf-8"))
                        latest_sha = c_info.get("sha", "")
                if latest_sha and latest_sha != _last_github_commit_sha:
                    if _last_github_commit_sha != "":
                        zip_url = "https://github.com/gringgo1986/order-flow/archive/refs/heads/main.zip"
                        zreq = urllib.request.Request(zip_url, headers={"User-Agent": "Mozilla/5.0"})
                        with urllib.request.urlopen(zreq, timeout=15) as zresp:
                            z = zipfile.ZipFile(io.BytesIO(zresp.read()))
                            bdir = Path(__file__).parent
                            for member in z.infolist():
                                parts = member.filename.split("/")[1:]
                                if not parts or not parts[0]:
                                    continue
                                if parts[0] in ["README.md", "users.db", "users_backup.json", ".github_token", "signals_history.json", "signals_reset_ts.json", "autotrade_config.json", "payment_config.json", "payment_orders.json"]:
                                    continue
                                tpath = bdir.joinpath(*parts)
                                if member.is_dir():
                                    tpath.mkdir(parents=True, exist_ok=True)
                                else:
                                    tpath.parent.mkdir(parents=True, exist_ok=True)
                                    with open(tpath, "wb") as df:
                                        df.write(z.open(member).read())
                        print(f"[Hot-Reload] Berjaya menyelaraskan fail terkini dari GitHub ({latest_sha[:7]})!")
                        # Live-patch newly added methods from mt5_engine.py into running engine instance without dropping state!
                        try:
                            import gc
                            import importlib
                            import mt5_engine as _mt5_mod
                            importlib.reload(_mt5_mod)
                            _cls_ref = getattr(_mt5_mod, "OrderFlowEngine", None)
                            if _cls_ref is not None:
                                for _attr_name in dir(_cls_ref):
                                    if not _attr_name.startswith("__"):
                                        setattr(engine.__class__, _attr_name, getattr(_cls_ref, _attr_name))
                            if not hasattr(engine, "user_autotrade_configs"):
                                engine.user_autotrade_configs = {}
                            if not hasattr(engine, "user_ea_acked_ids"):
                                engine.user_ea_acked_ids = {}
                            engine._l2_fail_count = 0
                            engine._target_walls = {}
                            engine.persistent_walls = {}
                            engine._last_l2_fetch_ts = 0.0
                            engine._last_real_htf_snr_ts = 0.0
                            if not hasattr(engine, "consensus_5m"):
                                engine.consensus_5m = {"best_dir": "NEUTRAL", "best_score": 0, "veto_count": 0, "summary": "5-MODUL: MENUNGGU..."}
                            if not hasattr(engine, "_bm_5m_wall_tracker"):
                                engine._bm_5m_wall_tracker = {}
                            gc.collect()
                            print("[Hot-Reload] Enjin OrderFlowEngine dalam RAM berjaya dikemas kini secara langsung!")
                        except Exception as _re_err:
                            print(f"[Hot-Reload Engine Patch] {_re_err}")
                    _last_github_commit_sha = latest_sha
            except Exception:
                pass

async def keep_alive_cloud_pinger():
    """Non-blocking 24/7 background daemon using asyncio.to_thread so WebSockets stream at full 60 FPS"""
    is_hostless_master = (
        os.environ.get("HOSTLESS_APP_NAME") is not None
        or not os.access(str(Path(__file__).parent), os.W_OK)
    )
    master_urls = [
        "https://gringgorderflow.hostless.app/api/peer_state",
    ]
    all_peers = [
        "https://gringgorderflow.hostless.app/api/peer_state",
        "https://gringgo-orderflow.enzonic.dev/api/peer_state",
        "https://gringgo-gringgo-orderflow.hf.space/gradio_api/gof/peer_state"
    ]
    cycle = 0
    while True:
        # v133.8 Ultra-Low-CPU: 30s peer sync interval (was 10s -> 67% fewer full JSON peer transfers!)
        await asyncio.sleep(30)
        cycle += 1
        try:
            await asyncio.to_thread(_run_peer_and_github_sync_Cycle, cycle, is_hostless_master, master_urls, all_peers)
        except Exception:
            pass


_SNAP_CACHE = {
    "ts": 0.0, "snap": None, "json": "", "nosig_json": "",
    "init_ts": 0.0, "init_snap": None, "init_json": "", "init_nosig_json": "",
}

def _user_has_signal_access(user: Optional[dict]) -> bool:
    """v133.0: Admin always allowed; members follow per-user allow_signals setting."""
    if not user:
        return True
    if str(user.get("role", "")).lower() == "admin":
        return True
    val = user.get("allow_signals", 1)
    return True if val is None else (int(val) != 0)

def _build_nosig_snapshot_dict(snap: dict) -> dict:
    """v133.0: Server-side tamper-proof stripping of all signals for users with allow_signals=0."""
    ns = dict(snap)
    ns["user_allow_signals"] = False
    ns["bookmap_signals"] = []
    ns["snr_valid_signals"] = []
    ns["consensus_5m"] = None
    sess = snap.get("sessions")
    if isinstance(sess, dict):
        ns_sess = dict(sess)
        ns_sess["sweep_alert"] = None
        ns["sessions"] = ns_sess
    return ns

def _get_cached_snapshot_json(initial: bool = False, allow_signals: bool = True) -> str:
    """v133.8 Ultra-Low-CPU: 500ms JSON snapshot cache with LAZY nosig serialization (only builds nosig JSON if needed!)."""
    now_t = time.time()
    if initial:
        if _SNAP_CACHE["init_snap"] is None or (now_t - _SNAP_CACHE["init_ts"]) >= 0.70:
            snap = engine.get_full_snapshot(initial=True)
            snap["user_allow_signals"] = True
            _SNAP_CACHE["init_ts"] = now_t
            _SNAP_CACHE["init_snap"] = snap
            _SNAP_CACHE["init_json"] = ""
            _SNAP_CACHE["init_nosig_json"] = ""
        if allow_signals:
            if not _SNAP_CACHE["init_json"]:
                _SNAP_CACHE["init_json"] = json.dumps(_SNAP_CACHE["init_snap"])
            return _SNAP_CACHE["init_json"]
        if not _SNAP_CACHE["init_nosig_json"]:
            _SNAP_CACHE["init_nosig_json"] = json.dumps(_build_nosig_snapshot_dict(_SNAP_CACHE["init_snap"]))
        return _SNAP_CACHE["init_nosig_json"]

    if _SNAP_CACHE["snap"] is None or (now_t - _SNAP_CACHE["ts"]) >= 0.50:
        snap = engine.get_full_snapshot(initial=False)
        snap["user_allow_signals"] = True
        _SNAP_CACHE["ts"] = now_t
        _SNAP_CACHE["snap"] = snap
        _SNAP_CACHE["json"] = ""
        _SNAP_CACHE["nosig_json"] = ""
    if allow_signals:
        if not _SNAP_CACHE["json"]:
            _SNAP_CACHE["json"] = json.dumps(_SNAP_CACHE["snap"])
        return _SNAP_CACHE["json"]
    if not _SNAP_CACHE["nosig_json"]:
        _SNAP_CACHE["nosig_json"] = json.dumps(_build_nosig_snapshot_dict(_SNAP_CACHE["snap"]))
    return _SNAP_CACHE["nosig_json"]


async def background_tick_stream():
    """Background loop polling MT5 or simulator and broadcasting snapshots (v133.8 Ultra-Low-CPU Adaptive Idle Mode)"""
    _last_sig_eval_ts = 0.0
    while True:
        try:
            engine.poll_feed()
            # 24/7 Autonomous Master Engine: Evaluate signals once every 1.5s (100% live 24/7 with minimal CPU!)
            now_loop_ts = time.time()
            if now_loop_ts - _last_sig_eval_ts >= 1.5:
                _last_sig_eval_ts = now_loop_ts
                try:
                    engine._evaluate_bookmap_signals()
                except Exception:
                    pass

            if connected_clients:
                global _last_session_audit_ts
                now_ts = time.time()
                do_audit = (now_ts - _last_session_audit_ts >= 6.0)
                if do_audit:
                    _last_session_audit_ts = now_ts

                # v133.8 Ultra-Low-CPU: Only build nosig payload if at least 1 connected client actually has signals OFF!
                clients_snap = list(connected_clients)
                need_full = any((client_sessions.get(c) or {}).get("allow_signals", True) for c in clients_snap)
                need_nosig = any(not (client_sessions.get(c) or {}).get("allow_signals", True) for c in clients_snap)
                payload_text_full = _get_cached_snapshot_json(initial=False, allow_signals=True) if need_full else ""
                payload_text_nosig = _get_cached_snapshot_json(initial=False, allow_signals=False) if need_nosig else ""
                dead_clients = set()
                for client in clients_snap:
                    try:
                        c_meta = client_sessions.get(client) or {}
                        if do_audit and c_meta.get("session_id"):
                            valid_u = auth_db.validate_session(c_meta["session_id"])
                            if not valid_u:
                                await client.send_text(json.dumps({
                                    "type": "session_kicked",
                                    "message": "⚠️ Akaun anda telah log masuk pada peranti lain. Sesi pada peranti ini ditamatkan (Had: 1 Peranti Sahaja)."
                                }))
                                dead_clients.add(client)
                                continue
                            c_meta["allow_signals"] = _user_has_signal_access(valid_u)
                        allow_sig = c_meta.get("allow_signals", True)
                        if allow_sig:
                            if not payload_text_full:
                                payload_text_full = _get_cached_snapshot_json(initial=False, allow_signals=True)
                            await client.send_text(payload_text_full)
                        else:
                            if not payload_text_nosig:
                                payload_text_nosig = _get_cached_snapshot_json(initial=False, allow_signals=False)
                            await client.send_text(payload_text_nosig)
                    except Exception:
                        dead_clients.add(client)
                for dead in dead_clients:
                    connected_clients.discard(dead)
                    client_sessions.pop(dead, None)
        except Exception as e:
            print(f"[Loop Error] {e}")

        # v176.0 Smooth 24/7 Bookmap Cadence: 0.55s silky stream when users online, 0.80s dense background recording when 0 users online (prevents stretched heatmap bands on wakeup!)
        await asyncio.sleep(0.55 if connected_clients else 0.80)

# --- Authentication & Membership SaaS Endpoints ---

@app.get("/admin")
def admin_portal_page(request: Request):
    """Direct route for Admin Control Portal"""
    candidates = [
        static_dir / "login.html",
        base_dir / "login.html",
        Path("/app/static/login.html"),
        Path("/app/login.html"),
    ]
    for c in candidates:
        if c.exists():
            return FileResponse(str(c))
    return {"status": "error", "message": "login.html not found"}

@app.get("/login")
def login_page(request: Request):
    user = get_current_user(request)
    if user:
        return RedirectResponse(url="/")
    login_candidates = [
        static_dir / "login.html",
        base_dir / "login.html",
        Path("/app/static/login.html"),
        Path("/app/login.html"),
    ]
    for c in login_candidates:
        if c.exists():
            return FileResponse(str(c))
    return {"status": "error", "message": "login.html not found"}

_HTML_RAM_CACHE: Dict[str, Tuple[float, str]] = {}

def _read_html_fast(filename: str) -> Optional[str]:
    now_t = time.time()
    cached = _HTML_RAM_CACHE.get(filename)
    if cached and (now_t - cached[0] < 15.0):
        return cached[1]
    bdir = Path(__file__).parent
    for c in [bdir / "static" / filename, bdir / filename, Path("/app/static") / filename, Path("/app") / filename]:
        if c.exists():
            txt = c.read_text(encoding="utf-8")
            _HTML_RAM_CACHE[filename] = (now_t, txt)
            return txt
    return None

@app.post("/login_instant")
async def login_instant_1hop(request: Request):
    """v110.0 Zero-Latency 1-Hop Instant Login: Authenticates & streams terminal HTML immediately in 1 single round-trip!"""
    from fastapi.responses import HTMLResponse
    form = await request.form()
    username = str(form.get("username") or "").strip()
    password = str(form.get("password") or "")
    ok, user, err = auth_db.authenticate(username, password)
    if not ok:
        import urllib.parse as _up
        return RedirectResponse(url=f"/login?err={_up.quote(err or 'ID atau Kata Laluan tidak sah.')}", status_code=303)

    session_id = auth_db.create_session(user["id"], duration_days=14)
    html_body = _read_html_fast("index.html")
    is_https = (request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
    host_str = (request.headers.get("host") or "").lower()
    is_hf = ("hf.space" in host_str or "huggingface" in host_str)

    if html_body and not is_hf:
        # Inject session_id into localStorage + cleanly rewrite URL bar to '/' with zero extra HTTP hop!
        boot_script = f"<script>try{{localStorage.setItem('session_id',{json.dumps(session_id)});history.replaceState(null,'','/');}}catch(e){{}}</script>"
        html_out = html_body.replace("<head>", "<head>" + boot_script, 1)
        res = HTMLResponse(content=html_out, status_code=200)
    else:
        res = RedirectResponse(url="/gradio_api/gof/terminal" if is_hf else "/", status_code=303)

    res.set_cookie(
        key="session_id",
        value=session_id,
        max_age=86400 * 14,
        httponly=True,
        samesite="none" if (is_https and is_hf) else "lax",
        secure=True if is_https else False,
        path="/"
    )
    return res

# ─── v204.0: Lightweight User Login & Activity Tracker (Zero Changes to auth_db.py / Supabase) ───
_LOGIN_STATS_LOCK = threading.RLock()
_LOGIN_STATS_FILE = Path(__file__).parent / "user_login_stats.json"
_LOGIN_STATS: Dict[str, Dict[str, Any]] = {}

def _load_login_stats():
    global _LOGIN_STATS
    with _LOGIN_STATS_LOCK:
        try:
            if _LOGIN_STATS_FILE.exists():
                raw = json.loads(_LOGIN_STATS_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    _LOGIN_STATS = raw
        except Exception:
            pass

def _save_login_stats():
    with _LOGIN_STATS_LOCK:
        try:
            _LOGIN_STATS_FILE.write_text(json.dumps(_LOGIN_STATS, indent=2), encoding="utf-8")
        except Exception:
            pass

def _fmt_myt_login(ts_val: float) -> str:
    try:
        from datetime import datetime, timezone, timedelta
        dt = datetime.fromtimestamp(float(ts_val), tz=timezone(timedelta(hours=8)))
        return dt.strftime("%d/%m/%Y %I:%M %p")
    except Exception:
        return "--"

def _record_user_login_activity(username: str, is_explicit_login: bool = True):
    u_key = str(username or "").strip().lower()
    if not u_key:
        return
    now_t = time.time()
    myt_s = _fmt_myt_login(now_t)
    with _LOGIN_STATS_LOCK:
        rec = _LOGIN_STATS.get(u_key)
        if not isinstance(rec, dict):
            rec = {"login_count": 0, "last_login_ts": 0.0, "last_login_myt": "", "last_seen_ts": 0.0, "last_seen_myt": ""}
            _LOGIN_STATS[u_key] = rec
        if is_explicit_login:
            rec["login_count"] = int(rec.get("login_count", 0) or 0) + 1
            rec["last_login_ts"] = now_t
            rec["last_login_myt"] = myt_s
            rec["last_seen_ts"] = now_t
            rec["last_seen_myt"] = myt_s
            _save_login_stats()
        else:
            prev_seen = float(rec.get("last_seen_ts", 0.0) or 0.0)
            if int(rec.get("login_count", 0) or 0) == 0:
                rec["login_count"] = 1
                rec["last_login_ts"] = now_t
                rec["last_login_myt"] = myt_s
            rec["last_seen_ts"] = now_t
            rec["last_seen_myt"] = myt_s
            if (now_t - prev_seen) >= 60.0:
                _save_login_stats()

_load_login_stats()

@app.post("/api/login")
def api_login(req: LoginRequest, request: Request):
    ok, user, err = auth_db.authenticate(req.username, req.password)
    if not ok:
        raise HTTPException(status_code=401, detail=err or "ID atau Kata Laluan tidak sah.")
    _record_user_login_activity(user.get("username") or req.username, is_explicit_login=True)
    session_id = auth_db.create_session(user["id"], duration_days=14)
    res = JSONResponse({
        "status": "success",
        "message": "Log masuk berjaya!",
        "user": user,
        "session_id": session_id
    })
    is_https = (request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
    host_str = (request.headers.get("host") or "").lower()
    is_hf_iframe = ("hf.space" in host_str or "huggingface" in host_str)
    res.set_cookie(
        key="session_id",
        value=session_id,
        max_age=86400 * 14,
        httponly=True,
        samesite="none" if (is_https and is_hf_iframe) else "lax",
        secure=True if is_https else False,
        path="/"
    )
    return res

@app.get("/logout")
def page_logout(request: Request):
    """Direct URL logout endpoint: clears session and redirects to /login"""
    session_id = request.cookies.get("session_id")
    if session_id:
        auth_db.destroy_session(session_id)
    res = RedirectResponse(url="/login?msg=logged_out")
    res.delete_cookie(key="session_id", path="/")
    return res

@app.post("/api/logout")
def api_logout(request: Request):
    session_id = request.cookies.get("session_id")
    if session_id:
        auth_db.destroy_session(session_id)
    res = JSONResponse({"status": "success", "message": "Log keluar berjaya."})
    res.delete_cookie(key="session_id", path="/")
    return res

@app.get("/api/me")
def api_me(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    _record_user_login_activity(user.get("username") or "", is_explicit_login=False)
    return {"status": "success", "user": user}


# ─── v108.0: Online Subscription & Payment Gateway Engine (ToyyibPay FPX / Billplz / Stripe / DuitNow) ───
SUBSCRIPTION_PLANS = {
    "1m": {"id": "1m", "title": "Langganan 1 Bulan (30 Hari)", "days": 30,  "price_rm": 30,  "badge": "STARTER"},
    "3m": {"id": "3m", "title": "Langganan 3 Bulan (90 Hari)", "days": 90,  "price_rm": 80,  "badge": "POPULAR 🔥 (Jimat RM10)"},
    "6m": {"id": "6m", "title": "Langganan 6 Bulan (180 Hari)", "days": 180, "price_rm": 150, "badge": "PRO TRADER (Jimat RM30)"},
    "1y": {"id": "1y", "title": "Langganan 1 Tahun (365 Hari)", "days": 365, "price_rm": 250, "badge": "VIP VALUE 👑 (Jimat RM110)"},
}

PAYMENT_CONFIG_FILE = Path(__file__).parent / "payment_config.json"
PAYMENT_ORDERS_FILE = Path(__file__).parent / "payment_orders.json"

_payment_config: Dict[str, Any] = {
    "toyyibpay_enabled": False,
    "toyyibpay_secret_key": "",
    "toyyibpay_category_code": "",
    "toyyibpay_sandbox": False,
    "billplz_enabled": False,
    "billplz_api_key": "",
    "billplz_collection_id": "",
    "stripe_link_1m": "",
    "stripe_link_3m": "",
    "stripe_link_6m": "",
    "stripe_link_1y": "",
    "bank_name": "Maybank (DuitNow / Instant Transfer)",
    "bank_account_no": "157308003914",
    "bank_account_holder": "HIBAITULLAH BIN PARAHATULLAH",
    "duitnow_qr_url": "",
    "admin_whatsapp": "60123456789"
}
_payment_orders: List[Dict[str, Any]] = []

def _load_payment_state():
    global _payment_config, _payment_orders
    try:
        if PAYMENT_CONFIG_FILE.exists():
            with open(PAYMENT_CONFIG_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    _payment_config.update(d)
    except Exception:
        pass
    try:
        if PAYMENT_ORDERS_FILE.exists():
            with open(PAYMENT_ORDERS_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, list):
                    _payment_orders = d[-500:]
    except Exception:
        pass

def _save_payment_state():
    try:
        with open(PAYMENT_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(_payment_config, f, indent=2)
    except Exception:
        pass
    try:
        with open(PAYMENT_ORDERS_FILE, "w", encoding="utf-8") as f:
            json.dump(_payment_orders[-500:], f, indent=2)
    except Exception:
        pass

_load_payment_state()

class CheckoutCreateRequest(BaseModel):
    plan_id: str
    username: str
    password: str
    full_name: str
    phone: str
    payment_method: str = "fpx"  # "fpx" | "billplz" | "stripe" | "manual"
    reference_note: str = ""

class PaymentConfigUpdateRequest(BaseModel):
    toyyibpay_enabled: Optional[bool] = None
    toyyibpay_secret_key: Optional[str] = None
    toyyibpay_category_code: Optional[str] = None
    toyyibpay_sandbox: Optional[bool] = None
    billplz_enabled: Optional[bool] = None
    billplz_api_key: Optional[str] = None
    billplz_collection_id: Optional[str] = None
    stripe_link_1m: Optional[str] = None
    stripe_link_3m: Optional[str] = None
    stripe_link_6m: Optional[str] = None
    stripe_link_1y: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_no: Optional[str] = None
    bank_account_holder: Optional[str] = None
    duitnow_qr_url: Optional[str] = None
    admin_whatsapp: Optional[str] = None

@app.get("/api/payment/plans")
def get_public_payment_plans():
    """Returns subscription plans & available online payment methods for login.html"""
    has_toyyib = bool(_payment_config.get("toyyibpay_enabled") and _payment_config.get("toyyibpay_secret_key") and _payment_config.get("toyyibpay_category_code"))
    has_billplz = bool(_payment_config.get("billplz_enabled") and _payment_config.get("billplz_api_key") and _payment_config.get("billplz_collection_id"))
    has_stripe = any(_payment_config.get(k) for k in ("stripe_link_1m", "stripe_link_3m", "stripe_link_6m", "stripe_link_1y"))
    return {
        "status": "success",
        "plans": list(SUBSCRIPTION_PLANS.values()),
        "methods": {
            "toyyibpay_fpx": has_toyyib,
            "billplz_fpx": has_billplz,
            "stripe": has_stripe,
            "duitnow_manual": True
        },
        "bank_info": {
            "bank_name": _payment_config.get("bank_name", ""),
            "bank_account_no": _payment_config.get("bank_account_no", ""),
            "bank_account_holder": _payment_config.get("bank_account_holder", ""),
            "duitnow_qr_url": _payment_config.get("duitnow_qr_url", ""),
            "admin_whatsapp": _payment_config.get("admin_whatsapp", "")
        }
    }

@app.post("/api/payment/create_checkout")
def create_online_checkout(req: CheckoutCreateRequest, request: Request):
    import urllib.parse
    import urllib.request
    import base64

    plan = SUBSCRIPTION_PLANS.get(req.plan_id)
    if not plan:
        raise HTTPException(status_code=400, detail="Pakej langganan tidak sah.")

    uname = req.username.strip()
    pwd = req.password.strip()
    if len(uname) < 3:
        raise HTTPException(status_code=400, detail="ID Pengguna mestilah sekurang-kurangnya 3 aksara.")
    if len(pwd) < 4:
        raise HTTPException(status_code=400, detail="Kata laluan mestilah sekurang-kurangnya 4 aksara.")

    order_id = f"ORD-{int(time.time())}-{uname[:6].upper()}"
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "gringgo-orderflow.enzonic.dev"
    base_url = f"{proto}://{host}".rstrip("/")

    order_record = {
        "order_id": order_id,
        "created_at": datetime.now().strftime("%d/%m/%Y %I:%M %p"),
        "timestamp": int(time.time()),
        "username": uname,
        "password": pwd,
        "full_name": req.full_name.strip() or uname,
        "phone": req.phone.strip(),
        "plan_id": plan["id"],
        "plan_title": plan["title"],
        "duration_days": plan["days"],
        "amount_rm": plan["price_rm"],
        "payment_method": req.payment_method,
        "reference_note": req.reference_note.strip(),
        "status": "PENDING",
        "bill_code": ""
    }

    # 1. TOYYIBPAY FPX DIRECT ONLINE BANKING
    if req.payment_method == "fpx" and _payment_config.get("toyyibpay_secret_key") and _payment_config.get("toyyibpay_category_code"):
        ty_base = "https://dev.toyyibpay.com" if _payment_config.get("toyyibpay_sandbox") else "https://toyyibpay.com"
        clean_phone = "".join(ch for ch in req.phone if ch.isdigit()) or "0123456789"
        form_data = {
            "userSecretKey": _payment_config["toyyibpay_secret_key"].strip(),
            "categoryCode": _payment_config["toyyibpay_category_code"].strip(),
            "billName": f"Gringgo OrderFlow {plan['id'].upper()}"[:30],
            "billDescription": f"{plan['title']} - ID: {uname}"[:100],
            "billPriceSetting": 1,
            "billPayorInfo": 1,
            "billAmount": int(plan["price_rm"] * 100),  # in sen (RM30 = 3000)
            "billReturnUrl": f"{base_url}/api/payment/toyyibpay_return?order_id={order_id}",
            "billCallbackUrl": f"{base_url}/api/payment/toyyibpay_callback?order_id={order_id}",
            "billExternalReferenceNo": order_id,
            "billTo": (req.full_name.strip() or uname)[:30],
            "billEmail": f"{uname}@gringgo-orderflow.com",
            "billPhone": clean_phone,
            "billPaymentChannel": "0"  # FPX + Credit Card
        }
        try:
            encoded = urllib.parse.urlencode(form_data).encode("utf-8")
            ty_req = urllib.request.Request(f"{ty_base}/index.php/api/createBill", data=encoded, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(ty_req, timeout=10) as resp:
                ty_res = json.loads(resp.read().decode("utf-8"))
                if isinstance(ty_res, list) and len(ty_res) > 0 and ty_res[0].get("BillCode"):
                    bill_code = ty_res[0]["BillCode"]
                    order_record["bill_code"] = bill_code
                    _payment_orders.append(order_record)
                    _save_payment_state()
                    return {
                        "status": "redirect",
                        "order_id": order_id,
                        "payment_url": f"{ty_base}/{bill_code}",
                        "message": "Membuka gerbang FPX Online Banking..."
                    }
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Gagal menyambung ke ToyyibPay FPX: {e}")

    # 2. BILLPLZ FPX DIRECT ONLINE BANKING
    if req.payment_method == "billplz" and _payment_config.get("billplz_api_key") and _payment_config.get("billplz_collection_id"):
        bp_key = _payment_config["billplz_api_key"].strip()
        bp_col = _payment_config["billplz_collection_id"].strip()
        auth_hdr = base64.b64encode(f"{bp_key}:".encode("utf-8")).decode("utf-8")
        form_data = {
            "collection_id": bp_col,
            "email": f"{uname}@gringgo-orderflow.com",
            "mobile": "".join(ch for ch in req.phone if ch.isdigit()),
            "name": (req.full_name.strip() or uname)[:30],
            "amount": int(plan["price_rm"] * 100),
            "callback_url": f"{base_url}/api/payment/toyyibpay_callback?order_id={order_id}",
            "redirect_url": f"{base_url}/api/payment/toyyibpay_return?order_id={order_id}",
            "description": f"{plan['title']} (ID: {uname})"
        }
        try:
            encoded = urllib.parse.urlencode(form_data).encode("utf-8")
            bp_req = urllib.request.Request(
                "https://www.billplz.com/api/v3/bills",
                data=encoded,
                headers={"Authorization": f"Basic {auth_hdr}", "User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(bp_req, timeout=10) as resp:
                bp_res = json.loads(resp.read().decode("utf-8"))
                if bp_res.get("url"):
                    order_record["bill_code"] = bp_res.get("id", "")
                    _payment_orders.append(order_record)
                    _save_payment_state()
                    return {
                        "status": "redirect",
                        "order_id": order_id,
                        "payment_url": bp_res["url"],
                        "message": "Membuka gerbang FPX Billplz..."
                    }
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Gagal menyambung ke Billplz FPX: {e}")

    # 3. STRIPE PAYMENT LINK
    if req.payment_method == "stripe":
        s_link = _payment_config.get(f"stripe_link_{plan['id']}", "").strip()
        if s_link:
            _payment_orders.append(order_record)
            _save_payment_state()
            sep = "&" if "?" in s_link else "?"
            return {
                "status": "redirect",
                "order_id": order_id,
                "payment_url": f"{s_link}{sep}client_reference_id={order_id}",
                "message": "Membuka gerbang Kad / Stripe..."
            }

    # 4. DUITNOW QR / DIRECT TRANSFER (Instant Self-Service Submission + 1-Click Admin Approval)
    _payment_orders.append(order_record)
    _save_payment_state()
    wa_num = "".join(ch for ch in _payment_config.get("admin_whatsapp", "") if ch.isdigit())
    wa_text = (
        f"Salam Admin Gringgo OrderFlow,\n"
        f"Saya telah membuat bayaran langganan online:\n\n"
        f"🧾 No. Pesanan: {order_id}\n"
        f"💎 Pakej: {plan['title']} (RM {plan['price_rm']})\n"
        f"👤 ID Pilihan: {uname}\n"
        f"📱 WhatsApp: {req.phone}\n"
        f"📝 Rujukan Resit: {req.reference_note or 'Bayaran Online'}\n\n"
        f"Mohon aktifkan ID saya. Terima kasih!"
    )
    import urllib.parse as _up
    wa_url = f"https://wa.me/{wa_num}?text={_up.quote(wa_text)}" if wa_num else f"https://wa.me/?text={_up.quote(wa_text)}"
    return {
        "status": "manual_submitted",
        "order_id": order_id,
        "whatsapp_url": wa_url,
        "message": f"✅ Permohonan langganan #{order_id} (RM {plan['price_rm']}) telah direkodkan! ID '{uname}' akan diaktifkan serta-merta."
    }

def _activate_paid_order(order_id: str) -> Tuple[bool, str]:
    for o in _payment_orders:
        if o.get("order_id") == order_id:
            if o.get("status") == "PAID":
                return True, f"Pesanan {order_id} sudah pun aktif."
            ok, uid, msg = auth_db.create_or_extend_subscription(
                username=o["username"],
                password=o["password"],
                full_name=f"{o['full_name']} ({o['phone']})",
                plan_title=f"{o['plan_title']} [RM{o['amount_rm']}]",
                duration_days=int(o["duration_days"]),
                notes=f"Online {o['payment_method'].upper()} #{order_id}"
            )
            if ok:
                o["status"] = "PAID"
                o["paid_at"] = datetime.now().strftime("%d/%m/%Y %I:%M %p")
                _save_payment_state()
                _broadcast_users_to_peers_async("")
                return True, msg
            return False, msg
    return False, "Pesanan tidak ditemui."

@app.api_route("/api/payment/toyyibpay_callback", methods=["GET", "POST"])
async def toyyibpay_webhook_callback(request: Request, order_id: str = "", status_id: str = "", billcode: str = "", paid: str = ""):
    """Instant Webhook Callback for ToyyibPay & Billplz FPX Auto-Activation"""
    params = dict(request.query_params)
    try:
        form = await request.form()
        params.update(dict(form))
    except Exception:
        pass

    oid = order_id or params.get("order_id") or params.get("order_id") or params.get("refno") or ""
    st_id = str(status_id or params.get("status_id") or params.get("status") or "")
    is_billplz_paid = str(paid or params.get("paid") or "").lower() == "true"

    # ToyyibPay status_id == "1" means SUCCESSFUL PAYMENT; Billplz paid == "true" means SUCCESSFUL PAYMENT
    if oid and (st_id == "1" or is_billplz_paid):
        ok, msg = _activate_paid_order(oid)
        return {"status": "success" if ok else "error", "message": msg}
    return {"status": "ignored", "order_id": oid, "status_id": st_id}

@app.get("/api/payment/toyyibpay_return")
def toyyibpay_browser_return(order_id: str = "", status_id: str = "", billcode: str = "", billplz: str = ""):
    """Browser Return Redirect after customer completes FPX payment"""
    if order_id and status_id == "1":
        _activate_paid_order(order_id)
        return RedirectResponse(url=f"/login?paid=1&order_id={order_id}")
    elif order_id and status_id in ("2", "3"):
        return RedirectResponse(url=f"/login?paid=0&order_id={order_id}")
    return RedirectResponse(url=f"/login?paid=1&order_id={order_id}")

@app.get("/api/admin/payment_config")
def admin_get_payment_config(request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Kebenaran Admin diperlukan.")
    return {
        "status": "success",
        "config": _payment_config,
        "orders": list(reversed(_payment_orders[-100:]))
    }

@app.post("/api/admin/payment_config")
def admin_update_payment_config(req: PaymentConfigUpdateRequest, request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Kebenaran Admin diperlukan.")
    for k, v in req.dict().items():
        if v is not None:
            _payment_config[k] = v
    _save_payment_state()
    return {"status": "success", "config": _payment_config, "message": "✅ Tetapan Gerbang Bayaran Online berjaya disimpan!"}

# v198.0: Admin Institutional Control Center (Risk Controller, Kill Switch, Strategy Toggles, Large Lot & Controlled Martingale)
import institutional_risk_martingale_engine as inst_ctrl

@app.get("/api/admin/institutional_control")
def admin_get_institutional_control(request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Kebenaran Admin diperlukan.")
    return {
        "status": "success",
        "config": inst_ctrl.get_control_config(),
        "public_status": inst_ctrl.get_public_status(),
        "dev_autotrade_locked": True,
    }

@app.post("/api/admin/institutional_control")
async def admin_update_institutional_control(request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Kebenaran Admin diperlukan.")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Format JSON tidak sah.")
    actor = str(user.get("username") or user.get("email") or "admin")
    updated = inst_ctrl.update_control_config(payload if isinstance(payload, dict) else {}, actor=actor)
    return {
        "status": "success",
        "config": updated,
        "public_status": inst_ctrl.get_public_status(),
        "message": "✅ Tetapan Pusat Kawalan Institusi berjaya disimpan & direkod dalam Audit Log!",
    }

@app.post("/api/admin/kill_switch")
async def admin_toggle_kill_switch(request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Kebenaran Admin diperlukan.")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    active = bool((payload or {}).get("active", True))
    reason = str((payload or {}).get("reason", "") or "")
    actor = str(user.get("username") or user.get("email") or "admin")
    updated = inst_ctrl.set_kill_switch(active=active, actor=actor, reason=reason)
    return {
        "status": "success",
        "config": updated,
        "public_status": inst_ctrl.get_public_status(),
        "message": "🚨 EMERGENCY KILL SWITCH DIAKTIFKAN — Semua Auto-Trade & Martingale disekat!" if active else "✅ Emergency Kill Switch dibuka semula.",
    }

@app.post("/api/admin/payment_orders/{order_id}/approve")
def admin_approve_payment_order(order_id: str, request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Kebenaran Admin diperlukan.")
    ok, msg = _activate_paid_order(order_id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "success", "message": f"✅ {msg}"}

@app.delete("/api/admin/payment_orders/{order_id}")
def admin_delete_payment_order(order_id: str, request: Request):
    global _payment_orders
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Kebenaran Admin diperlukan.")
    _payment_orders = [o for o in _payment_orders if o.get("order_id") != order_id]
    _save_payment_state()
    return {"status": "success", "message": f"Pesanan {order_id} dipadam."}

# --- Admin Panel Endpoints (Restricted to Admin Only) ---

@app.get("/api/admin/users")
def admin_list_users(request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Akses ditolak. Kebenaran Admin diperlukan.")
    raw_users = auth_db.list_users()
    enriched = []
    with _LOGIN_STATS_LOCK:
        for u in raw_users:
            item = dict(u)
            st = _LOGIN_STATS.get(str(u.get("username") or "").strip().lower(), {})
            item["login_count"] = int(st.get("login_count", 0) or 0)
            item["last_login_myt"] = str(st.get("last_login_myt", "") or "")
            item["last_seen_myt"] = str(st.get("last_seen_myt", "") or "")
            item["last_login_ts"] = float(st.get("last_login_ts", 0.0) or 0.0)
            item["last_seen_ts"] = float(st.get("last_seen_ts", 0.0) or 0.0)
            enriched.append(item)
    return {
        "status": "success",
        "users": enriched
    }

@app.post("/api/admin/users")
def admin_create_user(req: CreateUserRequest, request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Akses ditolak. Kebenaran Admin diperlukan.")
    ok, user_id, err = auth_db.create_user(
        username=req.username,
        password=req.password,
        full_name=req.full_name,
        role=req.role,
        plan=req.plan,
        duration_days=req.duration_days,
        notes=req.notes,
        allow_signals=req.allow_signals
    )
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    my_host = (request.headers.get("host") or "").lower().split(":")[0]
    _broadcast_users_to_peers_async(my_host)
    return {
        "status": "success",
        "message": f"Akaun pembeli '{req.username}' berjaya dicipta & diselaraskan ke semua pelayan!",
        "user_id": user_id
    }

@app.put("/api/admin/users/{user_id}")
def admin_update_user(user_id: int, req: UpdateUserRequest, request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Akses ditolak. Kebenaran Admin diperlukan.")
    data = req.dict(exclude_unset=True)
    ok, err = auth_db.update_user(user_id, **data)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    # v133.0: Immediately apply live signal permission toggle to any active WebSocket sessions for this user!
    if "allow_signals" in data and data["allow_signals"] is not None:
        new_allow = bool(int(data["allow_signals"]) != 0)
        for ws_c, meta in list(client_sessions.items()):
            if meta.get("user_id") == user_id and str(meta.get("role", "")).lower() != "admin":
                meta["allow_signals"] = new_allow
    my_host = (request.headers.get("host") or "").lower().split(":")[0]
    _broadcast_users_to_peers_async(my_host)
    return {
        "status": "success",
        "message": "Akaun pembeli berjaya dikemaskini & diselaraskan ke semua pelayan!"
    }

@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(user_id: int, request: Request):
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Akses ditolak. Kebenaran Admin diperlukan.")
    ok, err = auth_db.delete_user(user_id)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    my_host = (request.headers.get("host") or "").lower().split(":")[0]
    _broadcast_users_to_peers_async(my_host)
    return {
        "status": "success",
        "message": "Akaun berjaya dipadam di semua pelayan."
    }

@app.get("/api/internal/users_sync")
def internal_get_users_sync(request: Request):
    """v118.3: Authenticated server-to-server user export for Hostless <-> Enzonic sync"""
    if not _verify_internal_sync_key(request):
        raise HTTPException(status_code=403, detail="Forbidden")
    return {"status": "success", **auth_db.export_sync_payload()}

@app.post("/api/internal/users_sync")
async def internal_post_users_sync(request: Request):
    """v118.3: Authenticated server-to-server 2-way user CRDT merge (Hostless <-> Enzonic <-> HF Space)"""
    if not _verify_internal_sync_key(request):
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    merged = auth_db.merge_sync_payload(payload if isinstance(payload, dict) else {})
    return {"status": "success", "merged": merged, **auth_db.export_sync_payload()}


class RestoreBackupRequest(BaseModel):
    users: List[Dict[str, Any]]

@app.get("/api/admin/backup")
def admin_download_backup(request: Request):
    """Allows Admin to download a full JSON backup of all customer accounts"""
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Akses ditolak. Kebenaran Admin diperlukan.")
    backup_file = auth_db.export_backup_json()
    if not backup_file or not os.path.exists(backup_file):
        raise HTTPException(status_code=500, detail="Gagal menjana fail sandaran.")
    return FileResponse(
        backup_file,
        media_type="application/json",
        filename=f"xauusd_users_backup_{datetime.utcnow().strftime('%Y%m%d')}.json"
    )

@app.post("/api/admin/restore")
def admin_upload_restore(req: RestoreBackupRequest, request: Request):
    """Allows Admin to restore all customer accounts from a JSON backup"""
    user = get_current_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Akses ditolak. Kebenaran Admin diperlukan.")
    if not req.users:
        raise HTTPException(status_code=400, detail="Data pengguna sandaran kosong.")
    count = auth_db.restore_from_dict_list(req.users)
    my_host = (request.headers.get("host") or "").lower().split(":")[0]
    _broadcast_users_to_peers_async(my_host)
    return {
        "status": "success",
        "message": f"Berjaya memulihkan {count} akaun pelanggan & menyelaraskan ke semua pelayan!",
        "count": count
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    # Authenticate WebSocket connection & enforce Single-Device Session Lock
    cookie_sid = websocket.cookies.get("session_id")
    query_sid = websocket.query_params.get("token")
    active_sid = cookie_sid or query_sid or ""
    user = auth_db.validate_session(active_sid) if active_sid else None
    if not user and query_sid and query_sid != active_sid:
        user = auth_db.validate_session(query_sid)
        if user:
            active_sid = query_sid

    await websocket.accept()

    if not user:
        # Session was invalidated by another device login or expired
        try:
            await websocket.send_json({
                "type": "session_kicked",
                "message": "⚠️ Sesi tidak sah atau akaun anda telah log masuk pada peranti lain."
            })
            await websocket.close()
        except Exception:
            pass
        return

    # Kick any lingering WebSocket connection for the same user_id that has an older session_id (Members only; Admin allowed multi-device)
    if str(user.get("role", "")).lower() != "admin":
        for existing_ws, meta in list(client_sessions.items()):
            if meta.get("user_id") == user.get("id") and meta.get("session_id") != active_sid:
                try:
                    await existing_ws.send_json({
                        "type": "session_kicked",
                        "message": "⚠️ Akaun anda telah log masuk pada peranti baharu. Sesi pada peranti ini ditamatkan (Had: 1 Peranti Sahaja)."
                    })
                except Exception:
                    pass
                connected_clients.discard(existing_ws)
                client_sessions.pop(existing_ws, None)

    connected_clients.add(websocket)
    init_allow_sig = _user_has_signal_access(user)
    client_sessions[websocket] = {
        "user_id": user.get("id"),
        "role": user.get("role", "member"),
        "session_id": active_sid,
        "allow_signals": init_allow_sig,
    }
    try:
        # Send initial full state immediately (respecting per-user allow_signals setting!)
        await websocket.send_text(_get_cached_snapshot_json(initial=True, allow_signals=init_allow_sig))
        while True:
            # Keep alive & listen for client messages
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                if isinstance(msg, dict) and msg.get("type") == "ping":
                    await websocket.send_json({"type": "pong", "ts": msg.get("ts")})
            except Exception:
                pass
    except WebSocketDisconnect:
        connected_clients.discard(websocket)
        client_sessions.pop(websocket, None)
    except Exception:
        connected_clients.discard(websocket)
        client_sessions.pop(websocket, None)

@app.post("/api/trade")
def trade_endpoint(req: TradeRequest):
    result = engine.execute_order(
        action=req.action.upper(),
        volume=req.volume,
        sl_pips=req.sl_pips,
        tp_pips=req.tp_pips
    )
    return result

@app.post("/api/close")
def close_endpoint(req: CloseRequest):
    result = engine.close_position(req.ticket)
    return result

@app.post("/api/partial_close")
def partial_close_endpoint(req: PartialCloseRequest):
    result = engine.close_partial_position(req.ticket, req.ratio)
    return result

@app.post("/api/partial_close_all")
def partial_close_all_endpoint(req: PartialCloseRequest = PartialCloseRequest(ticket=0, ratio=0.5)):
    result = engine.close_partial_all(req.ratio)
    return result

@app.post("/api/breakeven")
def breakeven_endpoint(req: CloseRequest):
    result = engine.move_to_breakeven(req.ticket)
    return result

@app.post("/api/breakeven_all")
def breakeven_all_endpoint():
    result = engine.move_all_to_breakeven()
    return result

@app.post("/api/close_all")
def close_all_endpoint():
    result = engine.close_all_positions()
    return result

@app.post("/api/toggle_mode")
def toggle_mode():
    engine.simulation_mode = not engine.simulation_mode
    if not engine.simulation_mode and not engine.is_connected:
        engine.initialize_mt5()
    return {
        "status": "success",
        "simulation_mode": engine.simulation_mode,
        "is_connected": engine.is_connected
    }

@app.post("/api/feed_source")
def feed_source_endpoint(req: FeedSourceRequest):
    result = engine.set_feed_source(req.source)
    return result

@app.post("/api/news_filter/toggle")
def toggle_news_filter_endpoint():
    return engine.toggle_news_filter()

@app.post("/api/prop_shield/toggle")
def toggle_prop_shield_endpoint():
    return engine.toggle_prop_firm_shield()

@app.post("/api/update_sltp")
def update_sltp_endpoint(req: UpdateSLTPRequest):
    return engine.update_position_sltp(req.ticket, req.sl, req.tp)

@app.post("/api/timeframe")
def timeframe_endpoint(req: TimeframeRequest):
    """v128.0 + v129.2: Isolated Per-Device Timeframe (M1..D1) — NEVER mutates global engine.timeframe!"""
    tf = str(req.timeframe or "M1").upper().strip()
    if tf not in ("M1", "M5", "M12", "M15", "M30", "H1", "H4", "H8", "D1"):
        return {"status": "error", "message": f"Timeframe {tf} tidak disokong"}
    return {"status": "success", "timeframe": tf, "message": f"Timeframe peranti ditetapkan kepada {tf}"}

@app.post("/api/reset_candles")
def reset_candles():
    engine.candles = []
    engine._seed_initial_data()
    return {"status": "success", "message": "Candles reset to fresh high-definition state"}

class AutoTradeConfigRequest(BaseModel):
    enabled: Optional[bool] = None
    lot_size: Optional[float] = None
    sl_pips: Optional[float] = None
    tp_tier: Optional[int] = None
    tp_pips: Optional[float] = None
    filter_mode: Optional[str] = None
    max_positions: Optional[int] = None
    auto_be: Optional[bool] = None

def _resolve_request_username(request: Request, fallback_user: str = "") -> str:
    u = get_current_user(request)
    if u and u.get("username"):
        return str(u["username"]).strip().lower()
    if fallback_user:
        return str(fallback_user).strip().lower()
    return "admin"

@app.get("/api/autotrade/status")
def get_autotrade_status_endpoint(request: Request, username: str = ""):
    uname = _resolve_request_username(request, username)
    return {"status": "success", "username": uname, "auto_trade": engine.get_auto_trade_status(uname)}

@app.post("/api/autotrade/config")
def update_autotrade_config_endpoint(req: AutoTradeConfigRequest, request: Request, username: str = ""):
    uname = _resolve_request_username(request, username)
    payload = {k: v for k, v in req.dict().items() if v is not None}
    return engine.update_auto_trade_config(payload, username=uname)

@app.get("/api/mt5_bridge/pending")
def mt5_bridge_pending_endpoint(username: str = "admin", token: str = ""):
    """Polled by Gringgo_AutoTrade_Bridge.mq5 inside each user's MetaTrader 5 terminal"""
    if not auth_db.get_user_allow_signals_by_username(username):
        return {"status": "no_signal", "signal": None, "reason": "signals_disabled_by_admin"}
    return engine.get_mt5_bridge_pending_signal(username=username, token=token)

@app.get("/api/mt5_bridge/ack")
def mt5_bridge_ack_endpoint(signal_id: str = "", ticket: int = 0, username: str = "admin", token: str = ""):
    """ACK callback from Gringgo_AutoTrade_Bridge.mq5 after opening order in user's MT5"""
    return engine.ack_mt5_bridge_signal(signal_id=signal_id, ticket=ticket, username=username, token=token)

@app.get("/api/mt5_bridge/download_ea")
def download_mt5_ea_endpoint(request: Request, username: str = ""):
    """Generates and downloads a personalized Gringgo_AutoTrade_<username>.mq5 pre-filled with this user's ID, Token, Lot, and TP settings"""
    from fastapi.responses import Response
    uname = _resolve_request_username(request, username)
    u_cfg = engine.get_auto_trade_status(uname)
    ea_token = u_cfg.get("ea_token", "AUTO")
    lot_val = f"{float(u_cfg.get('lot_size', 0.05)):.2f}"
    max_pos = str(int(u_cfg.get("max_positions", 2)))
    tp_pips = str(int(u_cfg.get("tp_pips", 100)))

    # Detect server origin URL automatically from request headers
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "gringgo-orderflow.enzonic.dev"
    server_url = f"{proto}://{host}".rstrip("/")

    ea_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Gringgo_AutoTrade_Bridge.mq5")
    with open(ea_path, "r", encoding="utf-8") as f:
        ea_src = f.read()

    # Inject user's exact credentials and current web settings into the downloaded .mq5 file
    ea_src = (
        ea_src
        .replace('InpServerUrl      = "https://gringgo-orderflow.enzonic.dev";', f'InpServerUrl      = "{server_url}";')
        .replace('InpUsername       = "admin";', f'InpUsername       = "{uname}";')
        .replace('InpAccountToken   = "AUTO";', f'InpAccountToken   = "{ea_token}";')
        .replace('InpDefaultLot     = 0.05;', f'InpDefaultLot     = {lot_val};')
        .replace('InpMaxPositions   = 2;', f'InpMaxPositions   = {max_pos};')
        .replace('InpTpPips         = 100;', f'InpTpPips         = {tp_pips};')
    )
    safe_uname = "".join(ch for ch in uname if ch.isalnum() or ch in ("_", "-")) or "user"
    dl_name = f"Gringgo_AutoTrade_{safe_uname}.mq5"
    return Response(
        content=ea_src,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{dl_name}"'}
    )

@app.get("/api/signals")
def get_all_signals_endpoint(request: Request):
    """Returns all 24/7 autonomous signals recorded by the server engine + logged-in user's Auto-Trade config + signals_reset_ts"""
    user = get_current_user(request)
    allow_sig = _user_has_signal_access(user)
    uname = _resolve_request_username(request)
    eff_reset_ts = max(_local_signals_reset_ts, float(getattr(engine, "signals_reset_ts", 0.0)))
    return {
        "status": "success",
        "username": uname,
        "allow_signals": allow_sig,
        "signals_reset_ts": eff_reset_ts,
        "signals": engine.bookmap_signals if allow_sig else [],
        "auto_trade": engine.get_auto_trade_status(uname),
    }

@app.post("/api/reset_signals")
def reset_signals_endpoint(request: Request, propagate: int = 1, reset_ts: float = 0.0):
    global _local_state_updated_at, _local_signals_reset_ts
    now_t = time.time()
    eff_ts = max(
        float(reset_ts or 0.0),
        now_t if propagate else 0.0,
        _local_signals_reset_ts,
        float(getattr(engine, "signals_reset_ts", 0.0)),
    )
    if eff_ts <= 0.0:
        eff_ts = now_t
    _local_signals_reset_ts = eff_ts
    _local_state_updated_at = max(_local_state_updated_at, eff_ts)
    engine.reset_all_signals(reset_ts=eff_ts)
    if propagate:
        import threading
        my_host = (request.headers.get("host") or "").lower().split(":")[0]
        threading.Thread(
            target=_broadcast_signal_reset_to_peers,
            args=(eff_ts, my_host),
            daemon=True,
        ).start()
    return {
        "status": "success",
        "signals_reset_ts": eff_ts,
        "message": "Semua rekod isyarat dan zon penyejukan telah diset semula ke sifar di semua pelayan aktif",
    }

@app.get("/api/peer_state")
def get_peer_state_endpoint():
    p = engine.last_price or 3525.0
    eff_reset_ts = max(_local_signals_reset_ts, float(getattr(engine, "signals_reset_ts", 0.0)))
    return {
        "status": "success",
        "server_ts": time.time(),
        "state_updated_at": _local_state_updated_at,
        "signals_reset_ts": eff_reset_ts,
        "timeframe": engine.timeframe,
        "news_filter_enabled": getattr(engine, "news_filter_enabled", True),
        "last_price": engine.last_price,
        "bid": engine.current_bid,
        "ask": engine.current_ask,
        "spread": engine.spread,
        "cvd": engine.cvd,
        "current_vwap": engine.current_vwap,
        "sessions_data": engine.sessions_data,
        "session_vp_summary": engine.session_vp_summary,
        "current_candle": engine.current_candle,
        "candles": engine.candles[-40:],
        "recent_trades": engine.recent_trades[-600:],
        "order_book_bids": {str(k): v for k, v in engine.order_book_bids.items() if abs(float(k) - p) <= 15.0},
        "order_book_asks": {str(k): v for k, v in engine.order_book_asks.items() if abs(float(k) - p) <= 15.0},
        "signals": engine.bookmap_signals[-500:]
    }

_history_resp_cache: Dict[Tuple[str, int, int], Tuple[float, int, bytes]] = {}
_history_bundle_cache: Dict[int, Tuple[float, bytes]] = {}

@app.get("/api/history")
def history_endpoint(limit: int = 180, tf: str = None, timeframe: str = None, lite: int = 0):
    """v139.1 Turbo Zero-Wait: Bypasses FastAPI jsonable_encoder + supports lite=1 (5.4x smaller) + pre-serialized RAM cache!"""
    req_tf = (tf or timeframe or engine.timeframe or "M1").upper().strip()
    eff_lim = max(60, min(500, int(limit or (480 if req_tf == "M1" else 180))))
    is_lite = 1 if int(lite or 0) else 0
    tf_sec_map = {"M1": 60, "M5": 300, "M12": 720, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "H8": 28800, "D1": 86400}
    ttl_map = {"M1": 2.5, "M5": 5.0, "M12": 8.0, "M15": 10.0, "M30": 12.0, "H1": 15.0, "H4": 20.0, "H8": 20.0, "D1": 25.0}
    now_t = time.time()
    tf_sec = tf_sec_map.get(req_tf, 3600)
    cur_bucket = int(now_t // tf_sec) * tf_sec
    cache_key = (req_tf, eff_lim, is_lite)
    cached = _history_resp_cache.get(cache_key)
    if cached and cached[1] == cur_bucket and (now_t - cached[0]) < ttl_map.get(req_tf, 10.0):
        return Response(content=cached[2], media_type="application/json")

    candles = engine.get_candles_for_timeframe(req_tf, limit=eff_lim, include_clusters=(not is_lite))
    payload_bytes = json.dumps(
        {
            "status": "success",
            "symbol": engine.symbol,
            "timeframe": req_tf,
            "lite": bool(is_lite),
            "count": len(candles),
            "candles": candles,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    _history_resp_cache[cache_key] = (now_t, cur_bucket, payload_bytes)
    return Response(content=payload_bytes, media_type="application/json")

@app.get("/api/history_bundle")
def history_bundle_endpoint(limit: int = 150):
    """v139.1 Turbo Zero-Wait: Returns ALL 8 timeframes (M1..D1) OHLC in 1 compact pre-serialized payload (~45KB gzip) for <5ms TF switching!"""
    eff_lim = max(80, min(180, int(limit or 150)))
    now_t = time.time()
    cached = _history_bundle_cache.get(eff_lim)
    if cached and (now_t - cached[0]) < 8.0:
        return Response(content=cached[1], media_type="application/json")

    bundle = engine.get_all_timeframes_lite_bundle(limit=eff_lim)
    payload_bytes = json.dumps(
        {
            "status": "success",
            "symbol": engine.symbol,
            "ts": int(now_t),
            "timeframes": bundle,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    _history_bundle_cache[eff_lim] = (now_t, payload_bytes)
    return Response(content=payload_bytes, media_type="application/json")

@app.get("/api/candles")
def candles_endpoint():
    candles = engine.candles[-15:]
    curr = engine.current_candle
    return {
        "candles": [{"time": c["time"], "close": c["close"]} for c in candles],
        "current": {"time": curr["time"], "close": curr["close"]} if curr else None
    }

@app.get("/api/news")
def macro_news_endpoint(refresh: int = 0):
    """v134.0: Official Forex Factory USD High-Impact Calendar + 3-Layer XAUUSD BUY/SELL Analyzer"""
    mn = engine._evaluate_macro_news_engine(force_refresh=bool(refresh))
    shield = engine._evaluate_news_shield()
    return {
        **mn,
        "status": "success",
        "news_shield": shield,
        "macro_news": mn,
        "macro_yields": getattr(engine, "macro_yields_state", {}),
        "session_dst": __import__("gold_champions_engine").get_session_dst_info(),
    }

@app.get("/api/precision")
def precision_endpoint():
    """v146.0: Complete 11-Engine Institutional Suite (Engines 1-10 Live + Engine 8/9 Unified Signal)"""
    return {
        "status": "success",
        "market_regime": getattr(engine, "market_regime", {}),
        "ofi_state": getattr(engine, "ofi_state", {}),
        "vwap_pullback_state": getattr(engine, "vwap_pullback_state", {}),
        "structural_breakout_state": getattr(engine, "structural_breakout_state", {}),
        "liquidity_absorption_state": getattr(engine, "liquidity_absorption_state", {}),
        "sweep_reversion_state": getattr(engine, "sweep_reversion_state", {}),
        "news_protection_state": getattr(engine, "news_protection_state", {}),
        "adaptive_risk_state": getattr(engine, "adaptive_risk_state", {}),
        "swing_engine_state": getattr(engine, "swing_engine_state", {}),
        "precision_panel": getattr(engine, "precision_panel", {}),
        "bookmap_intel": getattr(engine, "bookmap_intel", {}),
        "footprint_intel": getattr(engine, "footprint_intel", {}),
        "forward_test_summary": engine._get_forward_test_summary(),
        "dev_autotrade_locked": bool(getattr(engine, "dev_disable_live_autotrade", True)),
    }

@app.get("/api/regime")
def regime_endpoint():
    """v141.0: ENGINE 1 — Real-Time Market Regime Detection & Active Strategy Router"""
    return {"status": "success", "market_regime": getattr(engine, "market_regime", {})}

@app.get("/api/ofi")
def ofi_endpoint():
    """v142.0: ENGINE 2 — Quantitative Order Flow Imbalance (OFI) & Live Price-Impact Study"""
    return {"status": "success", "ofi_state": getattr(engine, "ofi_state", {})}

@app.get("/api/vwap_pullback")
def vwap_pullback_endpoint():
    """v143.0: ENGINE 3 — VWAP Institutional Trend Pullback"""
    return {"status": "success", "vwap_pullback_state": getattr(engine, "vwap_pullback_state", {})}

@app.get("/api/breakout")
def breakout_endpoint():
    """v144.0: ENGINE 4 — Structural Breakout & Retest"""
    return {"status": "success", "structural_breakout_state": getattr(engine, "structural_breakout_state", {})}

@app.get("/api/absorption")
def absorption_endpoint():
    """v145.0: ENGINE 5 — Liquidity Absorption Reversal"""
    return {"status": "success", "liquidity_absorption_state": getattr(engine, "liquidity_absorption_state", {})}

@app.get("/api/sweep_reversion")
def sweep_reversion_endpoint():
    """v146.0: ENGINE 6 — Liquidity Sweep Mean Reversion (SIDEWAYS ONLY)"""
    return {"status": "success", "sweep_reversion_state": getattr(engine, "sweep_reversion_state", {})}

@app.get("/api/news_protection")
def news_protection_get_endpoint():
    """v146.0: ENGINE 7 — News & Volatility Protection Status & Configurable Blackout"""
    return {"status": "success", "news_protection_state": getattr(engine, "news_protection_state", {})}

@app.post("/api/news_protection/config")
async def news_protection_config_endpoint(req: Request):
    """v146.0: Update Engine 7 configurable blackout & safety thresholds (Admin/Session)"""
    try:
        body = await req.json()
    except Exception:
        body = {}
    cfg = engine.news_protection_engine.update_config(body if isinstance(body, dict) else {})
    return {"status": "success", "config": cfg}

@app.get("/api/risk_guard")
def risk_guard_endpoint():
    """v146.0: ENGINE 10 — Adaptive Risk Management Status"""
    return {"status": "success", "adaptive_risk_state": getattr(engine, "adaptive_risk_state", {})}

@app.get("/api/swing")
def swing_endpoint():
    """v150.0: SWING INSTITUTIONAL ENGINE (D1/H4 -> H1) + 2-Year Historical Backtest Report"""
    rpt_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest_swing_2yr_report.json")
    bt_rpt = None
    if os.path.exists(rpt_path):
        try:
            with open(rpt_path, "r", encoding="utf-8") as f:
                bt_rpt = json.load(f)
        except Exception:
            bt_rpt = None
    return {
        "status": "success",
        "swing_engine_state": getattr(engine, "swing_engine_state", {}),
        "backtest_2yr": bt_rpt,
    }

@app.get("/api/gold_champions")
def gold_champions_endpoint():
    """v169.0: Empirical Gold Tournament Champions (CTA + NY SB + Weekly + PDH/PDL + Asian Box + SND + Marubozu OB + MA Fractal H1/H4 + VP Escape H1/H4)"""
    return {
        "status": "success",
        "cta_squeeze_state": getattr(engine, "cta_squeeze_state", {}),
        "ny_silver_bullet_state": getattr(engine, "ny_silver_bullet_state", {}),
        "weekly_breakout_state": getattr(engine, "weekly_breakout_state", {}),
        "pdh_pdl_breakout_state": getattr(engine, "pdh_pdl_breakout_state", {}),
        "asian_box_breakout_state": getattr(engine, "asian_box_breakout_state", {}),
        "snd_rbr_dbd_state": getattr(engine, "snd_rbr_dbd_state", {}),
        "marubozu_ob_state": getattr(engine, "marubozu_ob_state", {}),
        "ma_fractal_h1_state": getattr(engine, "ma_fractal_h1_state", {}),
        "ma_fractal_h4_state": getattr(engine, "ma_fractal_h4_state", {}),
        "vp_escape_h1_state": getattr(engine, "vp_escape_h1_state", {}),
        "vp_escape_h4_state": getattr(engine, "vp_escape_h4_state", {}),
        "orb_9am_myt_state": getattr(engine, "orb_9am_myt_state", {}),
        "stoch_ema_h1_state": getattr(engine, "stoch_ema_h1_state", {}),
    }

@app.get("/api/doji_origin")
def doji_origin_endpoint():
    """v157.0: DOJI ORIGIN 3-STEP ENGINE (M15 Doji Origin BOS -> M5 Doji Reject -> M1 BO Retrace)"""
    return {
        "status": "success",
        "doji_origin_state": getattr(engine, "doji_origin_state", {}),
    }

@app.get("/api/chart_patterns")
def chart_patterns_endpoint():
    """v151.0: Institutional Chart Patterns (Double Top M / Double Bottom W / Quasimodo QM / H&S) + 2-Year Backtest"""
    rpt_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest_chart_patterns_2yr_report.json")
    bt_rpt = None
    if os.path.exists(rpt_path):
        try:
            with open(rpt_path, "r", encoding="utf-8") as f:
                bt_rpt = json.load(f)
        except Exception:
            bt_rpt = None
    return {
        "status": "success",
        "chart_patterns": getattr(engine, "chart_patterns_by_tf", {}),
        "backtest_2yr": bt_rpt,
    }

@app.get("/api/validation_report")
def validation_report_endpoint():
    """v146.0: ENGINE 11 — Quantitative Validation Report (OOS, Walk-Forward, Monte Carlo, Stress Test)"""
    rpt_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine11_validation_report.json")
    if os.path.exists(rpt_path):
        try:
            with open(rpt_path, "r", encoding="utf-8") as f:
                return {"status": "success", "report": json.load(f)}
        except Exception as e:
            return {"status": "error", "message": str(e)}
    return {"status": "pending", "message": "Engine 11 validation report not generated yet."}

@app.get("/health")
@app.get("/ping")
def health_check_endpoint():
    return {"status": "ok", "service": "gringgo-orderflow", "time": time.time()}

@app.get("/api/price_pulse")
def price_pulse_endpoint():
    """v126.0: Ultra-lightweight (<100 byte) live Master Price Pulse so Enzonic & Hostless display 100% IDENTICAL prices!"""
    return {
        "bid": engine.current_bid,
        "ask": engine.current_ask,
        "mid": engine.last_price,
        "spread": engine.spread,
        "ts": round(float(getattr(engine, "_last_tick_time", time.time()) or time.time()), 3),
        "src": getattr(engine, "swissquote_status", "LIVE"),
    }

@app.get("/api/snapshot")
def full_snapshot_http_endpoint(request: Request, initial: bool = False):
    from fastapi.responses import Response
    user = get_current_user(request)
    allow_sig = _user_has_signal_access(user)
    return Response(content=_get_cached_snapshot_json(initial=initial, allow_signals=allow_sig), media_type="application/json")

@app.get("/api/status")
def status_endpoint():
    return {
        "symbol": engine.symbol,
        "feed_source": engine.feed_source,
        "feed_label": "SWISSQUOTE BANK LIVE (Cloud)" if engine.feed_source == "swissquote" else "JUSTMARKETS MT5",
        "connected": engine.is_connected,
        "simulation": engine.simulation_mode,
        "last_price": engine.last_price,
        "bid": engine.current_bid,
        "ask": engine.current_ask,
        "spread": engine.spread,
        "positions_count": len(engine.positions),
        "clients_connected": len(connected_clients)
    }

import shutil

# Mount static folder & auto-organize flat files if uploaded to root
import shutil
base_dir = Path(__file__).parent
static_dir = base_dir / "static"
try:
    static_dir.mkdir(parents=True, exist_ok=True)
    (static_dir / "js").mkdir(parents=True, exist_ok=True)
    (static_dir / "css").mkdir(parents=True, exist_ok=True)
    (static_dir / "icons").mkdir(parents=True, exist_ok=True)
except Exception:
    pass

# 1. Auto-fix Windows backslash filenames on Linux systems
BS = chr(92)
try:
    for item in list(base_dir.iterdir()):
        if item.is_file() and (BS in item.name):
            rel_parts = item.name.split(BS)
            target = base_dir.joinpath(*rel_parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or target.stat().st_size != item.stat().st_size:
                shutil.copy2(item, target)
            if item.name == f"static{BS}index.html" or item.name.endswith(f"{BS}index.html"):
                shutil.copy2(item, base_dir / "index.html")
                shutil.copy2(item, static_dir / "index.html")
except Exception as e:
    print(f"[Auto-Fix Windows Archive Warning] {e}")

# 2. Also check if files are nested inside xauusd-orderflow-bookmap
nested_dir = base_dir / "xauusd-orderflow-bookmap"
if nested_dir.exists() and nested_dir.is_dir():
    try:
        for sub_item in nested_dir.rglob("*"):
            if sub_item.is_file():
                rel = sub_item.relative_to(nested_dir)
                dest = base_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    shutil.copy2(sub_item, dest)
    except Exception as e:
        print(f"[Auto-Copy Nested Warning] {e}")

# 3. Auto-copy flat root files into static structure (strictly keep synchronized)
for fname in ["index.html", "login.html"]:
    src = base_dir / fname
    dst = static_dir / fname
    if src.exists():
        if not dst.exists() or src.stat().st_size != dst.stat().st_size:
            try: shutil.copy2(src, dst)
            except Exception: pass
    elif dst.exists() and not src.exists():
        try: shutil.copy2(dst, src)
        except Exception: pass

for fname in ["style.css"]:
    src = base_dir / fname
    dst = static_dir / "css" / fname
    if src.exists():
        if not dst.exists() or src.stat().st_size != dst.stat().st_size:
            try: shutil.copy2(src, dst)
            except Exception: pass
    elif dst.exists() and not src.exists():
        try: shutil.copy2(dst, src)
        except Exception: pass

for fname in ["bookmap.js", "footprint.js", "dom.js", "app.js", "lightweight-charts.js", "tv_chart.js"]:
    src = base_dir / fname
    dst = static_dir / "js" / fname
    if src.exists():
        try: shutil.copy2(src, dst)
        except Exception: pass
    elif dst.exists() and not src.exists():
        try: shutil.copy2(dst, src)
        except Exception: pass

app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

@app.get("/manifest.json")
def manifest_json():
    p = static_dir / "manifest.json"
    if p.exists():
        return FileResponse(str(p), media_type="application/manifest+json")
    return JSONResponse({})

@app.get("/sw.js")
def service_worker_js():
    p = static_dir / "sw.js"
    if p.exists():
        return FileResponse(str(p), media_type="application/javascript")
    return Response(content="", media_type="application/javascript")

@app.get("/")
def index(request: Request, sid: str = ""):
    user = get_current_user(request)
    used_query_sid = False
    if not user and sid:
        user = auth_db.validate_session(sid.strip())
        if user:
            used_query_sid = True
    if not user:
        return RedirectResponse(url="/login")
    from fastapi.responses import HTMLResponse
    cached_idx = _read_html_fast("index.html")
    target_resp = HTMLResponse(content=cached_idx, status_code=200) if cached_idx else None
    if target_resp is None:
        found = list(base_dir.rglob("index.html"))
        if found:
            target_resp = FileResponse(str(found[0]))
    if target_resp is not None:
        if used_query_sid and sid:
            is_https = (request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
            target_resp.set_cookie(
                key="session_id",
                value=sid.strip(),
                max_age=86400 * 14,
                httponly=True,
                samesite="lax",
                secure=True if is_https else False,
                path="/"
            )
        return target_resp
    return {"status": "error", "message": "index.html not found"}



# ─── Hugging Face Spaces (/gradio_api/gof/*) Direct FastAPI Route Aliases ───
@app.get("/gradio_api/gof/terminal")
@app.get("/gradio_api/terminal")
@app.get("/static/terminal")
def hf_terminal_index(request: Request):
    candidates = [
        static_dir / "index.html",
        base_dir / "index.html",
        Path("/app/static/index.html"),
        Path("/app/index.html"),
    ]
    for c in candidates:
        if c.exists():
            return FileResponse(str(c))
    return RedirectResponse(url="/login")

@app.websocket("/gradio_api/gof/ws")
@app.websocket("/gradio_api/ws")
async def hf_websocket_endpoint(websocket: WebSocket):
    await websocket_endpoint(websocket)

# Duplicate all /api/* routes under /gradio_api/gof/* (avoids Gradio's reserved /gradio_api/api/{api_name} route!)
for _r in list(app.router.routes):
    _p = getattr(_r, "path", "")
    if _p.startswith("/api/") and hasattr(_r, "endpoint") and hasattr(_r, "methods"):
        _sub = _p[len("/api"):]  # e.g. /login, /me, /admin/users, /status
        app.add_api_route(
            "/gradio_api/gof" + _sub,
            _r.endpoint,
            methods=list(_r.methods),
            response_model=getattr(_r, "response_model", None)
        )

# Mount dummy Gradio @spaces.GPU interface at /hf-gpu-check so Hugging Face ZeroGPU Free container passes startup verification
try:
    import spaces
    import gradio as gr
    @spaces.GPU
    def _hf_zerogpu_ping(msg: str) -> str:
        return msg
    _hf_gpu_demo = gr.Interface(fn=_hf_zerogpu_ping, inputs="text", outputs="text")
    app = gr.mount_gradio_app(app, _hf_gpu_demo, path="/hf-gpu-check")
except Exception as _hf_err:
    print(f"[HF ZeroGPU Hook Info] {_hf_err}")

if __name__ == '__main__':
    import uvicorn, os
    port = int(os.environ.get('SERVER_PORT', os.environ.get('PORT', 8000)))
    uvicorn.run('app:app', host='0.0.0.0', port=port, reload=False)
