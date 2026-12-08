"""Application configuration loaded exclusively from environment variables."""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from typing import Dict, List, Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ScoringPolicyConfig(BaseSettings):
    """Configurable weights and mandatory gate thresholds for the quality scoring engine."""

    weight_requirement_clarity: float = 0.15
    weight_solvability: float = 0.15
    weight_testability: float = 0.15
    weight_test_quality: float = 0.15
    weight_regression_safety: float = 0.15
    weight_diversity: float = 0.10
    weight_reproducibility: float = 0.15

    min_overall_score: float = Field(default=70.0, alias="QUALITY_MIN_OVERALL_SCORE")
    min_clarity_score: float = Field(default=60.0, alias="QUALITY_MIN_CLARITY_SCORE")
    min_diversity_score: float = Field(default=55.0, alias="QUALITY_MIN_DIVERSITY_SCORE")
    max_duplicate_similarity: float = Field(default=0.78, alias="QUALITY_MAX_DUPLICATE_SIMILARITY")
    policy_version: str = "v1.0.0"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    def as_weights_dict(self) -> Dict[str, float]:
        return {
            "requirement_clarity": self.weight_requirement_clarity,
            "solvability": self.weight_solvability,
            "testability": self.weight_testability,
            "test_quality": self.weight_test_quality,
            "regression_safety": self.weight_regression_safety,
            "diversity": self.weight_diversity,
            "reproducibility": self.weight_reproducibility,
        }


class Settings(BaseSettings):
    """Central runtime configuration for AutoBench AI."""

    app_name: str = Field(default="AutoBench AI", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=False, alias="DEBUG")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        alias="CORS_ORIGINS",
    )

    # Database & Optional Cache
    database_url: str = Field(default="sqlite:///./data/autobench.db", alias="DATABASE_URL")
    redis_url: str = Field(default="", alias="REDIS_URL")

    # Storage paths
    data_dir: str = Field(default="./data", alias="DATA_DIR")
    workspaces_dir: str = Field(default="./data/workspaces", alias="WORKSPACES_DIR")
    artifacts_dir: str = Field(default="./data/artifacts", alias="ARTIFACTS_DIR")
    demo_repo_source_dir: str = Field(default="../demo_repo", alias="DEMO_REPO_SOURCE_DIR")
    allow_local_demo_repo: bool = Field(default=True, alias="ALLOW_LOCAL_DEMO_REPO")

    # Provider-independent LLM Configuration
    llm_provider: Literal["openai", "gemini", "anthropic", "local_dev"] = Field(
        default="local_dev", alias="LLM_PROVIDER"
    )
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")
    llm_base_url: str = Field(default="", alias="LLM_BASE_URL")
    llm_timeout_seconds: int = Field(default=60, alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=3, alias="LLM_MAX_RETRIES")

    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")

    # Isolated Sandbox Configuration
    execution_backend: Literal["docker", "local_dev_subprocess"] = Field(
        default="docker", alias="EXECUTION_BACKEND"
    )
    sandbox_docker_image: str = Field(default="autobench-sandbox:latest", alias="SANDBOX_DOCKER_IMAGE")
    sandbox_cpu_limit: str = Field(default="1.0", alias="SANDBOX_CPU_LIMIT")
    sandbox_memory_limit: str = Field(default="512m", alias="SANDBOX_MEMORY_LIMIT")
    sandbox_pids_limit: int = Field(default=128, alias="SANDBOX_PIDS_LIMIT")
    sandbox_timeout_seconds: int = Field(default=45, alias="SANDBOX_TIMEOUT_SECONDS")
    sandbox_network_disabled: bool = Field(default=True, alias="SANDBOX_NETWORK_DISABLED")
    sandbox_max_upload_mb: int = Field(default=25, alias="SANDBOX_MAX_UPLOAD_MB")

    # Quality Policy
    scoring_policy: ScoringPolicyConfig = Field(default_factory=ScoringPolicyConfig)

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @model_validator(mode="after")
    def _configure_vercel_runtime_defaults(self) -> "Settings":
        """Use writable /tmp storage on Vercel serverless when paths are not explicitly overridden."""
        if os.environ.get("VERCEL"):
            if "DATA_DIR" not in os.environ and self.data_dir == "./data":
                self.data_dir = "/tmp/autobench"
            if "WORKSPACES_DIR" not in os.environ and self.workspaces_dir == "./data/workspaces":
                self.workspaces_dir = "/tmp/autobench/workspaces"
            if "ARTIFACTS_DIR" not in os.environ and self.artifacts_dir == "./data/artifacts":
                self.artifacts_dir = "/tmp/autobench/artifacts"
            if "DATABASE_URL" not in os.environ and self.database_url == "sqlite:///./data/autobench.db":
                self.database_url = "sqlite:////tmp/autobench/autobench.db"
            if "EXECUTION_BACKEND" not in os.environ and self.execution_backend == "docker":
                self.execution_backend = "local_dev_subprocess"
        return self

    @property
    def effective_gemini_api_key(self) -> str:
        return (self.gemini_api_key or self.google_api_key or "").strip()

    @property
    def cors_origins(self) -> List[str]:
        origins = [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]
        for env_key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
            host = os.environ.get(env_key, "").strip()
            if host:
                origin = host if host.startswith(("http://", "https://")) else f"https://{host}"
                if origin not in origins:
                    origins.append(origin)
        return origins

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).resolve()

    @property
    def workspaces_path(self) -> Path:
        return Path(self.workspaces_dir).resolve()

    @property
    def artifacts_path(self) -> Path:
        return Path(self.artifacts_dir).resolve()

    @property
    def demo_repo_path(self) -> Path:
        return Path(self.demo_repo_source_dir).resolve()

    def ensure_directories(self) -> None:
        self.data_path.mkdir(parents=True, exist_ok=True)
        self.workspaces_path.mkdir(parents=True, exist_ok=True)
        self.artifacts_path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
