from fastapi import APIRouter, Security, HTTPException, Depends
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import verify_api_key
from app import notify
from app.database import get_db
from app.models import Subscriber

router = APIRouter(prefix="/api/telegram", tags=["telegram"])


@router.get("/status")
async def telegram_status():
    return {
        "enabled": notify.telegram_enabled(),
        "bot_username": await notify.bot_username() if notify.telegram_enabled() else None,
        "bind": {
            "active": notify.bind.active(),
            "expires_at": notify.bind.expires.isoformat() if notify.bind.expires else None,
            "error": notify.bind.error,
            "last_result": notify.bind.last_result,
        },
        "subscribers": await notify.list_subscribers(),
    }


@router.post("/bind", dependencies=[Security(verify_api_key)])
async def start_binding():
    try:
        return await notify.start_bind()
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/bind/cancel", dependencies=[Security(verify_api_key)])
async def cancel_binding():
    notify.cancel_bind()
    return {"status": "ok"}


@router.delete("/subscribers/{sub_id}", dependencies=[Security(verify_api_key)])
async def remove_subscriber(sub_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(delete(Subscriber).where(Subscriber.id == sub_id))
    await db.commit()
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Подписчик не найден")
    return {"status": "ok"}
