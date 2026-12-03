import os
from typing import List
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    SERVERGUARD_API_KEY: str = os.getenv("SERVERGUARD_API_KEY", "")
    CORS_ORIGINS: str = os.getenv(
        "CORS_ORIGINS", 
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    )
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./serverguard.db")
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

    @property
    def cors_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

settings = Settings()