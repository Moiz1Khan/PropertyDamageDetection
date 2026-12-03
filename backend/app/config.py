from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
UPLOAD_ROOT = BACKEND_DIR / "uploads"


class Settings(BaseSettings):
    # Reads backend/.env locally; on the server systemd injects deploy/.env.production.
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), extra="ignore")

    app_name: str = "OffmarketStream API"
    secret_key: str = "offmarketstream-fyp-demo-secret-change-in-prod"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7
    database_url: str = "sqlite:///./offmarketstream.db"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "https://prop-iq-eight.vercel.app",
        "http://3.14.42.168",
    ]
    # Env: RENTCAST_API_KEY (deploy/.env.production on Lightsail via systemd EnvironmentFile).
    rentcast_api_key: str = ""

    # Gemini vision (free tier: ~15 requests/min, ~500/day on flash-lite)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 25.0
    gemini_max_images: int = 10
    gemini_rpm_limit: int = 14

    # Wholesaling MAO: (ARV × mao_arv_rule_pct) - rehab - wholesale_fee
    mao_arv_rule_pct: float = 0.70
    wholesale_fee: float = 10_000.0

    # Full-house cosmetic $/sqft: base rate in cosmetic_base_year, + cosmetic_annual_increase_pct of base each later calendar year (inflation).
    cosmetic_base_year: int = 2026
    cosmetic_base_per_sqft: float = 5.0
    cosmetic_annual_increase_pct: float = 0.04

    # Self-train pipeline (S3 + optional Modal GPU)
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "us-east-1"
    train_s3_bucket: str = ""
    train_s3_prefix: str = "offmarketstream"
    training_min_samples: int = 5
    # 0 = unlimited self-learning runs; set TRAINING_MAX_RUNS>0 to cap again
    training_max_runs: int = 0
    modal_token_id: str = ""
    modal_token_secret: str = ""


settings = Settings()
