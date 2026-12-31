"""Application settings loaded from backend/.env (never hardcode secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Existing process environment variables win over values in .env.
load_dotenv(BACKEND_DIR / ".env", override=False)


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _default_upload_dir() -> Path:
    override = os.getenv("UPLOAD_DIR", "").strip()
    if override:
        return Path(override)
    if os.getenv("VERCEL"):
        return Path("/tmp/verity_uploads")
    return BACKEND_DIR / "uploads"


def _normalize_db_url(url: str) -> str:
    """Hosted providers often hand out postgres:// URLs; force the psycopg (v3) driver."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: _normalize_db_url(
            os.getenv(
                "DATABASE_URL",
                "postgresql+psycopg://postgres:postgres@localhost:5432/verity",
            )
        )
    )

    llm_mode: str = field(
        default_factory=lambda: (
            "ollama" if os.getenv("LLM_MODE", "cloud").strip().lower() == "ollama" else "cloud"
        )
    )
    llm_fallback_on_error: bool = field(
        default_factory=lambda: _bool(os.getenv("LLM_FALLBACK_ON_ERROR"), True)
    )
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip())
    nvidia_api_key: str = field(default_factory=lambda: os.getenv("NVIDIA_API_KEY", "").strip())
    agent1_model: str = field(
        default_factory=lambda: os.getenv("AGENT1_MODEL", "openai/gpt-oss-20b").strip()
    )
    agent2_model: str = field(
        default_factory=lambda: os.getenv("AGENT2_MODEL", "qwen/qwen3.8-27b").strip()
    )
    agent3_model: str = field(
        default_factory=lambda: os.getenv(
            "AGENT3_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"
        ).strip()
    )
    agent4_model: str = field(
        default_factory=lambda: os.getenv(
            "AGENT4_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b"
        ).strip()
    )
    agent5_model: str = field(
        default_factory=lambda: os.getenv("AGENT5_MODEL", "openai/gpt-oss-120b").strip()
    )

    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "llama3.2:1b"))
    ollama_base_url: str = field(
        default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    )

    github_client_id: str = field(default_factory=lambda: os.getenv("GITHUB_CLIENT_ID", ""))
    github_client_secret: str = field(
        default_factory=lambda: os.getenv("GITHUB_CLIENT_SECRET", "")
    )
    github_redirect_uri: str = field(
        default_factory=lambda: os.getenv(
            "GITHUB_REDIRECT_URI", "http://localhost:8000/api/auth/github/callback"
        )
    )
    github_oauth_scope: str = field(
        default_factory=lambda: os.getenv("GITHUB_OAUTH_SCOPE", "read:user repo")
    )

    frontend_url: str = field(
        default_factory=lambda: os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    )
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv(
                "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if o.strip()
        ]
    )

    is_vercel: bool = field(default_factory=lambda: bool(os.getenv("VERCEL")))
    session_secret: str = field(default_factory=lambda: os.getenv("SESSION_SECRET", "").strip())
    session_cookie_name: str = field(
        default_factory=lambda: os.getenv("SESSION_COOKIE_NAME", "verity_session")
    )
    session_ttl_seconds: int = field(
        default_factory=lambda: int(os.getenv("SESSION_TTL_SECONDS", "28800"))
    )
    cookie_secure: bool = field(
        default_factory=lambda: _bool(os.getenv("COOKIE_SECURE"), bool(os.getenv("VERCEL")))
    )

    upload_dir: Path = field(default_factory=_default_upload_dir)
    max_upload_bytes: int = 5 * 1024 * 1024

    @property
    def github_oauth_configured(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret)


settings = Settings()
