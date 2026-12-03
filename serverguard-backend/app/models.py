from sqlalchemy.orm import declarative_base
from sqlalchemy import Column, Integer, Float, Boolean, String, DateTime
from datetime import datetime, timezone

Base = declarative_base()

class Telemetry(Base):
    __tablename__ = "telemetry"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    gateway_mac = Column(String(32), index=True)
    power_220v = Column(Boolean)
    battery_v = Column(Float, nullable=True)
    room_temp = Column(Float, nullable=True)
    room_humidity = Column(Float, nullable=True)
    rack_node_mac = Column(String(32), nullable=True)
    rack_online = Column(Boolean, default=False)
    temp_in = Column(Float, nullable=True)
    temp_out = Column(Float, nullable=True)
    delta_t = Column(Float, nullable=True)
    ping_router = Column(Boolean)
    ping_server = Column(Boolean)
    ping_internet = Column(Boolean)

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

class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    severity = Column(String(16))  # WARNING, CRITICAL
    type = Column(String(32))      # POWER_LOSS, OVERHEAT, PWS_DOWN, etc.
    message = Column(String(255))