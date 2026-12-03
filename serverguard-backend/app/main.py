import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, Header, HTTPException, Security, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.config import settings
from app.database import Base, engine, async_session, get_db
from app.models import Telemetry, Config, Incident
from app.schemas import (
    TelemetryInSchema, ConfigUpdateSchema, StatusResponseSchema,
    HistoryPointSchema, IncidentOutSchema, SyncRequestSchema, SyncResponseSchema
)
from app.triage import evaluate_triage, send_telegram, _previous_active_incidents

_gateway_was_online: Optional[bool] = None

# Пункт 6: Фоновый воркер Heartbeat (> 30 сек)
async def heartbeat_watchdog():
    global _gateway_was_online
    print("[WATCHDOG] 🐕 Фоновый воркер контроля пульса запущен (>30 с)")
    
    while True:
        try:
            await asyncio.sleep(10)
            async with async_session() as db:
                cfg_res = await db.execute(select(Config).where(Config.id == 1))
                cfg = cfg_res.scalar_one_or_none()
                if not cfg:
                    continue

                threshold_sec = max(cfg.send_interval_s * 3, 30)

                last_res = await db.execute(select(Telemetry).order_by(desc(Telemetry.timestamp)).limit(1))
                last = last_res.scalar_one_or_none()

                if not last:
                    continue

                now = datetime.now(timezone.utc)
                ts = last.timestamp.replace(tzinfo=timezone.utc) if last.timestamp.tzinfo is None else last.timestamp
                diff_sec = int((now - ts).total_seconds())
                is_online = (diff_sec <= threshold_sec)

                if _gateway_was_online is True and not is_online:
                    _gateway_was_online = False
                    msg = f"🚨 ПОТЕРЯ СВЯЗИ: Шлюз ServerGuard молчит {diff_sec} с (порог {threshold_sec} с)! Возможен блэкаут."
                    db.add(Incident(severity="CRITICAL", type="GATEWAY_OFFLINE", message=msg))
                    await db.commit()
                    await send_telegram(f"<b>{msg}</b>")

                elif _gateway_was_online is False and is_online:
                    _gateway_was_online = True
                    msg = "✅ СВЯЗЬ ВОССТАНОВЛЕНА: Шлюз ServerGuard снова в сети."
                    db.add(Incident(severity="OK", type="GATEWAY_ONLINE", message=msg))
                    await db.commit()
                    await send_telegram(f"<b>{msg}</b>")

                elif _gateway_was_online is None:
                    _gateway_was_online = is_online

        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"[WATCHDOG ERROR]: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with async_session() as session:
        res = await session.execute(select(Config).where(Config.id == 1))
        if not res.scalar_one_or_none():
            session.add(Config(id=1))
            await session.commit()

    watchdog_task = asyncio.create_task(heartbeat_watchdog())
    yield
    watchdog_task.cancel()
    try:
        await watchdog_task
    except asyncio.CancelledError:
        pass

app = FastAPI(title="ServerGuard IoT Backend API", version="1.0.0", lifespan=lifespan)

# Пункт 3: CORS с явными адресами фронтенда
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Пункт 4: Авторизация опциональна в dev-режиме (если SERVERGUARD_API_KEY пустой в .env)
async def verify_api_key(x_api_key: Optional[str] = Header(None)):
    if not settings.SERVERGUARD_API_KEY:
        return  # В dev-режиме ключ не требуется
    if x_api_key != settings.SERVERGUARD_API_KEY:
        raise HTTPException(status_code=403, detail="Доступ запрещен: неверный X-API-Key")

@app.get("/health")
async def healthcheck():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}

# Пункт 6: Экспорт метрик для Prometheus
@app.get("/api/metrics")
async def prometheus_metrics(db: AsyncSession = Depends(get_db)):
    last_res = await db.execute(select(Telemetry).order_by(desc(Telemetry.timestamp)).limit(1))
    last = last_res.scalar_one_or_none()

    lines = []
    lines.append("# HELP serverguard_gateway_online Статус шлюза (1=онлайн, 0=офлайн)")
    lines.append("# TYPE serverguard_gateway_online gauge")
    online_val = 1 if (_gateway_was_online is True) else 0
    lines.append(f"serverguard_gateway_online {online_val}")

    if last:
        lines.append("# HELP serverguard_power_220v Наличие сети 220В (1=есть, 0=нет)")
        lines.append("# TYPE serverguard_power_220v gauge")
        lines.append(f"serverguard_power_220v {1 if last.power_220v else 0}")

        if last.battery_v is not None:
            lines.append("# HELP serverguard_battery_volts Напряжение Li-Po батареи")
            lines.append("# TYPE serverguard_battery_volts gauge")
            lines.append(f"serverguard_battery_volts {last.battery_v:.2f}")

        if last.room_temp is not None and last.room_temp > -50:
            lines.append("# HELP serverguard_room_temperature Температура в зале (C)")
            lines.append("# TYPE serverguard_room_temperature gauge")
            lines.append(f"serverguard_room_temperature {last.room_temp:.1f}")

        if last.temp_in is not None and last.temp_in > -50:
            lines.append("# HELP serverguard_rack_temp_in Температура вдува стойки (C)")
            lines.append("# TYPE serverguard_rack_temp_in gauge")
            lines.append(f"serverguard_rack_temp_in {last.temp_in:.1f}")

        if last.temp_out is not None and last.temp_out > -50:
            lines.append("# HELP serverguard_rack_temp_out Температура выдува стойки (C)")
            lines.append("# TYPE serverguard_rack_temp_out gauge")
            lines.append(f"serverguard_rack_temp_out {last.temp_out:.1f}")

        if last.delta_t is not None:
            lines.append("# HELP serverguard_delta_t Дельта выдув/вдув (C)")
            lines.append("# TYPE serverguard_delta_t gauge")
            lines.append(f"serverguard_delta_t {last.delta_t:.1f}")

    return Response(content="\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")

@app.post("/api/telemetry")
async def receive_telemetry(payload: TelemetryInSchema, db: AsyncSession = Depends(get_db)):
    global _gateway_was_online
    _gateway_was_online = True

    cfg_res = await db.execute(select(Config).where(Config.id == 1))
    cfg = cfg_res.scalar_one()

    severity, incidents, delta_t = await evaluate_triage(payload, cfg, db)

    t_in = payload.temp_in if (payload.temp_in is not None and payload.temp_in > -50.0) else None
    t_out = payload.temp_out if (payload.temp_out is not None and payload.temp_out > -50.0) else None
    r_temp = payload.room_temp if (payload.room_temp is not None and payload.room_temp > -50.0) else None
    r_hum = payload.room_humidity if (payload.room_humidity is not None and payload.room_humidity >= 0) else None

    entry = Telemetry(
        gateway_mac=payload.gateway_mac,
        emergency=payload.emergency,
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

# Пункт 5: Синхронизация отдает оба поля
@app.post("/api/sync", response_model=SyncResponseSchema)
async def sync_gateway(req: SyncRequestSchema, db: AsyncSession = Depends(get_db)):
    cfg_res = await db.execute(select(Config).where(Config.id == 1))
    cfg = cfg_res.scalar_one()
    return SyncResponseSchema(
        status="ok",
        interval_s=cfg.send_interval_s,
        send_interval_s=cfg.send_interval_s,
        ping_target_ip=cfg.ping_target_ip
    )

@app.get("/api/status", response_model=StatusResponseSchema)
async def get_status(db: AsyncSession = Depends(get_db)):
    cfg_res = await db.execute(select(Config).where(Config.id == 1))
    cfg = cfg_res.scalar_one()

    last_res = await db.execute(select(Telemetry).order_by(desc(Telemetry.timestamp)).limit(1))
    last = last_res.scalar_one_or_none()

    config_dict = {
        "send_interval_s": cfg.send_interval_s,
        "interval_s": cfg.send_interval_s,
        "ping_target_ip": cfg.ping_target_ip,
        "max_room_temp": cfg.max_room_temp,
        "min_humidity": cfg.min_humidity,
        "max_humidity": cfg.max_humidity,
        "max_temp_in": cfg.max_temp_in,
        "max_temp_out": cfg.max_temp_out,
        "max_delta_t": cfg.max_delta_t,
    }

    if not last:
        return StatusResponseSchema(
            gateway_online=False,
            last_seen_sec_ago=None,
            severity="OK",
            config=config_dict
        )

    now = datetime.now(timezone.utc)
    ts = last.timestamp.replace(tzinfo=timezone.utc) if last.timestamp.tzinfo is None else last.timestamp
    seconds_ago = int((now - ts).total_seconds())
    gateway_online = (seconds_ago <= max(cfg.send_interval_s * 3, 30))

    if not gateway_online:
        severity = "CRITICAL"
    elif any("⚡" in s or "🛠" in s or "🔥" in s or "🌪" in s for s in _previous_active_incidents):
        severity = "CRITICAL"
    elif _previous_active_incidents:
        severity = "WARNING"
    else:
        severity = "OK"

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

@app.get("/api/history", response_model=List[HistoryPointSchema])
async def get_history(
    limit: int = 60,
    hours: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    query = select(Telemetry)
    if hours:
        since = datetime.now(timezone.utc) - timedelta(hours=hours)
        query = query.where(Telemetry.timestamp >= since)

    query = query.order_by(desc(Telemetry.timestamp)).limit(limit)
    res = await db.execute(query)
    rows = list(res.scalars().all())
    rows.reverse()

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

# Пункт 4: Защита эндпоинта
@app.post("/api/config", dependencies=[Security(verify_api_key)])
async def update_config(payload: ConfigUpdateSchema, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Config).where(Config.id == 1))
    cfg = res.scalar_one()

    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(cfg, key, value)

    await db.commit()
    return {"status": "ok", "message": "Конфигурация успешно обновлена"}