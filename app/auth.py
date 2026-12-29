import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Dict, Optional

from app import database as db

SESSION_COOKIE_NAME = "aws_smtp_session"
DEFAULT_EXPIRE_HOURS = 24 * 7  # 7 days


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and random salt."""
    salt_hex = salt or secrets.token_hex(16)
    iterations = 200_000
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        iterations,
    )
    return f"pbkdf2_sha256${iterations}${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a PBKDF2-HMAC-SHA256 password hash."""
    try:
        algo, iter_str, salt_hex, hash_hex = stored_hash.split("$")
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            iterations,
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def _get_session_secret() -> bytes:
    """Load session secret from env or persist a random secret inside data/ (gitignored)."""
    env_secret = os.getenv("SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")

    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    secret_file = db.DATA_DIR / ".session_secret"
    if secret_file.exists():
        raw = secret_file.read_text(encoding="utf-8").strip()
        if len(raw) >= 32:
            return raw.encode("utf-8")

    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated.encode("utf-8")


def create_session_token(user_id: int, username: str, pwd_tag: str, expire_hours: Optional[int] = None) -> str:
    """Create an HMAC-SHA256 signed session token bound to user's current password hash tag."""
    hours = expire_hours or int(os.getenv("SESSION_EXPIRE_HOURS", str(DEFAULT_EXPIRE_HOURS)))
    payload = {
        "uid": user_id,
        "sub": username,
        "ptag": pwd_tag,
        "exp": int(time.time()) + hours * 3600,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(_get_session_secret(), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def pwd_version_tag(password_hash: str) -> str:
    """Short fingerprint of current password hash so changing password invalidates old sessions."""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:12]


def verify_session_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify session signature, expiration, and current user record in DB."""
    if not token or "." not in token:
        return None
    try:
        b64_payload, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(
            _get_session_secret(), b64_payload.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None

        padding = "=" * (-len(b64_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None

        user = db.get_user_by_id(int(payload["uid"]))
        if not user:
            return None

        if payload.get("ptag") != pwd_version_tag(user["password_hash"]):
            return None

        return {"id": user["id"], "username": user["username"]}
    except Exception:
        return None
