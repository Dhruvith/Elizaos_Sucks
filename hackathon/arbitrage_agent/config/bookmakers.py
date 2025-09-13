"""Bookmaker configuration management."""

import os
from typing import Dict, List, Optional
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, validator


class BookmakerConfig(BaseModel):
    """Configuration for a single bookmaker."""
    
    name: str = Field(..., description="Bookmaker display name")
    api_url: str = Field(..., description="Base API URL")
    api_key: str = Field(..., description="API key or token")
    rate_limit: int = Field(default=60, description="Requests per minute")
    min_bet: float = Field(default=1.0, description="Minimum bet amount")
    max_bet: float = Field(default=10000.0, description="Maximum bet amount")
    commission: float = Field(default=0.0, description="Commission rate (0.0-1.0)")
    timeout: float = Field(default=10.0, description="Request timeout in seconds")
    retry_attempts: int = Field(default=3, description="Number of retry attempts")
    retry_delay: float = Field(default=1.0, description="Delay between retries in seconds")
    
    # API-specific settings
    auth_type: str = Field(default="bearer", description="Authentication type")
    headers: Dict[str, str] = Field(default_factory=dict, description="Additional headers")
    
    # Risk management
    max_exposure: float = Field(default=5000.0, description="Maximum exposure per bookmaker")
    daily_limit: float = Field(default=50000.0, description="Daily betting limit")
    
    # Market preferences
    supported_markets: List[str] = Field(
        default_factory=lambda: ["match_winner", "over_under", "both_teams_score"],
        description="Supported market types"
    )
    supported_sports: List[str] = Field(
        default_factory=lambda: ["football", "basketball", "tennis"],
        description="Supported sports"
    )
    
    @validator("commission")
    def validate_commission(cls, v: float) -> float:
        """Validate commission is between 0 and 1."""
        if not 0 <= v <= 1:
            raise ValueError("Commission must be between 0 and 1")
        return v
    
    @validator("rate_limit")
    def validate_rate_limit(cls, v: int) -> int:
        """Validate rate limit is positive."""
        if v <= 0:
            raise ValueError("Rate limit must be positive")
        return v
    
    @validator("min_bet", "max_bet", "max_exposure", "daily_limit")
    def validate_positive_amounts(cls, v: float) -> float:
        """Validate amounts are positive."""
        if v <= 0:
            raise ValueError("Amounts must be positive")
        return v


class BookmakerConfigManager:
    """Manages bookmaker configurations."""
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize with config file path."""
        if config_path is None:
            config_path = os.getenv("BOOKMAKER_CONFIG_PATH", "config/bookmakers.yaml")
        self.config_path = Path(config_path)
        self._configs: Dict[str, BookmakerConfig] = {}
        self._load_configs()
    
    def _load_configs(self) -> None:
        """Load bookmaker configurations from file."""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Bookmaker config file not found: {self.config_path}")
        
        with open(self.config_path, 'r') as f:
            data = yaml.safe_load(f)
        
        bookmakers_data = data.get("bookmakers", {})
        
        for bookmaker_id, config_data in bookmakers_data.items():
            # Resolve environment variables in API keys
            if isinstance(config_data.get("api_key"), str) and config_data["api_key"].startswith("${"):
                env_var = config_data["api_key"][2:-1]  # Remove ${ and }
                config_data["api_key"] = os.getenv(env_var, "")
            
            self._configs[bookmaker_id] = BookmakerConfig(**config_data)
    
    def get_config(self, bookmaker_id: str) -> BookmakerConfig:
        """Get configuration for a specific bookmaker."""
        if bookmaker_id not in self._configs:
            raise ValueError(f"Bookmaker '{bookmaker_id}' not found in configuration")
        return self._configs[bookmaker_id]
    
    def get_all_configs(self) -> Dict[str, BookmakerConfig]:
        """Get all bookmaker configurations."""
        return self._configs.copy()
    
    def list_bookmaker_ids(self) -> List[str]:
        """Get list of all bookmaker IDs."""
        return list(self._configs.keys())
    
    def reload_configs(self) -> None:
        """Reload configurations from file."""
        self._configs.clear()
        self._load_configs()


# Global instance
_config_manager: Optional[BookmakerConfigManager] = None


def get_config_manager() -> BookmakerConfigManager:
    """Get the global bookmaker config manager."""
    global _config_manager
    if _config_manager is None:
        _config_manager = BookmakerConfigManager()
    return _config_manager


def load_bookmaker_config(bookmaker_id: str) -> BookmakerConfig:
    """Load configuration for a specific bookmaker."""
    return get_config_manager().get_config(bookmaker_id)


def load_all_bookmaker_configs() -> Dict[str, BookmakerConfig]:
    """Load all bookmaker configurations."""
    return get_config_manager().get_all_configs()
