from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    embedding_model: str = "intfloat/multilingual-e5-base"
    duckdb_path: Path = Path("data/datathon.duckdb")
    artifacts_path: Path = Path("data/artifacts")
    raw_data_path: Path = Path("data.xlsx")
    n8n_webhook_base_url: str = "http://localhost:5678/webhook"
    api_base_url: str = "http://localhost:8000"
    gemini_batch_size: int = 15
    gemini_requests_per_minute: int = 10
    narrative_training_sample_size: int = 300
    narrative_local_max_labels: int = 3
    narrative_local_uncertainty_threshold: float = 0.60

    @property
    def processed_path(self) -> Path:
        return self.artifacts_path.parent / "processed"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.artifacts_path.mkdir(parents=True, exist_ok=True)
    settings.processed_path.mkdir(parents=True, exist_ok=True)
    settings.duckdb_path.parent.mkdir(parents=True, exist_ok=True)
    return settings
