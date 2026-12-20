import httpx
from typing import List, Tuple, Optional, Set, Dict
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.models import Incident, Config

class TriageStateManager:
    """Хранит текущее состояние активных аварий (защита от потери ссылок в Python)"""
    def __init__(self):
        self.active_incidents: List[str] = []
        self.active_types: Set[str] = set()
        self.current_severity: str = "OK"

    def get_state(self) -> Tuple[str, List[str]]:
        return self.current_severity, list(self.active_incidents)

    def set_state(self, severity: str, incidents: List[str], types: Set[str]):
        self.current_severity = severity
        self.active_incidents = list(incidents)
        self.active_types = set(types)

triage_state = TriageStateManager()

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
    current_incidents: List[str] = []
    # Словарь новых типов аварий в этом цикле: { "TYPE": (severity, message) }
    new_types_map: Dict[str, Tuple[str, str]] = {}
    current_severity = "OK"

    # Расчет ΔT (только если оба датчика на связи)
    delta_t = None
    t_in = data.temp_in if (data.temp_in is not None and data.temp_in > -50.0) else None
    t_out = data.temp_out if (data.temp_out is not None and data.temp_out > -50.0) else None

    if t_in is not None and t_out is not None:
        delta_t = round(t_out - t_in, 1)

    # 1. Питание 220В
    if not data.power_220v:
        msg = "⚡ БЛЭКАУТ: Обрыв ввода 220В! Узел перешел на Li-Po буфер."
        current_incidents.append(msg)
        new_types_map["POWER_LOSS"] = ("CRITICAL", msg)
        current_severity = "CRITICAL"

    # 2. Тройной пинг
    if data.power_220v and data.ping_router and not data.ping_server:
        msg = f"🛠 АВАРИЯ СЕРВЕРА: Хост ({cfg.ping_target_ip}) не отвечает при живой сети и 220В."
        current_incidents.append(msg)
        new_types_map["HOST_DOWN"] = ("CRITICAL", msg)
        current_severity = "CRITICAL"
    elif data.power_220v and not data.ping_router:
        msg = "📡 СБОЙ СЕТИ: Головной роутер/свитч не отвечает на пинг."
        current_incidents.append(msg)
        new_types_map["ROUTER_DOWN"] = ("WARNING", msg)
        if current_severity != "CRITICAL": current_severity = "WARNING"

    # 3. Климат стойки (ПРОВЕРЯЕМ ТОЛЬКО ЕСЛИ СТОЙКА ОНЛАЙН!)
    if data.rack_online:
        if delta_t is not None and delta_t > cfg.max_delta_t:
            msg = f"🌪 ЛОКАЛЬНЫЙ ПЕРЕГРЕВ: Дельта стойки ΔT={delta_t}°C превысила {cfg.max_delta_t}°C."
            current_incidents.append(msg)
            new_types_map["DELTA_T_HIGH"] = ("CRITICAL", msg)
            current_severity = "CRITICAL"

        if t_out is not None and t_out > cfg.max_temp_out:
            msg = f"🔥 ПЕРЕГРЕВ СТОЙКИ: Выдув сервера {t_out}°C (порог {cfg.max_temp_out}°C)."
            current_incidents.append(msg)
            new_types_map["TEMP_OUT_HIGH"] = ("CRITICAL", msg)
            current_severity = "CRITICAL"

    # 4. Климат зала
    if data.room_temp is not None and data.room_temp > -50.0 and data.room_temp > cfg.max_room_temp:
        msg = f"❄️ ОТКАЗ КОНДИЦИОНЕРА: Температура зала {data.room_temp}°C (порог {cfg.max_room_temp}°C)."
        current_incidents.append(msg)
        new_types_map["ROOM_TEMP_HIGH"] = ("WARNING", msg)
        if current_severity != "CRITICAL": current_severity = "WARNING"

    if data.room_humidity is not None and data.room_humidity >= 0:
        if data.room_humidity > cfg.max_humidity:
            msg = f"💧 ВЫСОКАЯ ВЛАЖНОСТЬ: {data.room_humidity}% (риск конденсата)."
            current_incidents.append(msg)
            new_types_map["HUMIDITY_HIGH"] = ("WARNING", msg)
            if current_severity != "CRITICAL": current_severity = "WARNING"
        elif data.room_humidity < cfg.min_humidity:
            msg = f"⚠️ СУХОЙ ВОЗДУХ: {data.room_humidity}% (риск статики)."
            current_incidents.append(msg)
            new_types_map["HUMIDITY_LOW"] = ("WARNING", msg)
            if current_severity != "CRITICAL": current_severity = "WARNING"

    # --- ЗАЩИТА ОТ СПАМА В БД И TELEGRAM ---
    current_types = set(new_types_map.keys())
    new_alarms_to_log = current_types - triage_state.active_types

    # Пишем в БД ТОЛЬКО те аварии, которые только что начались!
    for inc_type in new_alarms_to_log:
        sev, message = new_types_map[inc_type]
        db.add(Incident(severity=sev, type=inc_type, message=message))

    # Отправляем в Telegram только новые аварии
    new_messages = [new_types_map[t][1] for t in new_alarms_to_log]
    if new_messages:
        text = f"<b>🚨 ServerGuard IoT [{current_severity}]</b>\n\n" + "\n".join(new_messages)
        await send_telegram(text)

    # Отбой тревоги
    if not current_incidents and triage_state.active_incidents:
        rec_msg = "✅ ВСЕ СИСТЕМЫ В НОРМЕ: Параметры стабилизированы."
        db.add(Incident(severity="OK", type="ALL_RESOLVED", message=rec_msg))
        await send_telegram(f"<b>{rec_msg}</b>")

    # Сохраняем актуальное состояние в менеджер
    triage_state.set_state(current_severity, current_incidents, current_types)
    await db.commit()

    return current_severity, current_incidents, delta_t