"""Settings and loading of environment variables."""

from enum import StrEnum
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class CprPolicy(StrEnum):
    """What happens when CPR numbers are found in a submitted text."""

    REJECT = "reject"
    MASK = "mask"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+asyncpg://kle:kle@localhost:5432/kle"
    database_echo: bool = False

    # KLE data source
    kle_base_url: str = "https://api.kle-online.dk"
    kle_fetch_timeout_seconds: float = 120.0

    # MCP client (back-end calls the MCP server over HTTP; the trailing slash avoids a 307)
    mcp_server_url: str = "http://localhost:8000/mcp/"

    # OpenAI / LLM re-ranking
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-6-luna"
    openai_timeout_seconds: float = 30.0
    llm_enabled: bool = True
    # LLM call log: one row per call, metadata only. Older rows are deleted.
    llm_log_enabled: bool = True
    llm_log_retention_days: int = 30
    # Chat: how many rounds of tool calls the agent may run before it must answer.
    chat_max_tool_rounds: int = 6

    # CPR protection
    cpr_policy: CprPolicy = CprPolicy.REJECT

    # Limits
    max_filesize_mb: int = 10
    max_text_length: int = 200_000
    standard_number_of_proposals: int = 5
    max_number_of_proposals: int = 25
    number_of_candidates: int = 40

    @property
    def max_filesize_bytes(self) -> int:
        return self.max_filesize_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Returns the cached settings."""
    return Settings()
