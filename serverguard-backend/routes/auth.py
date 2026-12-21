from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import auth
from app.config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class Setup(Credentials):
    telegram_token: str = ""


@router.get("/state")
async def state(request: Request):
    return {
        "password_set": auth.password_set(),
        "logged_in": auth.session_valid(request.cookies.get(auth.SESSION_COOKIE)),
        "telegram_configured": bool(settings.TELEGRAM_BOT_TOKEN.strip()),
    }


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(auth.SESSION_COOKIE, token, max_age=auth.SESSION_TTL, httponly=True, samesite="lax")


@router.post("/setup")
async def setup(body: Setup, response: Response):
    if auth.password_set():
        raise HTTPException(status_code=409, detail="Пароль уже задан")
    auth.set_password(body.password)
    if body.telegram_token.strip():
        settings.TELEGRAM_BOT_TOKEN = body.telegram_token.strip()
        from app.notify import save_env_value
        save_env_value("TELEGRAM_BOT_TOKEN", body.telegram_token.strip())
    _set_cookie(response, auth.new_session())
    return {"status": "ok"}


@router.post("/login")
async def login(body: Credentials, response: Response):
    if not auth.check_password(body.password):
        raise HTTPException(status_code=403, detail="Неверный пароль")
    _set_cookie(response, auth.new_session())
    return {"status": "ok"}


@router.post("/logout")
async def logout(request: Request, response: Response):
    auth.drop_session(request.cookies.get(auth.SESSION_COOKIE))
    response.delete_cookie(auth.SESSION_COOKIE)
    return {"status": "ok"}
