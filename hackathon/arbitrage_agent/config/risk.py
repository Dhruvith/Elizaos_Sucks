"""Risk management configuration."""

import os
from typing import Dict, List, Optional
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, validator


class RiskConfig(BaseModel):
    """Risk management configuration."""
    
    # Global limits
    max_total_exposure: float = Field(default=10000.0, description="Maximum total exposure across all bookmakers")
    max_bet_per_bookmaker: float = Field(default=1000.0, description="Maximum bet per bookmaker")
    max_daily_volume: float = Field(default=100000.0, description="Maximum daily betting volume")
    
    # Profit requirements
    min_profit_margin: float = Field(default=0.02, description="Minimum profit margin (2%)")
    min_absolute_profit: float = Field(default=10.0, description="Minimum absolute profit in currency units")
    
    # Odds validation
    max_odds_deviation: float = Field(default=0.1, description="Maximum odds deviation (10%)")
    min_odds: float = Field(default=1.01, description="Minimum acceptable odds")
    max_odds: float = Field(default=100.0, description="Maximum acceptable odds")
    
    # Account management
    account_balance_buffer: float = Field(default=0.1, description="Account balance buffer (10%)")
    min_account_balance: float = Field(default=100.0, description="Minimum account balance")
    
    # Betting limits
    max_concurrent_bets: int = Field(default=10, description="Maximum concurrent bets")
    max_bets_per_minute: int = Field(default=20, description="Maximum bets per minute")
    max_bets_per_hour: int = Field(default=200, description="Maximum bets per hour")
    
    # Market restrictions
    excluded_markets: List[str] = Field(
        default_factory=list,
        description="Markets to exclude from arbitrage detection"
    )
    excluded_sports: List[str] = Field(
        default_factory=list,
        description="Sports to exclude from arbitrage detection"
    )
    excluded_bookmakers: List[str] = Field(
        default_factory=list,
        description="Bookmakers to exclude from arbitrage detection"
    )
    
    # Time-based restrictions
    trading_hours_start: str = Field(default="00:00", description="Trading hours start (HH:MM)")
    trading_hours_end: str = Field(default="23:59", description="Trading hours end (HH:MM)")
    trading_days: List[str] = Field(
        default_factory=lambda: ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        description="Days of the week when trading is allowed"
    )
    
    # Alert thresholds
    alert_on_balance_low: bool = Field(default=True, description="Alert when account balance is low")
    alert_on_exposure_high: bool = Field(default=True, description="Alert when exposure is high")
    alert_on_failed_bet: bool = Field(default=True, description="Alert on failed bet placement")
    alert_on_odds_anomaly: bool = Field(default=True, description="Alert on odds anomalies")
    
    # Risk monitoring
    exposure_check_interval: float = Field(default=1.0, description="Exposure check interval in seconds")
    balance_check_interval: float = Field(default=30.0, description="Balance check interval in seconds")
    anomaly_detection_window: int = Field(default=100, description="Window for anomaly detection")
    
    @validator("min_profit_margin", "account_balance_buffer")
    def validate_percentages(cls, v: float) -> float:
        """Validate percentage values are between 0 and 1."""
        if not 0 <= v <= 1:
            raise ValueError("Percentage values must be between 0 and 1")
        return v
    
    @validator("max_odds_deviation")
    def validate_deviation(cls, v: float) -> float:
        """Validate odds deviation is positive."""
        if v <= 0:
            raise ValueError("Odds deviation must be positive")
        return v
    
    @validator("min_odds")
    def validate_min_odds(cls, v: float) -> float:
        """Validate minimum odds is at least 1.01."""
        if v < 1.01:
            raise ValueError("Minimum odds must be at least 1.01")
        return v
    
    @validator("max_odds")
    def validate_max_odds(cls, v: float) -> float:
        """Validate maximum odds is reasonable."""
        if v > 1000:
            raise ValueError("Maximum odds seems unreasonably high")
        return v
    
    @validator("trading_hours_start", "trading_hours_end")
    def validate_time_format(cls, v: str) -> str:
        """Validate time format is HH:MM."""
        try:
            hour, minute = v.split(":")
            if not (0 <= int(hour) <= 23 and 0 <= int(minute) <= 59):
                raise ValueError
        except ValueError:
            raise ValueError("Time must be in HH:MM format")
        return v
    
    @validator("trading_days")
    def validate_trading_days(cls, v: List[str]) -> List[str]:
        """Validate trading days are valid day names."""
        valid_days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        for day in v:
            if day.lower() not in valid_days:
                raise ValueError(f"Invalid day: {day}. Must be one of {valid_days}")
        return [day.lower() for day in v]


class RiskConfigManager:
    """Manages risk configuration."""
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize with config file path."""
        if config_path is None:
            config_path = os.getenv("RISK_CONFIG_PATH", "config/risk.yaml")
        self.config_path = Path(config_path)
        self._config: Optional[RiskConfig] = None
        self._load_config()
    
    def _load_config(self) -> None:
        """Load risk configuration from file."""
        if not self.config_path.exists():
            # Use default configuration if file doesn't exist
            self._config = RiskConfig()
            return
        
        with open(self.config_path, 'r') as f:
            data = yaml.safe_load(f)
        
        risk_data = data.get("risk_management", {})
        self._config = RiskConfig(**risk_data)
    
    def get_config(self) -> RiskConfig:
        """Get current risk configuration."""
        if self._config is None:
            self._load_config()
        return self._config
    
    def reload_config(self) -> None:
        """Reload configuration from file."""
        self._load_config()
    
    def update_config(self, **updates) -> None:
        """Update configuration with new values."""
        if self._config is None:
            self._config = RiskConfig()
        
        current_data = self._config.dict()
        current_data.update(updates)
        self._config = RiskConfig(**current_data)


# Global instance
_risk_config_manager: Optional[RiskConfigManager] = None


def get_risk_config_manager() -> RiskConfigManager:
    """Get the global risk config manager."""
    global _risk_config_manager
    if _risk_config_manager is None:
        _risk_config_manager = RiskConfigManager()
    return _risk_config_manager


def load_risk_config() -> RiskConfig:
    """Load current risk configuration."""
    return get_risk_config_manager().get_config()
