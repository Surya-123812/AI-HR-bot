"""
config.py — Single source of truth for all settings.
WHY: Centralizing config means you change one file, not 20.
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    app_name: str = "HR Agent"
    debug: bool = True
    database_url: str = "sqlite:///./hr_agent.db"
    human_handoff_threshold: float = 0.4
    company_name: str = "TechCorp Inc."
    embedding_model: str = "all-MiniLM-L6-v2"  # Free, small, fast
    vector_store_path: str = "./data/faiss_index"

    class Config:
        env_file = ".env"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
