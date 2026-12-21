from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import Optional, List


# --- 1. ТЕЛЕМЕТРИЯ ОТ ШЛЮЗА (POST /api/telemetry) ---
class TelemetryInSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")
    gateway_mac: str
    emergency: bool = False
    power_220v: bool
    battery_v: Optional[float] = None
    room_temp: Optional[float] = None
    room_humidity: Optional[float] = None
    rack_node_mac: Optional[str] = None
    rack_online: bool = False
    temp_in: Optional[float] = None
    temp_out: Optional[float] = None
    delta_t: Optional[float] = None
    ping_router: bool = False
    ping_server: bool = False
    ping_internet: bool = False


# --- 2. СИНХРОНИЗАЦИЯ ШЛЮЗА (POST /api/sync) ---
class SyncResponseSchema(BaseModel):
    status: str = "ok"
    interval_s: int          # то, что ждет прошивка
    send_interval_s: int     # для обратной совместимости
    ping_target_ip: str


class SyncRequestSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")
    gateway_mac: str
    gateway_ip: Optional[str] = None


# --- 3. ОБНОВЛЕНИЕ КОНФИГА С ФРОНТА (POST /api/config) ---
class ConfigUpdateSchema(BaseModel):
    # extra="forbid": опечатка в имени поля даёт 422, а не молча игнорируется
    model_config = ConfigDict(extra="forbid")
    send_interval_s: Optional[int] = Field(None, ge=2, le=300)
    ping_target_ip: Optional[str] = None
    max_room_temp: Optional[float] = Field(None, ge=0, le=100)
    min_humidity: Optional[float] = Field(None, ge=0, le=100)
    max_humidity: Optional[float] = Field(None, ge=0, le=100)
    max_temp_in: Optional[float] = Field(None, ge=0, le=100)
    max_temp_out: Optional[float] = Field(None, ge=0, le=120)
    max_delta_t: Optional[float] = Field(None, ge=1, le=100)

    @field_validator("ping_target_ip")
    @classmethod
    def _ipv4(cls, v):
        if v is None:
            return v
        import ipaddress
        try:
            ipaddress.IPv4Address(v)
        except ValueError:
            raise ValueError("Некорректный IPv4-адрес")
        return v


# --- 4. ЖУРНАЛ ИНЦИДЕНТОВ (GET /api/incidents) ---
class IncidentOutSchema(BaseModel):
    id: int
    timestamp: str
    severity: str
    type: str
    message: str


# --- 5. ТОЧКА ИСТОРИИ (GET /api/history) ---
class HistoryPointSchema(BaseModel):
    timestamp: str
    temp_in: Optional[float] = None
    temp_out: Optional[float] = None
    delta_t: Optional[float] = None
    room_temp: Optional[float] = None


# --- 6. ПОЛНЫЙ СТАТУС ДЛЯ ДАШБОРДА (GET /api/status) ---
class StatusResponseSchema(BaseModel):
    gateway_online: bool
    last_seen_sec_ago: Optional[int] = None
    severity: str = "OK"
    power_220v: Optional[bool] = None
    battery_v: Optional[float] = None
    room_temp: Optional[float] = None
    room_humidity: Optional[float] = None
    rack_node_mac: Optional[str] = None
    rack_online: bool = False
    temp_in: Optional[float] = None
    temp_out: Optional[float] = None
    delta_t: Optional[float] = None
    ping_router: Optional[bool] = None
    ping_server: Optional[bool] = None
    ping_internet: Optional[bool] = None
    active_incidents: List[str] = []
    config: dict
