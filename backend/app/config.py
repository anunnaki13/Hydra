from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Bybit
    bybit_api_key: str = ""
    bybit_api_secret: str = ""
    bybit_testnet: bool = True

    # OpenRouter
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # Database
    database_url: str = "postgresql+asyncpg://hydra:hydrapass@localhost:5432/hydra_db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # News APIs
    cryptopanic_api_key: str = ""

    # FRED API
    fred_api_key: str = ""

    # Budget Control
    daily_llm_budget_usd: float = 5.0

    # Trading
    trading_symbol: str = "BTCUSDT"
    trading_cycle_hours: int = 4
    paper_trading: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
