import json
"""
SQLite Authentication, User Management, and Membership Subscription Engine for XAUUSD.FLOW PRO
"""
import sqlite3
import hashlib
import secrets
import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

import tempfile

def _get_writable_data_dir() -> Path:
    app_dir = Path(__file__).parent
    try:
        test_file = app_dir / ".write_test"
        with open(test_file, "w") as tf:
            tf.write("1")
        test_file.unlink(missing_ok=True)
        return app_dir
    except Exception:
        tmp_dir = Path(tempfile.gettempdir()) / "gringgo_data"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        src_backup = app_dir / "users_backup.json"
        dst_backup = tmp_dir / "users_backup.json"
        if src_backup.exists() and not dst_backup.exists():
            try:
                import shutil
                shutil.copy2(src_backup, dst_backup)
            except Exception:
                pass
        return tmp_dir

_APP_DIR = Path(__file__).parent
DB_PATH = _APP_DIR / "users.db"
_USE_MEMORY_DB = False
_KEEPALIVE_MEM_CONN = None

def _check_sqlite_writable() -> bool:
    global _USE_MEMORY_DB, _KEEPALIVE_MEM_CONN, DB_PATH
    for candidate_dir in [_APP_DIR, Path("/tmp")]:
        try:
            test_db = candidate_dir / "users.db"
            conn = sqlite3.connect(str(test_db))
            conn.execute("CREATE TABLE IF NOT EXISTS _wtest (id INT)")
            conn.commit()
            conn.close()
            DB_PATH = test_db
            return True
        except Exception:
            continue
    # Both /app and /tmp are read-only (Hostless Cloud): Use Shared In-Memory SQLite DB + Supabase Cloud Sync!
    _USE_MEMORY_DB = True
    _KEEPALIVE_MEM_CONN = sqlite3.connect("file:gringgo_auth_mem?mode=memory&cache=shared", uri=True, check_same_thread=False)
    return False

_check_sqlite_writable()

def get_connection():
    if _USE_MEMORY_DB:
        conn = sqlite3.connect("file:gringgo_auth_mem?mode=memory&cache=shared", uri=True, check_same_thread=False)
    else:
        conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def hash_password(password: str, salt: Optional[str] = None) -> str:
    if not salt:
        salt = secrets.token_hex(16)
    hashed = hashlib.sha256((salt + password).encode('utf-8')).hexdigest()
    return f"{salt}${hashed}"

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hash = stored_hash.split("$", 1)
        actual_hash = hashlib.sha256((salt + password).encode('utf-8')).hexdigest()
        return secrets.compare_digest(actual_hash, expected_hash)
    except Exception:
        return False


BACKUP_JSON_PATH = Path(__file__).parent / "users_backup.json"
_PEER_USER_PULL_CALLBACK = None

def register_peer_user_pull_callback(fn):
    """Register callback (from app.py) to pull latest users from Hostless/Enzonic peers on-demand"""
    global _PEER_USER_PULL_CALLBACK
    _PEER_USER_PULL_CALLBACK = fn

# ─── Supabase Cloud DB User Sync Helpers ─────────────────────────
def _get_supabase_client():
    try:
        from supabase_client import supabase
        return supabase if supabase.is_connected else None
    except Exception:
        return None

def _sync_user_to_supabase(u: dict):
    sb = _get_supabase_client()
    if not sb:
        return
    try:
        sb.save_user(u)
    except Exception as e:
        print(f"[Supabase User Sync] {e}")

def _delete_user_from_supabase(username: str):
    sb = _get_supabase_client()
    if not sb:
        return
    try:
        sb.delete_user(username)
    except Exception as e:
        print(f"[Supabase User Delete] {e}")

def _load_users_from_supabase() -> list:
    sb = _get_supabase_client()
    if not sb:
        return []
    try:
        rows = sb.load_all_users()
        return rows if isinstance(rows, list) else []
    except Exception:
        return []

def _extract_allow_signals_and_clean_notes(u: Dict[str, Any], default_val: int = 1) -> Tuple[int, str]:
    raw_notes = str(u.get("notes") or "")
    has_marker = "||SIG_OFF||" in raw_notes
    clean_notes = raw_notes.replace("||SIG_OFF||", "").strip()
    if u.get("allow_signals") is not None:
        allow_sig = 1 if int(u.get("allow_signals")) != 0 else 0
    elif has_marker:
        allow_sig = 0
    else:
        allow_sig = int(default_val)
    if str(u.get("role") or "").lower() == "admin":
        allow_sig = 1
    return allow_sig, clean_notes


def _sync_all_to_supabase():
    sb = _get_supabase_client()
    if not sb:
        return
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT username, password_hash, full_name, role, plan, created_at, expires_at, is_active, allow_signals, last_login, notes FROM users")
        users = [dict(r) for r in c.fetchall()]
        conn.close()
        for u in users:
            sb.save_user(u)
    except Exception as e:
        print(f"[Supabase Sync All] {e}")
# ─────────────────────────────────────────────────────────────────

def export_sync_payload() -> Dict[str, Any]:
    """v118.3 + v133.0: Export all user accounts (incl. allow_signals) + deletion tombstones for 2-way Hostless <-> Enzonic sync"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT username, password_hash, full_name, role, plan, created_at, expires_at, is_active, COALESCE(allow_signals, 1) AS allow_signals, last_login, notes, COALESCE(updated_at, 0.0) AS updated_at FROM users")
    users = [dict(r) for r in c.fetchall()]
    c.execute("SELECT username, deleted_at FROM deleted_users")
    deleted_map = {str(r["username"]).lower(): float(r["deleted_at"] or 0.0) for r in c.fetchall()}
    conn.close()
    return {
        "users": users,
        "deleted_users": deleted_map,
    }

def merge_sync_payload(payload: Dict[str, Any]) -> int:
    """v118.3: Conflict-free Last-Write-Wins (CRDT) merge of users & deletions without kicking active sessions"""
    if not isinstance(payload, dict):
        return 0
    remote_users = payload.get("users") or []
    remote_deleted = payload.get("deleted_users") or {}
    if not isinstance(remote_users, list):
        remote_users = []
    if not isinstance(remote_deleted, dict):
        remote_deleted = {}

    conn = get_connection()
    c = conn.cursor()
    changed = 0
    invalidated_user_ids = set()

    # 1. Load local tombstones & merge newer remote tombstones
    c.execute("SELECT username, deleted_at FROM deleted_users")
    local_deleted = {str(r["username"]).lower(): float(r["deleted_at"] or 0.0) for r in c.fetchall()}

    for del_u, del_ts_raw in remote_deleted.items():
        u_low = str(del_u or "").strip().lower()
        if not u_low or u_low == "admin":
            continue
        del_ts = float(del_ts_raw or 0.0)
        if del_ts <= 0.0:
            continue
        if del_ts > local_deleted.get(u_low, 0.0):
            local_deleted[u_low] = del_ts
            c.execute("INSERT OR REPLACE INTO deleted_users (username, deleted_at) VALUES (?, ?)", (u_low, del_ts))
            changed += 1
        # If local user exists with older updated_at (and is not root admin), delete it
        c.execute("SELECT id, role, COALESCE(updated_at, 0.0) AS updated_at FROM users WHERE LOWER(username) = ?", (u_low,))
        lrow = c.fetchone()
        if lrow and str(lrow["role"]).lower() != "admin" and float(lrow["updated_at"] or 0.0) < del_ts:
            invalidated_user_ids.add(lrow["id"])
            c.execute("DELETE FROM sessions WHERE user_id = ?", (lrow["id"],))
            c.execute("DELETE FROM users WHERE id = ?", (lrow["id"],))
            changed += 1

    # 2. Merge remote users using UPDATE (preserves row id & active sessions) or INSERT for new users
    for ru in remote_users:
        if not isinstance(ru, dict):
            continue
        uname = str(ru.get("username") or "").strip()
        phash = str(ru.get("password_hash") or "").strip()
        if not uname or not phash:
            continue
        u_low = uname.lower()
        ru_upd = float(ru.get("updated_at") or 0.0)
        del_ts = local_deleted.get(u_low, 0.0)
        if u_low != "admin" and del_ts > 0.0 and ru_upd <= del_ts:
            continue

        c.execute("SELECT * FROM users WHERE LOWER(username) = ?", (u_low,))
        lrow = c.fetchone()
        ru_allow_sig, ru_clean_notes = _extract_allow_signals_and_clean_notes(ru, default_val=1)
        if not lrow:
            c.execute("""
            INSERT INTO users (username, password_hash, full_name, role, plan, created_at, expires_at, is_active, allow_signals, last_login, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                uname,
                phash,
                ru.get("full_name", uname),
                ru.get("role", "member"),
                ru.get("plan", "Bulanan 30 Hari"),
                ru.get("created_at", datetime.datetime.utcnow().isoformat()),
                ru.get("expires_at", "never"),
                int(ru.get("is_active", 1)),
                ru_allow_sig,
                ru.get("last_login"),
                ru_clean_notes,
                ru_upd,
            ))
            changed += 1
        else:
            l_upd = float(lrow["updated_at"] or 0.0)
            # Also adopt newer last_login even if metadata wasn't edited
            l_ll = str(lrow["last_login"] or "")
            r_ll = str(ru.get("last_login") or "")
            best_ll = r_ll if r_ll > l_ll else (lrow["last_login"] or ru.get("last_login"))

            if ru_upd > l_upd + 0.01:
                new_active = int(ru.get("is_active", 1))
                l_allow_sig = int(lrow["allow_signals"]) if "allow_signals" in lrow.keys() and lrow["allow_signals"] is not None else 1
                new_allow_sig, clean_notes = _extract_allow_signals_and_clean_notes(ru, default_val=l_allow_sig)
                c.execute("""
                UPDATE users
                SET password_hash = ?, full_name = ?, role = ?, plan = ?, created_at = ?, expires_at = ?, is_active = ?, allow_signals = ?, last_login = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """, (
                    phash,
                    ru.get("full_name", lrow["full_name"]),
                    ru.get("role", lrow["role"]),
                    ru.get("plan", lrow["plan"]),
                    ru.get("created_at", lrow["created_at"]),
                    ru.get("expires_at", lrow["expires_at"]),
                    new_active,
                    new_allow_sig,
                    best_ll,
                    clean_notes if "notes" in ru else lrow["notes"],
                    ru_upd,
                    lrow["id"],
                ))
                invalidated_user_ids.add(lrow["id"])
                if not new_active:
                    c.execute("DELETE FROM sessions WHERE user_id = ?", (lrow["id"],))
                changed += 1
            elif r_ll > l_ll:
                c.execute("UPDATE users SET last_login = ? WHERE id = ?", (best_ll, lrow["id"]))
                changed += 1

    conn.commit()
    conn.close()

    if invalidated_user_ids:
        for k_sid in [k for k, v in list(_FAST_SESSION_CACHE.items()) if v[1].get("id") in invalidated_user_ids]:
            _FAST_SESSION_CACHE.pop(k_sid, None)

    if changed > 0:
        export_backup_json()
    return changed

def export_backup_json() -> str:
    """Exports all users + tombstones (excluding sessions) to users_backup.json for persistence across deploys"""
    try:
        payload = export_sync_payload()
        data = {
            "version": 2,
            "exported_at": datetime.datetime.utcnow().isoformat(),
            "users": payload["users"],
            "deleted_users": payload["deleted_users"],
        }
        with open(BACKUP_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return str(BACKUP_JSON_PATH)
    except Exception as e:
        print(f"[Auth] Error exporting backup: {e}")
        return ""

def restore_backup_json() -> int:
    """Restores users & tombstones from users_backup.json if database is newly initialized"""
    if not BACKUP_JSON_PATH.exists():
        return 0
    try:
        with open(BACKUP_JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        users = data.get("users", [])
        deleted_users = data.get("deleted_users", {})
        if not users and not deleted_users:
            return 0
        return merge_sync_payload({"users": users, "deleted_users": deleted_users})
    except Exception as e:
        print(f"[Auth] Error restoring backup JSON: {e}")
        return 0

def restore_from_dict_list(users: List[Dict[str, Any]]) -> int:
    """Inserts or updates users from a list of dicts without destroying active sessions"""
    import time as _t
    now_ts = _t.time()
    conn = get_connection()
    c = conn.cursor()
    count = 0
    for u in users:
        if not u.get("username") or not u.get("password_hash"):
            continue
        u_upd = float(u.get("updated_at") or now_ts)
        u_allow_sig, u_clean_notes = _extract_allow_signals_and_clean_notes(u, default_val=1)
        c.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(?)", (u["username"],))
        ex = c.fetchone()
        if ex:
            c.execute("""
            UPDATE users
            SET password_hash = ?, full_name = ?, role = ?, plan = ?, created_at = ?, expires_at = ?, is_active = ?, allow_signals = ?, last_login = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """, (
                u["password_hash"],
                u.get("full_name", u["username"]),
                u.get("role", "member"),
                u.get("plan", "Bulanan 30 Hari"),
                u.get("created_at", datetime.datetime.utcnow().isoformat()),
                u.get("expires_at", "never"),
                int(u.get("is_active", 1)),
                u_allow_sig,
                u.get("last_login"),
                u_clean_notes,
                u_upd,
                ex["id"],
            ))
        else:
            c.execute("""
            INSERT INTO users (username, password_hash, full_name, role, plan, created_at, expires_at, is_active, allow_signals, last_login, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                u["username"],
                u["password_hash"],
                u.get("full_name", u["username"]),
                u.get("role", "member"),
                u.get("plan", "Bulanan 30 Hari"),
                u.get("created_at", datetime.datetime.utcnow().isoformat()),
                u.get("expires_at", "never"),
                int(u.get("is_active", 1)),
                u_allow_sig,
                u.get("last_login"),
                u_clean_notes,
                u_upd,
            ))
        c.execute("DELETE FROM deleted_users WHERE username = ?", (u["username"].strip().lower(),))
        count += 1
    conn.commit()
    conn.close()
    export_backup_json()
    print(f"[Auth] Successfully saved & restored {count} users!")
    return count

def init_db():
    conn = get_connection()
    c = conn.cursor()
    # Users table
    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'member',
        plan TEXT NOT NULL DEFAULT 'Bulanan 30 Hari',
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        allow_signals INTEGER NOT NULL DEFAULT 1,
        last_login TEXT,
        notes TEXT,
        updated_at REAL NOT NULL DEFAULT 0
    )
    """)

    # Safe migration for existing SQLite databases on Enzonic
    try:
        c.execute("ALTER TABLE users ADD COLUMN updated_at REAL NOT NULL DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE users ADD COLUMN allow_signals INTEGER NOT NULL DEFAULT 1")
    except Exception:
        pass

    # Deletion tombstones table for 2-way Hostless <-> Enzonic sync
    c.execute("""
    CREATE TABLE IF NOT EXISTS deleted_users (
        username TEXT PRIMARY KEY,
        deleted_at REAL NOT NULL
    )
    """)

    # Sessions table
    c.execute("""
    CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
    )
    """)

    # Check if admin exists; if not, create default admin
    c.execute("SELECT id FROM users WHERE username = 'admin'")
    row = c.fetchone()
    if not row:
        now_iso = datetime.datetime.utcnow().isoformat()
        admin_pass_hash = hash_password("admin123#")
        c.execute("""
        INSERT INTO users (username, password_hash, full_name, role, plan, created_at, expires_at, is_active, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "admin",
            admin_pass_hash,
            "Pengasas Sistem (Admin)",
            "admin",
            "VIP Lifetime",
            now_iso,
            "never",
            1,
            "Default Root Administrator"
        ))
        conn.commit()
        print("[Auth] Default admin account created: admin / admin123#")
    conn.close()
    # ── Restore persistent users from Supabase Cloud DB or backup JSON ──
    sb_users = _load_users_from_supabase()
    if sb_users:
        restore_from_dict_list(sb_users)
        print(f"[Auth] Restored {len(sb_users)} users directly from Supabase Cloud DB!")
    else:
        restore_backup_json()
        _sync_all_to_supabase()
    export_backup_json()

def calculate_remaining_days(expires_at: str) -> int:
    if expires_at == "never":
        return 99999
    try:
        exp_dt = datetime.datetime.fromisoformat(expires_at)
        now_dt = datetime.datetime.utcnow()
        diff = (exp_dt - now_dt).total_seconds()
        if diff <= 0:
            return 0
        return max(0, int(diff // 86400) + 1)
    except Exception:
        return 0

def authenticate(username: str, password: str) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),))
    row = c.fetchone()
    if not row:
        conn.close()
        # v118.3: Try pulling latest users from peer servers (Hostless <-> Enzonic) AND Supabase before failing!
        if _PEER_USER_PULL_CALLBACK:
            try:
                _PEER_USER_PULL_CALLBACK()
            except Exception:
                pass
        sb_users = _load_users_from_supabase()
        if sb_users:
            restore_from_dict_list(sb_users)
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),))
        row = c.fetchone()
        if not row:
            conn.close()
            return False, None, "ID Pengguna tidak ditemui. Sila semak semula."

    user = dict(row)
    if not verify_password(password, user["password_hash"]):
        # Retry once after pulling peer updates in case Admin just changed password on the other website
        if _PEER_USER_PULL_CALLBACK:
            try:
                conn.close()
                _PEER_USER_PULL_CALLBACK()
                conn = get_connection()
                c = conn.cursor()
                c.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),))
                row2 = c.fetchone()
                if row2:
                    user = dict(row2)
            except Exception:
                pass
        if not verify_password(password, user["password_hash"]):
            conn.close()
            return False, None, "Kata laluan tidak sah. Sila cuba lagi."

    if not user["is_active"]:
        conn.close()
        return False, None, "Akaun anda telah digantung oleh Pentadbir. Sila hubungi Admin."

    # Check expiration
    if user["expires_at"] != "never":
        try:
            exp_dt = datetime.datetime.fromisoformat(user["expires_at"])
            if datetime.datetime.utcnow() > exp_dt:
                conn.close()
                return False, None, "Tempoh langganan akaun anda telah tamat. Sila hubungi Admin untuk menyambung akses."
        except Exception:
            pass

    # Update last_login (Non-blocking background Supabase sync so Login responds in <30ms!)
    now_iso = datetime.datetime.utcnow().isoformat()
    c.execute("UPDATE users SET last_login = ? WHERE id = ?", (now_iso, user["id"]))
    conn.commit()
    user["last_login"] = now_iso
    conn.close()
    try:
        import threading
        threading.Thread(target=_sync_user_to_supabase, args=(dict(user),), daemon=True).start()
    except Exception:
        pass

    user.pop("password_hash", None)
    user["remaining_days"] = calculate_remaining_days(user["expires_at"])
    return True, user, None

_FAST_SESSION_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

def create_session(user_id: int, duration_days: int = 14) -> str:
    conn = get_connection()
    c = conn.cursor()
    # Strict Single-Device Lock for members ONLY (Admin is allowed unlimited simultaneous devices)
    c.execute("SELECT role FROM users WHERE id = ?", (user_id,))
    u_row = c.fetchone()
    is_admin = (u_row and str(u_row["role"]).lower() == "admin")
    if not is_admin:
        c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        for k_sid in [k for k, v in list(_FAST_SESSION_CACHE.items()) if v[1].get("id") == user_id]:
            _FAST_SESSION_CACHE.pop(k_sid, None)
    session_id = secrets.token_urlsafe(32)
    now = datetime.datetime.utcnow()
    exp = now + datetime.timedelta(days=duration_days)
    c.execute("""
    INSERT INTO sessions (session_id, user_id, created_at, expires_at)
    VALUES (?, ?, ?, ?)
    """, (session_id, user_id, now.isoformat(), exp.isoformat()))
    conn.commit()
    conn.close()
    return session_id

def validate_session(session_id: str) -> Optional[Dict[str, Any]]:
    if not session_id:
        return None
    import time as _t
    cached = _FAST_SESSION_CACHE.get(session_id)
    if cached and (_t.time() - cached[0] < 30.0):
        return cached[1]
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
    SELECT s.session_id, s.expires_at as session_exp, u.*
    FROM sessions s
    JOIN users u ON s.user_id = u.id
    WHERE s.session_id = ?
    """, (session_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return None

    data = dict(row)
    now = datetime.datetime.utcnow()
    # Check session timeout
    try:
        if now > datetime.datetime.fromisoformat(data["session_exp"]):
            c.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            conn.commit()
            conn.close()
            return None
    except Exception:
        pass

    # Check user active status
    if not data["is_active"]:
        conn.close()
        return None

    # Check subscription expiration
    if data["expires_at"] != "never":
        try:
            if now > datetime.datetime.fromisoformat(data["expires_at"]):
                conn.close()
                return None
        except Exception:
            pass

    conn.close()
    data.pop("password_hash", None)
    data["remaining_days"] = calculate_remaining_days(data["expires_at"])
    data["allow_signals"] = 1 if str(data.get("role", "")).lower() == "admin" else (1 if int(data.get("allow_signals", 1) if data.get("allow_signals") is not None else 1) != 0 else 0)
    import time as _t
    _FAST_SESSION_CACHE[session_id] = (_t.time(), data)
    return data

def get_user_allow_signals_by_username(username: str) -> bool:
    """v133.0: Fast check whether a user is allowed to receive signals (Admin always True)"""
    uname = (username or "").strip()
    if not uname:
        return True
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT role, COALESCE(allow_signals, 1) AS allow_signals FROM users WHERE LOWER(username) = LOWER(?)", (uname,))
        row = c.fetchone()
        conn.close()
        if not row:
            return True
        if str(row["role"] or "").lower() == "admin":
            return True
        return int(row["allow_signals"]) != 0
    except Exception:
        return True

def destroy_session(session_id: str):
    _FAST_SESSION_CACHE.pop(session_id, None)
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()

def list_users() -> List[Dict[str, Any]]:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, username, full_name, role, plan, created_at, expires_at, is_active, COALESCE(allow_signals, 1) AS allow_signals, last_login, notes FROM users ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()
    users = []
    now = datetime.datetime.utcnow()
    for r in rows:
        u = dict(r)
        u["allow_signals"] = 1 if str(u.get("role", "")).lower() == "admin" else (1 if int(u.get("allow_signals", 1)) != 0 else 0)
        u["remaining_days"] = calculate_remaining_days(u["expires_at"])
        if not u["is_active"]:
            u["status_label"] = "DIGANTUNG"
            u["status_color"] = "#ef4444"
        elif u["expires_at"] != "never" and u["remaining_days"] <= 0:
            u["status_label"] = "TAMAT TEMPOH"
            u["status_color"] = "#f97316"
        else:
            u["status_label"] = "AKTIF"
            u["status_color"] = "#10b981"
        users.append(u)
    return users

def create_user(
    username: str,
    password: str,
    full_name: str,
    role: str = "member",
    plan: str = "Bulanan 30 Hari",
    duration_days: int = 30,
    notes: str = "",
    allow_signals: int = 1
) -> Tuple[bool, Optional[int], Optional[str]]:
    username = username.strip()
    if not username or len(username) < 3:
        return False, None, "ID Pengguna mestilah sekurang-kurangnya 3 aksara."
    if not password or len(password) < 4:
        return False, None, "Kata laluan mestilah sekurang-kurangnya 4 aksara."

    now = datetime.datetime.utcnow()
    if duration_days == -1 or plan == "VIP Lifetime":
        expires_at = "never"
    else:
        expires_at = (now + datetime.timedelta(days=max(1, duration_days))).isoformat()

    allow_sig_int = 1 if str(role).lower() == "admin" else (1 if int(allow_signals) != 0 else 0)
    conn = get_connection()
    c = conn.cursor()
    try:
        import time as _t
        now_ts = _t.time()
        p_hash = hash_password(password)
        c.execute("""
        INSERT INTO users (username, password_hash, full_name, role, plan, created_at, expires_at, is_active, allow_signals, notes, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            username,
            p_hash,
            full_name.strip() or username,
            role,
            plan,
            now.isoformat(),
            expires_at,
            1,
            allow_sig_int,
            notes.strip(),
            now_ts
        ))
        c.execute("DELETE FROM deleted_users WHERE username = ?", (username.lower(),))
        conn.commit()
        user_id = c.lastrowid
        conn.close()
        export_backup_json()
        _sync_user_to_supabase({
            "username": username,
            "password_hash": p_hash,
            "full_name": full_name.strip() or username,
            "role": role,
            "plan": plan,
            "created_at": now.isoformat(),
            "expires_at": expires_at,
            "is_active": 1,
            "allow_signals": allow_sig_int,
            "notes": notes.strip()
        })
        return True, user_id, None
    except sqlite3.IntegrityError:
        conn.close()
        return False, None, f"ID Pengguna '{username}' sudah wujud. Sila gunakan ID lain."
    except Exception as e:
        conn.close()
        return False, None, str(e)

def update_user(user_id: int, **kwargs) -> Tuple[bool, Optional[str]]:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return False, "Pengguna tidak ditemui."

    allowed = ["full_name", "role", "plan", "is_active", "allow_signals", "notes"]
    updates = []
    params = []

    for k in allowed:
        if k in kwargs and kwargs[k] is not None:
            val = kwargs[k]
            if k == "allow_signals":
                val = 1 if str(row["role"]).lower() == "admin" else (1 if int(val) != 0 else 0)
            updates.append(f"{k} = ?")
            params.append(val)

    if "password" in kwargs and kwargs["password"]:
        updates.append("password_hash = ?")
        params.append(hash_password(kwargs["password"]))

    # Extend duration
    if "add_days" in kwargs and kwargs["add_days"]:
        add_d = int(kwargs["add_days"])
        current_exp = row["expires_at"]
        now = datetime.datetime.utcnow()
        if current_exp == "never":
            pass
        else:
            try:
                base_dt = datetime.datetime.fromisoformat(current_exp)
                if base_dt < now:
                    base_dt = now
            except Exception:
                base_dt = now
            new_exp = (base_dt + datetime.timedelta(days=add_d)).isoformat()
            updates.append("expires_at = ?")
            params.append(new_exp)

    if "set_lifetime" in kwargs and kwargs["set_lifetime"]:
        updates.append("expires_at = ?")
        params.append("never")

    if not updates:
        conn.close()
        return True, None

    import time as _t
    updates.append("updated_at = ?")
    params.append(_t.time())
    params.append(user_id)
    c.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
    conn.commit()
    for k_sid in [k for k, v in list(_FAST_SESSION_CACHE.items()) if v[1].get("id") == user_id]:
        _FAST_SESSION_CACHE.pop(k_sid, None)
    c.execute("SELECT username, password_hash, full_name, role, plan, created_at, expires_at, is_active, COALESCE(allow_signals, 1) AS allow_signals, last_login, notes FROM users WHERE id = ?", (user_id,))
    updated_row = c.fetchone()
    conn.close()
    export_backup_json()
    if updated_row:
        _sync_user_to_supabase(dict(updated_row))
    return True, None

def delete_user(user_id: int) -> Tuple[bool, Optional[str]]:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT username, role FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return False, "Pengguna tidak wujud."
    if row["role"] == "admin":
        # Check if other admin exists
        c.execute("SELECT COUNT(*) as cnt FROM users WHERE role = 'admin' AND id != ?", (user_id,))
        if c.fetchone()["cnt"] == 0:
            conn.close()
            return False, "Tidak boleh memadam pentadbir tunggal sistem."

    import time as _t
    username = row["username"]
    c.execute("INSERT OR REPLACE INTO deleted_users (username, deleted_at) VALUES (?, ?)", (username.strip().lower(), _t.time()))
    c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    c.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    for k_sid in [k for k, v in list(_FAST_SESSION_CACHE.items()) if v[1].get("id") == user_id]:
        _FAST_SESSION_CACHE.pop(k_sid, None)
    conn.close()
    export_backup_json()
    _delete_user_from_supabase(username)
    return True, None


def create_or_extend_subscription(
    username: str,
    password: str,
    full_name: str,
    plan_title: str,
    duration_days: int,
    notes: str = ""
) -> Tuple[bool, Optional[int], str]:
    """
    v108.0 Online Subscription Engine:
    If username does not exist -> creates a new active member account for duration_days.
    If username already exists -> extends their subscription by duration_days (and updates password if provided).
    """
    username = (username or "").strip()
    if len(username) < 3:
        return False, None, "ID Pengguna mestilah sekurang-kurangnya 3 aksara."

    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, username FROM users WHERE LOWER(username) = LOWER(?)", (username,))
    existing = c.fetchone()
    conn.close()

    if existing:
        uid = existing["id"]
        upd_kwargs = {
            "plan": plan_title,
            "is_active": 1,
            "add_days": max(1, int(duration_days)),
        }
        if full_name:
            upd_kwargs["full_name"] = full_name.strip()
        if notes:
            upd_kwargs["notes"] = notes.strip()
        if password and len(password.strip()) >= 4:
            upd_kwargs["password"] = password.strip()
        ok, err = update_user(uid, **upd_kwargs)
        return ok, uid, (err or f"Langganan ID '{username}' dilanjutkan +{duration_days} hari!")
    else:
        if not password or len(password.strip()) < 4:
            password = f"gold{secrets.randbelow(9000) + 1000}"
        ok, uid, err = create_user(
            username=username,
            password=password.strip(),
            full_name=full_name.strip() or username,
            role="member",
            plan=plan_title,
            duration_days=duration_days,
            notes=notes.strip()
        )
        return ok, uid, (err or f"ID Baharu '{username}' berjaya diaktifkan ({duration_days} hari)!")

# Run table creation on import
init_db()
