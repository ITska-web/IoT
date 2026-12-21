"""Доступ к изменяющим запросам: либо заголовок X-API-Key (прокси, скрипты),
либо сессия администратора (браузер). Пароль администратора хранится в виде PBKDF2-хеша."""
import hashlib
import hmac
import json
import secrets
import time
from typing import Optional

from fastapi import Header, HTTPException, Request
from app.config import settings, DATA_DIR

SESSION_COOKIE = "cg_session"
SESSION_TTL = 7 * 24 * 3600
ADMIN_FILE = DATA_DIR / "admin.json"
_sessions: dict[str, float] = {}


def password_set() -> bool:
    return ADMIN_FILE.exists()


def set_password(password: str) -> None:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    ADMIN_FILE.write_text(json.dumps({"salt": salt.hex(), "hash": digest.hex()}), encoding="utf-8")


def check_password(password: str) -> bool:
    if not password_set():
        return False
    data = json.loads(ADMIN_FILE.read_text(encoding="utf-8"))
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(data["salt"]), 200_000)
    return hmac.compare_digest(digest.hex(), data["hash"])


def new_session() -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = time.time() + SESSION_TTL
    return token


def drop_session(token: Optional[str]) -> None:
    if token:
        _sessions.pop(token, None)


def session_valid(token: Optional[str]) -> bool:
    if not token:
        return False
    exp = _sessions.get(token)
    if exp is None or exp < time.time():
        _sessions.pop(token, None)
        return False
    return True


async def verify_api_key(request: Request, x_api_key: Optional[str] = Header(None)):
    key = settings.SERVERGUARD_API_KEY.strip()
    if key and x_api_key and hmac.compare_digest(x_api_key, key):
        return
    if session_valid(request.cookies.get(SESSION_COOKIE)):
        return
    raise HTTPException(status_code=403, detail="Требуется вход администратора")
