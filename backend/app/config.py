"""Application configuration loaded from environment variables or `.env`."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Central settings for the Personalized Proactive AI Tutor backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Personalized Proactive AI Tutor API"
    app_version: str = "0.1.0-phase1"
    debug: bool = True

    # Database: supports postgresql+psycopg://... (Docker / Neon / Supabase) or sqlite:///...
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'storage' / 'tutor_dev.db').as_posix()}"

    # Media & file storage
    storage_root: Path = BACKEND_DIR / "storage"

    # Auth / RBAC
    jwt_secret_key: str = "dev-only-secret-change-in-prod"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 720

    # CORS origins for React + Vite frontend
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Embedding / RAG settings
    embedding_dim: int = 256
    chunk_word_target: int = 450
    chunk_word_overlap: int = 80

    # Swappable LLM bridge settings
    llm_provider: str = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Optional Voice Cloning provider settings
    openvoice_url: str = ""
    minimax_api_key: str = ""
    minimax_group_id: str = ""

    # Optional Redis URL (classroom scale)
    redis_url: str = ""


settings = Settings()
settings.storage_root.mkdir(parents=True, exist_ok=True)
