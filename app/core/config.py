"""Indstillinger og indlæsning af miljøvariabler."""

from enum import StrEnum
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class CprPolitik(StrEnum):
    """Hvad der sker, når der findes CPR-numre i en indsendt tekst."""

    AFVIS = "afvis"
    MASKER = "masker"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+asyncpg://kle:kle@localhost:5432/kle"
    database_echo: bool = False

    # KLE-datakilden
    kle_base_url: str = "https://api.kle-online.dk"
    kle_hent_timeout_sekunder: float = 120.0

    # OpenAI / LLM-omrangering
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-6-luna"
    openai_timeout_sekunder: float = 30.0
    llm_aktiveret: bool = True

    # CPR-beskyttelse
    cpr_politik: CprPolitik = CprPolitik.AFVIS

    # Grænser
    maks_filstoerrelse_mb: int = 10
    maks_tekstlaengde: int = 200_000
    standard_antal_forslag: int = 5
    maks_antal_forslag: int = 25
    antal_kandidater: int = 40

    @property
    def maks_filstoerrelse_bytes(self) -> int:
        return self.maks_filstoerrelse_mb * 1024 * 1024


@lru_cache
def hent_settings() -> Settings:
    """Returnerer de cachede indstillinger."""
    return Settings()
