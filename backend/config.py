from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "mysql+pymysql://root:root@localhost:3306/dq_agent"
    redis_url: str = "redis://localhost:6379/0"
    ollama_url: str = "http://localhost:11434"
    secret_key: str = "change-me-in-production"
    fernet_key: str = ""
    default_llm_model: str = "qwen2.5-coder"
    supported_llm_models: List[str] = [
        "qwen2.5-coder",
        "llama3.1",
        "mistral",
        "deepseek-coder",
    ]

    # Performance defaults
    sample_size: int = 10000
    query_timeout_seconds: int = 60
    max_parallel_rules: int = 5
    max_failed_sample_rows: int = 100

    # Agent defaults
    max_recursion_depth: int = 3
    max_generated_rules_per_iteration: int = 10
    minimum_confidence: float = 0.75
    max_runtime_minutes: int = 30

    # AI workflow agent defaults
    workflow_score_threshold: float = 70.0
    workflow_failure_rate_threshold: float = 70.0
    workflow_max_scans: int = 3

    # Auth
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    default_admin_username: str = "admin"
    default_admin_password: str = "admin123"
    default_admin_role: str = "admin"

    cors_origins: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
