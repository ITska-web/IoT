import os
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from fastapi import FastAPI, Depends, Header, HTTPException, Security, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select, desc

from models import Base, Telemetry, Config, Incident
from schemas import (
    TelemetryInSchema, ConfigUpdateSchema, StatusResponseSchema,
    HistoryPointSchema, IncidentOutSchema, SyncRequestSchema, SyncResponseSchema
)
from triage import evaluate_triage

DB_URL = "sqlite+aiosqlite:///./serverguard.db"
API_KEY = os.getenv("SERVERGUARD_API_KEY", "serverguard_secret_key_2026")

engine = create_async_engine(DB_URL, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)

app = FastAPI(title="ServerGuard IoT Backend API", version="1.0.0")

# Пункт 2: CORS (можно указать точный адрес фронтенда, например "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def get_db():
    async with async_session() as session:
        yield session

# Пункт 2: Защита изменения конфига ключом
async def verify_api_key(x_api_key: Optional[str] = Header(None)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Доступ запрещен: неверный X-API-Key")

@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Создаем конфиг по умолчанию, если таблица пуста
    async with async_session() as session:
        res = await session.execute(select(Config).where(Config.id == 1))
        if not res.scalar_one_or_none():
            session.add(Config(id=1))
            await session.commit()

# --- 1. ПРИЕМ ТЕЛЕМЕТРИИ ОТ ШЛЮЗА (POST /api/telemetry) ---
@app.post("/api/telemetry")
async def receive_telemetry(payload: TelemetryInSchema, db: AsyncSession = Depends(get_db)):
    cfg_res = await db.execute(select(Config).where(Config.id == 1))
    cfg = cfg_res.scalar_one()

    # Запуск триаж-движка
    severity, incidents, delta_t = await evaluate_triage(payload, cfg, db)

    # Сохраняем срез телеметрии (значения <= -50 пишем как None)
    t_in = payload.temp_in if (payload.temp_in is not None and payload.temp_in > -50.0) else None
    t_out = payload.temp_out if (payload.temp_out is not None and payload.temp_out > -50.0) else None
    r_temp = payload.room_temp if (payload.room_temp is not None and payload.room_temp > -50.0) else None
    r_hum = payload.room_humidity if (payload.room_humidity is not None and payload.room_humidity >= 0) else None

    entry = Telemetry(
        gateway_mac=payload.gateway_mac,
        power_220v=payload.power_220v,
        battery_v=payload.battery_v,
        room_temp=r_temp,
        room_humidity=r_hum,
        rack_node_mac=payload.rack_node_mac,
        rack_online=payload.rack_online,
        temp_in=t_in,
        temp_out=t_out,
        delta_t=delta_t,
        ping_router=payload.ping_router,
        ping_server=payload.ping_server,
        ping_internet=payload.ping_internet
    )
    db.add(entry)
    await db.commit()

    return {"status": "ok", "severity": severity, "active_incidents": incidents}

# --- 2. СИНХРОНИЗАЦИЯ ШЛЮЗА ПРИ ВКЛЮЧЕНИИ (POST /api/sync) ---
@app.post("/api/sync", response_model=SyncResponseSchema)
async def sync_gateway(req: SyncRequestSchema, db: AsyncSession = Depends(get_db)):
    cfg_res = await db.execute(select(Config).where(Config.id == 1))
    cfg = cfg_res.scalar_one()
    return SyncResponseSchema(
        status="ok",
        send_interval_s=cfg.send_interval_s,
        ping_target_ip=cfg.ping_target_ip
    )

# --- 3. ПОЛНЫЙ СТАТУС ДЛЯ ФРОНТЕНДА (GET /api/status) ---
@app.get("/api/status", response_model=StatusResponseSchema)
async def get_status(db: AsyncSession = Depends(get_db)):
    cfg_res = await db.execute(select(Config).where(Config.id == 1))
    cfg = cfg_res.scalar_one()

    last_res = await db.execute(select(Telemetry).order_by(desc(Telemetry.timestamp)).limit(1))
    last = last_res.scalar_one_or_none()

    config_dict = {
        "send_interval_s": cfg.send_interval_s,
        "ping_target_ip": cfg.ping_target_ip,
        "max_room_temp": cfg.max_room_temp,
        "min_humidity": cfg.min_humidity,
        "max_humidity": cfg.max_humidity,
        "max_temp_in": cfg.max_temp_in,
        "max_temp_out": cfg.max_temp_out,
        "max_delta_t": cfg.max_delta_t,
    }

    # Пункт 8: Если данных еще нет, отдаем None (null), а не 0.0
    if not last:
        return StatusResponseSchema(
            gateway_online=False,
            last_seen_sec_ago=None,
            severity="OK",
            config=config_dict
        )

    # Расчет онлайна шлюза
    now = datetime.now(timezone.utc)
    ts = last.timestamp.replace(tzinfo=timezone.utc) if last.timestamp.tzinfo is None else last.timestamp
    seconds_ago = int((now - ts).total_seconds())
    gateway_online = seconds_ago <= (cfg.send_interval_s * 3)

    from triage import _previous_active_incidents
    severity = "CRITICAL" if not gateway_online else ("CRITICAL" if any("⚡" in s or "🛠" in s or "🔥" in s or "🌪" in s for s in _previous_active_incidents) else ("WARNING" if _previous_active_incidents else "OK"))

    return StatusResponseSchema(
        gateway_online=gateway_online,
        last_seen_sec_ago=seconds_ago,
        severity=severity,
        power_220v=last.power_220v,
        battery_v=last.battery_v,
        room_temp=last.room_temp,
        room_humidity=last.room_humidity,
        rack_node_mac=last.rack_node_mac,
        rack_online=last.rack_online,
        temp_in=last.temp_in,
        temp_out=last.temp_out,
        delta_t=last.delta_t,
        ping_router=last.ping_router,
        ping_server=last.ping_server,
        ping_internet=last.ping_internet,
        active_incidents=_previous_active_incidents,
        config=config_dict
    )

# --- 4. ИСТОРИЯ ДЛЯ ГРАФИКОВ (GET /api/history) ---
@app.get("/api/history", response_model=List[HistoryPointSchema])
async def get_history(
    limit: int = 60,
    hours: Optional[int] = Query(None, description="Фильтр за последние N часов"),
    db: AsyncSession = Depends(get_db)
):
    query = select(Telemetry)
    if hours:
        since = datetime.now(timezone.utc) - timedelta(hours=hours)
        query = query.where(Telemetry.timestamp >= since)
    
    query = query.order_by(desc(Telemetry.timestamp)).limit(limit)
    res = await db.execute(query)
    rows = list(res.scalars().all())
    rows.reverse() # По хронологии: от старых к новым

    # Пункт 5: Возвращаем ISO-8601 дату и время
    return [
        HistoryPointSchema(
            timestamp=(r.timestamp.replace(tzinfo=timezone.utc) if r.timestamp.tzinfo is None else r.timestamp).isoformat(),
            temp_in=r.temp_in,
            temp_out=r.temp_out,
            delta_t=r.delta_t,
            room_temp=r.room_temp
        )
        for r in rows
    ]

# --- 5. ЖУРНАЛ СОБЫТИЙ (GET /api/incidents) (Пункт 4) ---
@app.get("/api/incidents", response_model=List[IncidentOutSchema])
async def get_incidents(limit: int = 50, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Incident).order_by(desc(Incident.timestamp)).limit(limit))
    rows = res.scalars().all()
    return [
        IncidentOutSchema(
            id=r.id,
            timestamp=(r.timestamp.replace(tzinfo=timezone.utc) if r.timestamp.tzinfo is None else r.timestamp).isoformat(),
            severity=r.severity,
            type=r.type,
            message=r.message
        )
        for r in rows
    ]

# --- 6. ОБНОВЛЕНИЕ КОНФИГА С ЗАЩИТОЙ (POST /api/config) (Пункт 2) ---
@app.post("/api/config", dependencies=[Security(verify_api_key)])
async def update_config(payload: ConfigUpdateSchema, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Config).where(Config.id == 1))
    cfg = res.scalar_one()

    # Частичное обновление только переданных полей
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(cfg, key, value)

    await db.commit()
    return {"status": "ok", "message": "Конфигурация успешно обновлена"}