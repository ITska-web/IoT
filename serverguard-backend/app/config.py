from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

# Корневой .env в главной папке проекта (IoT/.env)
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    # Чтение из корневого .env (главная папка) + локального .env при наличии
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    SERVERGUARD_API_KEY: str = ""
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    DATABASE_URL: str = "sqlite+aiosqlite:///./serverguard.db"
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    @property
    def cors_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allow_credentials(self) -> bool:
        return "*" not in self.cors_list


settings = Settings()
