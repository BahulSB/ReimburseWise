"""Environment-based application configuration.

Settings are read from environment variables (and an optional ``backend/.env``
file). All variables use the ``REIMBURSEWISE_`` prefix, for example::

    REIMBURSEWISE_APP_ENV=production
    REIMBURSEWISE_DEBUG=false
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Application settings loaded from the environment."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        env_prefix="REIMBURSEWISE_",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ReimburseWise API"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_prefix: str = Field(default="/api", pattern=r"^/")

    # Prototype FinOps rates. These illustrative defaults are NOT real provider
    # prices. Every value can be overridden with a REIMBURSEWISE_* environment
    # variable or backend/.env.
    llm_input_cost_per_1k_tokens_inr: float = Field(default=0.05, ge=0)
    llm_output_cost_per_1k_tokens_inr: float = Field(default=0.15, ge=0)
    embedding_cost_per_1k_tokens_inr: float = Field(default=0.002, ge=0)
    vectordb_cost_per_query_inr: float = Field(default=0.001, ge=0)
    retrieval_cost_per_candidate_inr: float = Field(default=0.0002, ge=0)
    rerank_cost_per_pair_inr: float = Field(default=0.0005, ge=0)
    context_compression_cost_per_1k_tokens_inr: float = Field(
        default=0.002, ge=0
    )
    ingestion_cost_inr: float = Field(default=300.0, ge=0)
    expected_policy_lifetime_queries: int = Field(default=30_000, gt=0)
    monthly_infra_cost_inr: float = Field(default=2_000.0, ge=0)
    expected_monthly_queries: int = Field(default=50_000, gt=0)

    @property
    def health_url(self) -> str:
        """Return the fully-qualified application health endpoint path."""

        return f"{self.api_prefix.rstrip('/')}/health"


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance for the current process."""

    return Settings()
