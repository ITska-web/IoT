"""Рассылка тревог всем подписчикам и привязка Telegram через /start КОД.

Схема:
- Бот один на установку, токен из .env.
- Привязка открывает окно на BIND_WINDOW_SEC: программа опрашивает getUpdates,
  пока пользователь не отправит боту /start КОД. Вне окна опроса нет, поэтому
  конфликт 409 между установками возможен только при одновременной привязке.
- Отвязка: кнопка в программе (DELETE) либо /stop во время окна привязки.
- Если пользователь заблокировал бота, sendMessage вернёт 403, и подписчик удаляется сам.
"""
import asyncio
import os
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
import segno
from sqlalchemy import select, delete

from app.config import settings, DATA_DIR, ROOT_DIR
from app.database import async_session
from app.models import Subscriber

BIND_WINDOW_SEC = 600
POLL_TIMEOUT_SEC = 20


def save_env_value(key: str, value: str) -> None:
    root_env = ROOT_DIR / ".env"
    env_file = root_env if (not os.environ.get("CG_DATA_DIR") and root_env.exists()) else (DATA_DIR / ".env")
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
    out, found = [], False
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#") and line.split("=", 1)[0].strip() == key:
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    env_file.write_text("\n".join(out) + "\n", encoding="utf-8")


def telegram_enabled() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN.strip())


def _api(method: str) -> str:
    return f"{settings.TELEGRAM_API_BASE.rstrip('/')}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"


@dataclass
class BindState:
    code: Optional[str] = None
    expires: Optional[datetime] = None
    error: str = ""
    last_result: str = ""
    task: Optional[asyncio.Task] = field(default=None, repr=False)

    def active(self) -> bool:
        return bool(self.code) and self.expires is not None and datetime.now(timezone.utc) < self.expires


bind = BindState()
_username_cache: Optional[str] = None


async def bot_username() -> Optional[str]:
    global _username_cache
    if settings.TELEGRAM_BOT_USERNAME.strip():
        return settings.TELEGRAM_BOT_USERNAME.strip().lstrip("@")
    if _username_cache:
        return _username_cache
    if not telegram_enabled():
        return None
    async with httpx.AsyncClient(timeout=5.0) as client:
        r = await client.get(_api("getMe"))
        data = r.json()
        if data.get("ok"):
            _username_cache = data["result"]["username"]
    return _username_cache


async def _send_one(client: httpx.AsyncClient, chat_id: str, text: str) -> int:
    try:
        r = await client.post(_api("sendMessage"), json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"})
        return r.status_code
    except Exception as e:
        print(f"[TG ERROR] chat {chat_id}: {e}")
        return 0


async def broadcast(text: str) -> None:
    """Отправка всем активным подписчикам. Заблокировавших бота удаляем из списка."""
    if not telegram_enabled():
        print(f"[Telegram Mock]: {text}")
        return
    async with async_session() as db:
        rows = (await db.execute(select(Subscriber))).scalars().all()
        chats = [r.chat_id for r in rows]
    if settings.TELEGRAM_CHAT_ID.strip() and settings.TELEGRAM_CHAT_ID.strip() not in chats:
        chats.append(settings.TELEGRAM_CHAT_ID.strip())
    if not chats:
        return
    async with httpx.AsyncClient(timeout=4.0) as client:
        codes = await asyncio.gather(*[_send_one(client, c, text) for c in chats])
    gone = [c for c, code in zip(chats, codes) if code in (400, 403) and c != settings.TELEGRAM_CHAT_ID.strip()]
    if gone:
        async with async_session() as db:
            await db.execute(delete(Subscriber).where(Subscriber.chat_id.in_(gone)))
            await db.commit()
        print(f"[TG] удалены недоступные получатели: {gone}")


async def subscribe(chat_id: str, title: str) -> None:
    async with async_session() as db:
        row = (await db.execute(select(Subscriber).where(Subscriber.chat_id == chat_id))).scalar_one_or_none()
        if row:
            row.title = title
        else:
            db.add(Subscriber(chat_id=chat_id, title=title))
        await db.commit()


async def unsubscribe(chat_id: str) -> bool:
    async with async_session() as db:
        res = await db.execute(delete(Subscriber).where(Subscriber.chat_id == chat_id))
        await db.commit()
        return res.rowcount > 0


async def list_subscribers():
    async with async_session() as db:
        rows = (await db.execute(select(Subscriber).order_by(Subscriber.created_at))).scalars().all()
        return [{"id": r.id, "chat_id": r.chat_id, "title": r.title,
                 "since": r.created_at.replace(tzinfo=timezone.utc).isoformat() if r.created_at and r.created_at.tzinfo is None else (r.created_at.isoformat() if r.created_at else None)}
                for r in rows]


async def _reply(client: httpx.AsyncClient, chat_id, text: str):
    await _send_one(client, str(chat_id), text)


OFFSET_FILE = DATA_DIR / ".tg_offset"


def _load_offset() -> Optional[int]:
    try:
        return int(OFFSET_FILE.read_text().strip())
    except (OSError, ValueError):
        return None


def _save_offset(value: int) -> None:
    try:
        OFFSET_FILE.write_text(str(value))
    except OSError as e:
        print(f"[TG] не удалось сохранить offset: {e}")


async def _poll_loop(code: str, deadline: datetime) -> None:
    """offset хранится между окнами: Telegram отдаёт только не подтверждённые обновления,
    поэтому уже обработанные /start не придут повторно, а сообщения во время окна не теряются."""
    async with httpx.AsyncClient(timeout=POLL_TIMEOUT_SEC + 10) as client:
        offset = _load_offset()

        while bind.code == code and datetime.now(timezone.utc) < deadline:
            params = {"timeout": POLL_TIMEOUT_SEC, "allowed_updates": '["message"]'}
            if offset is not None:
                params["offset"] = offset
            try:
                r = await client.get(_api("getUpdates"), params=params)
            except Exception as e:
                bind.error = f"Нет связи с Telegram: {e}"
                await asyncio.sleep(3)
                continue
            if r.status_code == 409:
                bind.error = "Бот сейчас занят другой привязкой или вебхуком. Повторите через минуту."
                await asyncio.sleep(3)
                continue
            if r.status_code != 200:
                bind.error = f"Telegram ответил кодом {r.status_code}"
                await asyncio.sleep(3)
                continue
            bind.error = ""
            for upd in r.json().get("result", []):
                offset = upd["update_id"] + 1
                _save_offset(offset)
                msg = upd.get("message") or {}
                text = (msg.get("text") or "").strip()
                chat = msg.get("chat") or {}
                if not text or "id" not in chat:
                    continue
                chat_id = str(chat["id"])
                title = chat.get("title") or " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")])) or (chat.get("username") or chat_id)
                head = text.split()[0]
                cmd = head.split("@")[0].lower()
                arg = text[len(head):].strip()

                if cmd == "/start" and arg == code:
                    await subscribe(chat_id, title)
                    await _reply(client, chat_id, "Подключено. Этот чат будет получать тревоги ClimatGuard.")
                    bind.last_result = f"Подключено: {title}"
                    bind.code = None
                    return
                if cmd == "/start" and arg:
                    await _reply(client, chat_id, "Код устарел или неверен. Откройте ссылку заново в программе ClimatGuard.")
                elif cmd == "/start":
                    await _reply(client, chat_id, "Чтобы подключить уведомления, откройте ссылку или QR-код из программы ClimatGuard.")
                elif cmd == "/stop":
                    removed = await unsubscribe(chat_id)
                    await _reply(client, chat_id, "Уведомления отключены." if removed else "Этот чат и так не подписан.")
                    bind.last_result = f"Отключено: {title}" if removed else bind.last_result


async def start_bind() -> dict:
    """Открывает окно привязки. Возвращает ссылку, код и QR-код в виде data URI."""
    if not telegram_enabled():
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан в .env")
    username = await bot_username()
    if not username:
        raise RuntimeError("Не удалось получить имя бота: проверьте токен")

    if bind.task and not bind.task.done():
        bind.task.cancel()
    code = secrets.token_urlsafe(9)
    deadline = datetime.now(timezone.utc) + timedelta(seconds=BIND_WINDOW_SEC)
    bind.code, bind.expires, bind.error, bind.last_result = code, deadline, "", bind.last_result
    bind.task = asyncio.create_task(_poll_loop(code, deadline))

    link = f"https://t.me/{username}?start={code}"
    qr = segno.make(link, error="m").svg_data_uri(scale=6, border=2)
    return {"code": code, "link": link, "bot_username": username, "qr_data_uri": qr,
            "expires_at": deadline.isoformat(), "window_sec": BIND_WINDOW_SEC}


def cancel_bind() -> None:
    bind.code = None
    if bind.task and not bind.task.done():
        bind.task.cancel()
