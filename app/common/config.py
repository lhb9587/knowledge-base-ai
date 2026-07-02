from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8-sig", extra="ignore")

    app_name: str = "Knowledge Base AI"
    app_env: str = "development"
    api_cors_origins: str = "http://127.0.0.1:3001"

    database_url: str = "mysql+pymysql://kb_user:kb_password@localhost:3306/knowledge_base_ai"

    upload_dir: Path = Field(default=Path("storage/uploads"))
    vector_db_dir: Path = Field(default=Path("storage/qdrant"))
    qdrant_collection: str = "knowledge_base_text_embedding_v4"

    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_api_key: str | None = None
    dashscope_model: str = "qwen-plus"
    dashscope_embedding_model: str = "text-embedding-v4"
    embedding_provider: str = "dashscope"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.vector_db_dir.mkdir(parents=True, exist_ok=True)
    return settings


settings = get_settings()
