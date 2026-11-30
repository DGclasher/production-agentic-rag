from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):

    # LLM configuration
    groq_api_key: str
    openrouter_api_key: str
    primary_model: str = "openai/gpt-oss-120b"
    fallback_model: str = "qwen/qwen3.7-flash"
    embedding_model: str = "qwen/qwen3-embedding-8b"

    # LangSmith
    langsmith_api_key: str
    langsmith_project: str = "production_api_1"
    langsmith_tracing: bool = True

    # Application
    app_env: str = "development"
    log_level: str = "INFO"
    rate_limit: str = "20/minute"
    cache_ttl_seconds: int = 300
    max_retries: int = 3
    redis_url: str = "redis://localhost:6379"

    model_config = {"env_file": ".env", "extra": "ignore"}

    def is_production(self) -> bool:
        return self.app_env == "production"

@lru_cache
def get_settings() -> Settings:
    return Settings()
