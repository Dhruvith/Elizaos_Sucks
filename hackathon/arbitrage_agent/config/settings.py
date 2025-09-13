"""Core application settings and configuration."""

import os
from functools import lru_cache
from typing import Optional

from pydantic import BaseSettings, Field, validator
from pydantic_settings import BaseSettings as PydanticBaseSettings


class Settings(PydanticBaseSettings):
    """Application settings with environment variable support."""
    
    # Application
    app_name: str = "Arbitrage Agent"
    app_version: str = "1.0.0"
    debug: bool = Field(default=False, env="DEBUG")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    
    # Database
    database_url: str = Field(env="DATABASE_URL")
    database_pool_size: int = Field(default=10, env="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=20, env="DATABASE_MAX_OVERFLOW")
    
    # Redis
    redis_url: str = Field(env="REDIS_URL")
    redis_max_connections: int = Field(default=20, env="REDIS_MAX_CONNECTIONS")
    
    # Message Queue
    kafka_bootstrap_servers: str = Field(env="KAFKA_BOOTSTRAP_SERVERS")
    kafka_odds_topic: str = Field(default="odds-updates", env="KAFKA_ODDS_TOPIC")
    kafka_bets_topic: str = Field(default="bet-placements", env="KAFKA_BETS_TOPIC")
    
    # API Server
    api_host: str = Field(default="0.0.0.0", env="API_HOST")
    api_port: int = Field(default=8000, env="API_PORT")
    api_workers: int = Field(default=1, env="API_WORKERS")
    
    # Security
    secret_key: str = Field(env="SECRET_KEY")
    encryption_key: str = Field(env="ENCRYPTION_KEY")
    
    # OpenAI Integration
    openai_api_key: str = Field(env="OPENAI_API_KEY")
    
    # Monitoring
    prometheus_port: int = Field(default=9090, env="PROMETHEUS_PORT")
    sentry_dsn: Optional[str] = Field(default=None, env="SENTRY_DSN")
    
    # Risk Management
    max_total_exposure: float = Field(default=10000.0, env="MAX_TOTAL_EXPOSURE")
    max_bet_per_bookmaker: float = Field(default=1000.0, env="MAX_BET_PER_BOOKMAKER")
    min_profit_margin: float = Field(default=0.02, env="MIN_PROFIT_MARGIN")
    
    # Performance
    odds_update_interval: float = Field(default=0.1, env="ODDS_UPDATE_INTERVAL")  # seconds
    arb_detection_interval: float = Field(default=0.05, env="ARB_DETECTION_INTERVAL")  # seconds
    bet_timeout: float = Field(default=5.0, env="BET_TIMEOUT")  # seconds
    
    @validator("database_url")
    def validate_database_url(cls, v: str) -> str:
        """Validate database URL format."""
        if not v.startswith(("postgresql://", "postgresql+asyncpg://")):
            raise ValueError("Database URL must be a PostgreSQL connection string")
        return v
    
    @validator("redis_url")
    def validate_redis_url(cls, v: str) -> str:
        """Validate Redis URL format."""
        if not v.startswith(("redis://", "rediss://")):
            raise ValueError("Redis URL must be a valid Redis connection string")
        return v
    
    @validator("secret_key", "encryption_key")
    def validate_secret_keys(cls, v: str) -> str:
        """Validate secret keys are provided and have minimum length."""
        if not v or len(v) < 32:
            raise ValueError("Secret keys must be at least 32 characters long")
        return v
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached application settings."""
    return Settings()
