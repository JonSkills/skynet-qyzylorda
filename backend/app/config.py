"""SKYNET QYZYLORDA — application configuration.

All secrets (Groq API key) live ONLY here via environment / .env file.
Never expose anything to the frontend.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "SKYNET QYZYLORDA"
    app_tagline: str = "AI-Powered Urban Emergency Digital Twin"
    demo_mode: bool = True
    log_level: str = "INFO"

    # --- Database (SQLite for MVP; schema designed to move to PostgreSQL+PostGIS) ---
    database_url: str = "sqlite:///./skynet_qyzylorda.db"

    # --- CORS (frontend dev server / production origin) ---
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- AI (Groq). Key is read from .env on the backend only. ---
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "llama-3.3-70b-versatile"
    ai_timeout_sec: float = 25.0
    max_call_text_len: int = 2000

    # --- GIS ---
    # Empty by default: deterministic straight-line demo routes (safe for live demos).
    # Point to a local/proper OSRM (e.g. http://localhost:5000) to use real road routing.
    osrm_url: str = ""
    osrm_timeout_sec: float = 6.0

    # --- Simulation ---
    sim_tick_sec: float = 0.5          # real seconds between engine ticks
    base_unit_speed_kmh: float = 42.0  # simulated urban emergency vehicle speed
    time_scale: int = 2                # default acceleration multiplier (1, 2, 4)
    arrival_radius_m: float = 25.0     # considered "arrived" within this distance


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def cors_origin_list() -> list[str]:
    return [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
