from datetime import datetime, timezone
from sqlalchemy import Column, Integer, Float, Boolean, String, DateTime
from app.database import Base


class Telemetry(Base):
    __tablename__ = "telemetry"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    gateway_mac = Column(String(32), index=True)
    emergency = Column(Boolean, default=False)
    power_220v = Column(Boolean)
    battery_v = Column(Float, nullable=True)
    room_temp = Column(Float, nullable=True)
    room_humidity = Column(Float, nullable=True)
    rack_node_mac = Column(String(32), nullable=True)
    rack_online = Column(Boolean, default=False)
    temp_in = Column(Float, nullable=True)
    temp_out = Column(Float, nullable=True)
    delta_t = Column(Float, nullable=True)
    ping_router = Column(Boolean, default=False)
    ping_server = Column(Boolean, default=False)
    ping_internet = Column(Boolean, default=False)


class Config(Base):
    __tablename__ = "config"

    id = Column(Integer, primary_key=True)
    send_interval_s = Column(Integer, default=10)
    ping_target_ip = Column(String(64), default="192.168.1.50")
    max_room_temp = Column(Float, default=28.0)
    min_humidity = Column(Float, default=20.0)
    max_humidity = Column(Float, default=80.0)
    max_temp_in = Column(Float, default=28.0)
    max_temp_out = Column(Float, default=45.0)
    max_delta_t = Column(Float, default=15.0)


class Subscriber(Base):
    """Получатель тревог: личный чат или группа Telegram."""
    __tablename__ = "subscribers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(String(32), unique=True, index=True)
    title = Column(String(128), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# Алиас для совместимости со старым кодом
SystemConfig = Config


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    severity = Column(String(16))  # OK, WARNING, CRITICAL
    type = Column(String(32))
    message = Column(String(255))
