"""Odds and market data models."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, validator


class MarketType(str, Enum):
    """Types of betting markets."""
    MATCH_WINNER = "match_winner"
    OVER_UNDER = "over_under"
    BOTH_TEAMS_SCORE = "both_teams_score"
    HANDICAP = "handicap"
    CORRECT_SCORE = "correct_score"
    FIRST_GOAL_SCORER = "first_goal_scorer"
    HALF_TIME_RESULT = "half_time_result"


class SportType(str, Enum):
    """Types of sports."""
    FOOTBALL = "football"
    BASKETBALL = "basketball"
    TENNIS = "tennis"
    BASEBALL = "baseball"
    HOCKEY = "hockey"
    AMERICAN_FOOTBALL = "american_football"


class Event(BaseModel):
    """Represents a sporting event."""
    
    id: UUID = Field(default_factory=uuid4)
    external_id: str = Field(..., description="External event ID from bookmaker")
    name: str = Field(..., description="Event name")
    sport: SportType = Field(..., description="Sport type")
    start_time: datetime = Field(..., description="Event start time")
    home_team: str = Field(..., description="Home team name")
    away_team: str = Field(..., description="Away team name")
    league: Optional[str] = Field(default=None, description="League or competition")
    country: Optional[str] = Field(default=None, description="Country")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        use_enum_values = True


class Market(BaseModel):
    """Represents a betting market."""
    
    id: UUID = Field(default_factory=uuid4)
    event_id: UUID = Field(..., description="Associated event ID")
    market_type: MarketType = Field(..., description="Type of market")
    name: str = Field(..., description="Market display name")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Market parameters (e.g., handicap value)")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        use_enum_values = True


class Odds(BaseModel):
    """Represents odds for a specific outcome."""
    
    id: UUID = Field(default_factory=uuid4)
    market_id: UUID = Field(..., description="Associated market ID")
    outcome: str = Field(..., description="Outcome name (e.g., 'Home Win', 'Over 2.5')")
    decimal_odds: Decimal = Field(..., description="Decimal odds")
    fractional_odds: Optional[str] = Field(default=None, description="Fractional odds")
    american_odds: Optional[int] = Field(default=None, description="American odds")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    @validator("decimal_odds")
    def validate_decimal_odds(cls, v: Decimal) -> Decimal:
        """Validate decimal odds are reasonable."""
        if v < 1.01:
            raise ValueError("Decimal odds must be at least 1.01")
        if v > 1000:
            raise ValueError("Decimal odds seem unreasonably high")
        return v
    
    @property
    def implied_probability(self) -> Decimal:
        """Calculate implied probability from decimal odds."""
        return Decimal("1") / self.decimal_odds


class BookmakerOdds(BaseModel):
    """Odds from a specific bookmaker."""
    
    bookmaker_id: str = Field(..., description="Bookmaker identifier")
    event: Event = Field(..., description="Event information")
    market: Market = Field(..., description="Market information")
    odds: List[Odds] = Field(..., description="List of odds for all outcomes")
    
    # Timing
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    last_updated: datetime = Field(default_factory=datetime.utcnow)
    
    # Bookmaker-specific metadata
    commission: Decimal = Field(default=Decimal("0"), description="Commission rate")
    max_bet: Optional[Decimal] = Field(default=None, description="Maximum bet amount")
    min_bet: Optional[Decimal] = Field(default=None, description="Minimum bet amount")
    
    @validator("odds")
    def validate_odds_not_empty(cls, v: List[Odds]) -> List[Odds]:
        """Validate odds list is not empty."""
        if not v:
            raise ValueError("Odds list cannot be empty")
        return v
    
    def get_odds_by_outcome(self, outcome: str) -> Optional[Odds]:
        """Get odds for a specific outcome."""
        for odd in self.odds:
            if odd.outcome == outcome:
                return odd
        return None
    
    def get_total_implied_probability(self) -> Decimal:
        """Calculate total implied probability for all outcomes."""
        return sum(odd.implied_probability for odd in self.odds)
    
    def is_arbitrage_opportunity(self, margin: Decimal = Decimal("0.02")) -> bool:
        """Check if this represents an arbitrage opportunity."""
        total_prob = self.get_total_implied_probability()
        return total_prob < (Decimal("1") - margin)
