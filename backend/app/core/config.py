"""Application settings loaded from environment variables."""
from __future__ import annotations

import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
TMP_ROOT = Path(tempfile.gettempdir())
DATA_DIR = (TMP_ROOT / "industrial_auth_data") if IS_VERCEL else (BASE_DIR / "data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Ensure Ultralytics writes config inside a writable local directory
os.environ.setdefault("YOLO_CONFIG_DIR", str(DATA_DIR / "ultralytics"))
Path(os.environ["YOLO_CONFIG_DIR"]).mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Industrial Adaptive Authentication & AI Security Intelligence Platform"
    APP_ENV: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "dev-industrial-auth-secret-change-in-production-9f8e7d6c5b4a"
    BIOMETRIC_ENCRYPTION_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False  # Set True in HTTPS production

    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8501,"
        "https://indusshield-frontend.vercel.app"
    )

    DATABASE_URL: str = (
        f"sqlite:///{(TMP_ROOT / 'industrial_auth.db').as_posix()}"
        if IS_VERCEL
        else f"sqlite:///{(BASE_DIR / 'industrial_auth.db').as_posix()}"
    )

    # Computer Vision / Ultralytics YOLO
    ULTRALYTICS_API_KEY: str = ""
    YOLO_MODEL_NAME: str = "yolo11n.pt"
    FACE_SIMILARITY_THRESHOLD: float = 0.35
    VISION_ENABLED: bool = True

    # Location Intelligence
    LOCATION_PROVIDER: str = "hyderabad_demo"  # "hyderabad_demo" | "fortiguard"
    FORTIGUARD_API_KEY: str = ""
    FORTIGUARD_API_URL: str = ""

    # SMTP / Email OTP
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "security@industrial-mfg.local"
    SMTP_USE_TLS: bool = True
    ADMIN_ALERT_EMAIL: str = "admin@industrial-mfg.local"

    # Risk Engine Configurable Weights (sum to 1.0)
    RISK_WEIGHT_FACE: float = 0.35
    RISK_WEIGHT_TYPING: float = 0.25
    RISK_WEIGHT_DEVICE: float = 0.15
    RISK_WEIGHT_LOCATION: float = 0.15
    RISK_WEIGHT_SESSION: float = 0.10

    # OTP settings
    OTP_EXPIRE_MINUTES: int = 5
    OTP_MAX_ATTEMPTS: int = 3

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return "postgresql://" + url[len("postgres://"):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
