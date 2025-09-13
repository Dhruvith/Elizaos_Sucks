"""Arbitrage opportunity and betting models."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, validator


class ArbitrageStatus(str, Enum):
    """Status of an arbitrage opportunity."""
    DETECTED = "detected"
    CALCULATING = "calculating"
    PLACING_BETS = "placing_bets"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class ArbitrageBet(BaseModel):
    """Represents a bet within an arbitrage opportunity."""
    
    id: UUID = Field(default_factory=uuid4)
    bookmaker_id: str = Field(..., description="Bookmaker identifier")
    outcome: str = Field(..., description="Outcome to bet on")
    decimal_odds: Decimal = Field(..., description="Decimal odds")
    stake: Decimal = Field(..., description="Stake amount")
    potential_payout: Decimal = Field(..., description="Potential payout")
    potential_profit: Decimal = Field(..., description="Potential profit")
    
    # Bet placement details
    bet_id: Optional[str] = Field(default=None, description="Bookmaker bet ID")
    status: str = Field(default="pending", description="Bet status")
    placed_at: Optional[datetime] = Field(default=None, description="When bet was placed")
    confirmed_at: Optional[datetime] = Field(default=None, description="When bet was confirmed")
    
    # Error handling
    error_message: Optional[str] = Field(default=None, description="Error message if failed")
    retry_count: int = Field(default=0, description="Number of retry attempts")
    
    @validator("stake", "potential_payout", "potential_profit")
    def validate_positive_amounts(cls, v: Decimal) -> Decimal:
        """Validate amounts are positive."""
        if v <= 0:
            raise ValueError("Amounts must be positive")
        return v
    
    @property
    def is_placed(self) -> bool:
        """Check if bet has been placed."""
        return self.bet_id is not None and self.status in ["placed", "confirmed"]
    
    @property
    def is_confirmed(self) -> bool:
        """Check if bet has been confirmed."""
        return self.status == "confirmed" and self.confirmed_at is not None


class ArbitrageOpportunity(BaseModel):
    """Represents an arbitrage betting opportunity."""
    
    id: UUID = Field(default_factory=uuid4)
    event_id: UUID = Field(..., description="Associated event ID")
    market_type: str = Field(..., description="Market type")
    
    # Opportunity details
    total_stake: Decimal = Field(..., description="Total stake across all bets")
    guaranteed_profit: Decimal = Field(..., description="Guaranteed profit")
    profit_margin: Decimal = Field(..., description="Profit margin as percentage")
    roi: Decimal = Field(..., description="Return on investment percentage")
    
    # Bets
    bets: List[ArbitrageBet] = Field(..., description="List of bets to place")
    
    # Status and timing
    status: ArbitrageStatus = Field(default=ArbitrageStatus.DETECTED)
    detected_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = Field(default=None, description="When opportunity expires")
    completed_at: Optional[datetime] = Field(default=None, description="When all bets completed")
    
    # Risk management
    max_exposure: Decimal = Field(..., description="Maximum exposure for this opportunity")
    risk_score: Decimal = Field(default=Decimal("0"), description="Risk score (0-1)")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    @validator("bets")
    def validate_bets_not_empty(cls, v: List[ArbitrageBet]) -> List[ArbitrageBet]:
        """Validate bets list is not empty."""
        if not v:
            raise ValueError("Bets list cannot be empty")
        return v
    
    @validator("total_stake", "guaranteed_profit", "profit_margin", "roi")
    def validate_positive_amounts(cls, v: Decimal) -> Decimal:
        """Validate amounts are positive."""
        if v <= 0:
            raise ValueError("Amounts must be positive")
        return v
    
    @property
    def is_profitable(self) -> bool:
        """Check if opportunity is profitable."""
        return self.guaranteed_profit > 0
    
    @property
    def is_completed(self) -> bool:
        """Check if all bets have been placed and confirmed."""
        return all(bet.is_confirmed for bet in self.bets)
    
    @property
    def is_partially_filled(self) -> bool:
        """Check if some but not all bets have been placed."""
        placed_bets = sum(1 for bet in self.bets if bet.is_placed)
        return 0 < placed_bets < len(self.bets)
    
    @property
    def success_rate(self) -> Decimal:
        """Calculate success rate of bet placements."""
        if not self.bets:
            return Decimal("0")
        successful_bets = sum(1 for bet in self.bets if bet.is_confirmed)
        return Decimal(successful_bets) / Decimal(len(self.bets))
    
    def get_bet_by_bookmaker(self, bookmaker_id: str) -> Optional[ArbitrageBet]:
        """Get bet for a specific bookmaker."""
        for bet in self.bets:
            if bet.bookmaker_id == bookmaker_id:
                return bet
        return None
    
    def get_total_potential_payout(self) -> Decimal:
        """Calculate total potential payout across all outcomes."""
        return sum(bet.potential_payout for bet in self.bets)
    
    def get_net_profit(self) -> Decimal:
        """Calculate net profit after all bets."""
        if not self.is_completed:
            return Decimal("0")
        return self.get_total_potential_payout() - self.total_stake
