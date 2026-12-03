import httpx
from typing import List, Tuple, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.models import Incident, Config, SystemConfig

_previous_active_incidents: List[str] = []

async def send_telegram(text: str):
    """Асинхронная отправка сообщения в Telegram"""
    if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(
                url, 
                json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"}
            )
    except Exception as e:
        print(f"[TG ERROR]: {e}")

async def evaluate_triage(data, cfg: Config, db: AsyncSession) -> Tuple[str, List[str], Optional[float]]:
    global _previous_active_incidents
    incidents: List[str] = []
    current_severity = "OK"

    # 1. Расчет ΔT (с отсевом значений <= -50)
    delta_t = None
    t_in = data.temp_in if (data.temp_in is not None and data.temp_in > -50.0) else None
    t_out = data.temp_out if (data.temp_out is not None and data.temp_out > -50.0) else None

    if t_in is not None and t_out is not None:
        delta_t = round(t_out - t_in, 1)

    # 2. Питание 220В
    if not data.power_220v:
        msg = "⚡ БЛЭКАУТ: Обрыв ввода 220В! Узел перешел на Li-Po буфер."
        incidents.append(msg)
        current_severity = "CRITICAL"
        db.add(Incident(severity="CRITICAL", type="POWER_LOSS", message=msg))

    # 3. Тройной пинг (кейс сервиса PWS)
    if data.power_220v and data.ping_router and not data.ping_server:
        msg = f"🛠 АВАРИЯ СЕРВЕРА: Хост ({cfg.ping_target_ip}) не отвечает при живой сети и 220В. Вероятен сбой диска/ОС."
        incidents.append(msg)
        current_severity = "CRITICAL"
        db.add(Incident(severity="CRITICAL", type="HOST_DOWN", message=msg))
    elif data.power_220v and not data.ping_router:
        msg = "📡 СБОЙ СЕТИ: Головной свитч/роутер не отвечает на пинг."
        incidents.append(msg)
        if current_severity != "CRITICAL": current_severity = "WARNING"
        db.add(Incident(severity="WARNING", type="ROUTER_DOWN", message=msg))

    # 4. Температурные пороги
    if delta_t is not None and delta_t > cfg.max_delta_t:
        msg = f"🌪 ЛОКАЛЬНЫЙ ПЕРЕГРЕВ: Дельта стойки ΔT={delta_t}°C превысила {cfg.max_delta_t}°C."
        incidents.append(msg)
        current_severity = "CRITICAL"
        db.add(Incident(severity="CRITICAL", type="DELTA_T_HIGH", message=msg))

    if t_out is not None and t_out > cfg.max_temp_out:
        msg = f"🔥 ПЕРЕГРЕВ СТОЙКИ: Выдув сервера {t_out}°C (порог {cfg.max_temp_out}°C)."
        incidents.append(msg)
        current_severity = "CRITICAL"
        db.add(Incident(severity="CRITICAL", type="TEMP_OUT_HIGH", message=msg))

    if data.room_temp is not None and data.room_temp > -50.0 and data.room_temp > cfg.max_room_temp:
        msg = f"❄️ ОТКАЗ КОНДИЦИОНЕРА: Температура зала {data.room_temp}°C (порог {cfg.max_room_temp}°C)."
        incidents.append(msg)
        if current_severity != "CRITICAL": current_severity = "WARNING"
        db.add(Incident(severity="WARNING", type="ROOM_TEMP_HIGH", message=msg))

    # 5. Влажность
    if data.room_humidity is not None and data.room_humidity >= 0:
        if data.room_humidity > cfg.max_humidity:
            msg = f"💧 ВЫСОКАЯ ВЛАЖНОСТЬ: {data.room_humidity}% (риск конденсата)."
            incidents.append(msg)
            if current_severity != "CRITICAL": current_severity = "WARNING"
            db.add(Incident(severity="WARNING", type="HUMIDITY_HIGH", message=msg))
        elif data.room_humidity < cfg.min_humidity:
            msg = f"⚠️ СУХОЙ ВОЗДУХ: {data.room_humidity}% (риск статики)."
            incidents.append(msg)
            if current_severity != "CRITICAL": current_severity = "WARNING"
            db.add(Incident(severity="WARNING", type="HUMIDITY_LOW", message=msg))

    # 6. Отправка в Telegram
    new_alarms = [inc for inc in incidents if inc not in _previous_active_incidents]
    if new_alarms:
        text = f"<b>🚨 ServerGuard IoT [{current_severity}]</b>\n\n" + "\n".join(new_alarms)
        await send_telegram(text)

    # 7. Отбой тревоги
    if not incidents and _previous_active_incidents:
        recovery_text = "<b>✅ ВСЕ СИСТЕМЫ В НОРМЕ</b>\nВсе инциденты устранены. Параметры стабилизированы."
        await send_telegram(recovery_text)

    _previous_active_incidents = incidents
    await db.commit()
    return current_severity, incidents, delta_t