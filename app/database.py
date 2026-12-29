import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "smtp_manager.db"


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS smtp_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                aws_region TEXT DEFAULT '',
                host TEXT NOT NULL,
                port INTEGER NOT NULL DEFAULT 587,
                encryption TEXT NOT NULL DEFAULT 'STARTTLS',
                username TEXT NOT NULL,
                password TEXT NOT NULL,
                from_email TEXT NOT NULL,
                from_name TEXT DEFAULT '',
                config_set TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                last_test_status TEXT DEFAULT 'UNTESTED',
                last_test_message TEXT DEFAULT '',
                last_test_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS send_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER,
                account_name TEXT NOT NULL,
                smtp_host TEXT NOT NULL,
                from_addr TEXT NOT NULL,
                to_addrs TEXT NOT NULL,
                cc_addrs TEXT DEFAULT '',
                bcc_addrs TEXT DEFAULT '',
                subject TEXT NOT NULL,
                status TEXT NOT NULL,
                ses_message_id TEXT DEFAULT '',
                duration_ms INTEGER DEFAULT 0,
                error_message TEXT DEFAULT '',
                diagnosis_hint TEXT DEFAULT '',
                smtp_log TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _mask_account(row: sqlite3.Row, include_password: bool = False) -> Dict[str, Any]:
    item = dict(row)
    raw_pwd = item.get("password") or ""
    if not include_password:
        if len(raw_pwd) <= 4:
            item["password_masked"] = "****" if raw_pwd else ""
        else:
            item["password_masked"] = f"{raw_pwd[:2]}{'*' * 8}{raw_pwd[-2:]}"
        item.pop("password", None)
    return item


def list_accounts() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM smtp_accounts ORDER BY updated_at DESC, id DESC"
        ).fetchall()
        return [_mask_account(r, include_password=False) for r in rows]


def get_account(account_id: int, include_password: bool = False) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM smtp_accounts WHERE id = ?", (account_id,)
        ).fetchone()
        if not row:
            return None
        return _mask_account(row, include_password=include_password)


def create_account(data: Dict[str, Any]) -> Dict[str, Any]:
    ts = now_iso()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO smtp_accounts (
                name, aws_region, host, port, encryption,
                username, password, from_email, from_name,
                config_set, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["name"].strip(),
                (data.get("aws_region") or "").strip(),
                data["host"].strip(),
                int(data["port"]),
                data["encryption"].strip().upper(),
                data["username"].strip(),
                data["password"],
                data["from_email"].strip(),
                (data.get("from_name") or "").strip(),
                (data.get("config_set") or "").strip(),
                (data.get("notes") or "").strip(),
                ts,
                ts,
            ),
        )
        conn.commit()
        new_id = cur.lastrowid
    return get_account(new_id, include_password=False)  # type: ignore


def update_account(account_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    existing = get_account(account_id, include_password=True)
    if not existing:
        return None

    new_password = data.get("password")
    if new_password is None or new_password == "":
        password_to_save = existing["password"]
    else:
        password_to_save = new_password

    ts = now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE smtp_accounts
            SET name = ?, aws_region = ?, host = ?, port = ?, encryption = ?,
                username = ?, password = ?, from_email = ?, from_name = ?,
                config_set = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                data["name"].strip(),
                (data.get("aws_region") or "").strip(),
                data["host"].strip(),
                int(data["port"]),
                data["encryption"].strip().upper(),
                data["username"].strip(),
                password_to_save,
                data["from_email"].strip(),
                (data.get("from_name") or "").strip(),
                (data.get("config_set") or "").strip(),
                (data.get("notes") or "").strip(),
                ts,
                account_id,
            ),
        )
        conn.commit()
    return get_account(account_id, include_password=False)


def update_account_test_status(account_id: int, status: str, message: str) -> None:
    ts = now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE smtp_accounts
            SET last_test_status = ?, last_test_message = ?, last_test_at = ?
            WHERE id = ?
            """,
            (status, message[:500], ts, account_id),
        )
        conn.commit()


def delete_account(account_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM smtp_accounts WHERE id = ?", (account_id,))
        conn.commit()
        return cur.rowcount > 0


def create_send_log(data: Dict[str, Any]) -> Dict[str, Any]:
    ts = now_iso()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO send_logs (
                account_id, account_name, smtp_host, from_addr,
                to_addrs, cc_addrs, bcc_addrs, subject,
                status, ses_message_id, duration_ms,
                error_message, diagnosis_hint, smtp_log, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("account_id"),
                data.get("account_name", ""),
                data.get("smtp_host", ""),
                data.get("from_addr", ""),
                data.get("to_addrs", ""),
                data.get("cc_addrs", ""),
                data.get("bcc_addrs", ""),
                data.get("subject", ""),
                data.get("status", "FAILED"),
                data.get("ses_message_id", ""),
                int(data.get("duration_ms", 0)),
                data.get("error_message", ""),
                data.get("diagnosis_hint", ""),
                data.get("smtp_log", ""),
                ts,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM send_logs WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def list_send_logs(limit: int = 50) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM send_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def clear_send_logs() -> int:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM send_logs")
        conn.commit()
        return cur.rowcount


def count_users() -> int:
    with get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        return int(row["cnt"]) if row else 0


def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def create_user(username: str, password_hash: str) -> Dict[str, Any]:
    ts = now_iso()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO users (username, password_hash, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (username.strip(), password_hash, ts, ts),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, username, created_at, updated_at FROM users WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def update_user_password(user_id: int, new_password_hash: str) -> bool:
    ts = now_iso()
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (new_password_hash, ts, user_id),
        )
        conn.commit()
        return cur.rowcount > 0
