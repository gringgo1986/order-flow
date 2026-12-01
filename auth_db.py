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

def _sync_all_to_supabase():
    sb = _get_supabase_client()
    if not sb:
        return
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT username, password_hash, full_name, role, plan, created_at, expires_at, is_active, last_login, notes FROM users")
        users = [dict(r) for r in c.fetchall()]
        conn.close()
        for u in users:
            sb.save_user(u)
    except Exception as e:
        print(f"[Supabase Sync All] {e}")
# ─────────────────────────────────────────────────────────────────

def export_backup_json() -> str:
    """Exports all users (excluding sessions) to users_backup.json for persistence across deploys"""
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT username, password_hash, full_name, role, plan, created_at, expires_at, is_active, last_login, notes FROM users")
        users = [dict(r) for r in c.fetchall()]
        conn.close()

        data = {
            "version": 1,
            "exported_at": datetime.datetime.utcnow().isoformat(),
            "users": users
        }
        with open(BACKUP_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return str(BACKUP_JSON_PATH)
    except Exception as e:
        print(f"[Auth] Error exporting backup: {e}")
        return ""

def restore_backup_json() -> int:
    """Restores users from users_backup.json if database is newly initialized"""
    if not BACKUP_JSON_PATH.exists():
        return 0
    try:
        with open(BACKUP_JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        users = data.get("users", [])
        if not users:
            return 0
        return restore_from_dict_list(users)
    except Exception as e:
        print(f"[Auth] Error restoring backup JSON: {e}")
        return 0

def restore_from_dict_list(users: List[Dict[str, Any]]) -> int:
    """Inserts or updates users from a list of dicts"""
    conn = get_connection()
    c = conn.cursor()
    count = 0
    for u in users:
        if not u.get("username") or not u.get("password_hash"):
            continue
        c.execute("""
        INSERT OR REPLACE INTO users (username, password_hash, full_name, role, plan, created_at, expires_at, is_active, last_login, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            u["username"],
            u["password_hash"],
            u.get("full_name", u["username"]),
            u.get("role", "member"),
            u.get("plan", "Bulanan 30 Hari"),
            u.get("created_at", datetime.datetime.utcnow().isoformat()),
            u.get("expires_at", "never"),
            u.get("is_active", 1),
            u.get("last_login"),
            u.get("notes", "")
        ))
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
        last_login TEXT,
        notes TEXT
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
        # Try pulling latest users from Supabase Cloud DB in case user was just created on another server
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
    import time as _t
    _FAST_SESSION_CACHE[session_id] = (_t.time(), data)
    return data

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
    c.execute("SELECT id, username, full_name, role, plan, created_at, expires_at, is_active, last_login, notes FROM users ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()
    users = []
    now = datetime.datetime.utcnow()
    for r in rows:
        u = dict(r)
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
    notes: str = ""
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

    conn = get_connection()
    c = conn.cursor()
    try:
        p_hash = hash_password(password)
        c.execute("""
        INSERT INTO users (username, password_hash, full_name, role, plan, created_at, expires_at, is_active, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            username,
            p_hash,
            full_name.strip() or username,
            role,
            plan,
            now.isoformat(),
            expires_at,
            1,
            notes.strip()
        ))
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

    allowed = ["full_name", "role", "plan", "is_active", "notes"]
    updates = []
    params = []

    for k in allowed:
        if k in kwargs and kwargs[k] is not None:
            updates.append(f"{k} = ?")
            params.append(kwargs[k])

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

    params.append(user_id)
    c.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
    conn.commit()
    c.execute("SELECT username, password_hash, full_name, role, plan, created_at, expires_at, is_active, last_login, notes FROM users WHERE id = ?", (user_id,))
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

    username = row["username"]
    c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    c.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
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
