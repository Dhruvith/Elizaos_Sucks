"""Bet placement and management models."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, validator


class BetStatus(str, Enum):
    """Status of a bet."""
    PENDING = "pending"
    PLACED = "placed"
    CONFIRMED = "confirmed"
    SETTLED = "settled"
    CANCELLED = "cancelled"
    FAILED = "failed"
    REFUNDED = "refunded"


class BetOutcome(str, Enum):
    """Outcome of a settled bet."""
    WIN = "win"
    LOSS = "loss"
    PUSH = "push"  # Refunded due to tie
    VOID = "void"  # Cancelled/voided


class BetPlacement(BaseModel):
    """Details of a bet placement request."""
    
    id: UUID = Field(default_factory=uuid4)
    bookmaker_id: str = Field(..., description="Bookmaker identifier")
    event_id: UUID = Field(..., description="Event ID")
    market_type: str = Field(..., description="Market type")
    outcome: str = Field(..., description="Outcome to bet on")
    decimal_odds: Decimal = Field(..., description="Decimal odds")
    stake: Decimal = Field(..., description="Stake amount")
    
    # Request metadata
    request_id: str = Field(default_factory=lambda: str(uuid4()), description="Unique request ID")
    correlation_id: Optional[str] = Field(default=None, description="Correlation ID for tracking")
    priority: int = Field(default=1, description="Priority (1=highest, 5=lowest)")
    
    # Timing
    created_at: datetime = Field(default_factory=datetime.utcnow)
    timeout_at: Optional[datetime] = Field(default=None, description="When request times out")
    
    # Additional parameters
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Additional bet parameters")
    
    @validator("stake")
    def validate_stake_positive(cls, v: Decimal) -> Decimal:
        """Validate stake is positive."""
        if v <= 0:
            raise ValueError("Stake must be positive")
        return v
    
    @validator("decimal_odds")
    def validate_odds_reasonable(cls, v: Decimal) -> Decimal:
        """Validate odds are reasonable."""
        if v < 1.01:
            raise ValueError("Decimal odds must be at least 1.01")
        if v > 1000:
            raise ValueError("Decimal odds seem unreasonably high")
        return v


class Bet(BaseModel):
    """Represents a placed bet."""
    
    id: UUID = Field(default_factory=uuid4)
    placement_id: UUID = Field(..., description="Associated placement request ID")
    bookmaker_id: str = Field(..., description="Bookmaker identifier")
    bookmaker_bet_id: str = Field(..., description="Bookmaker's bet ID")
    
    # Bet details
    event_id: UUID = Field(..., description="Event ID")
    market_type: str = Field(..., description="Market type")
    outcome: str = Field(..., description="Outcome")
    decimal_odds: Decimal = Field(..., description="Decimal odds")
    stake: Decimal = Field(..., description="Stake amount")
    potential_payout: Decimal = Field(..., description="Potential payout")
    
    # Status and timing
    status: BetStatus = Field(default=BetStatus.PENDING)
    placed_at: datetime = Field(default_factory=datetime.utcnow)
    confirmed_at: Optional[datetime] = Field(default=None, description="When bet was confirmed")
    settled_at: Optional[datetime] = Field(default=None, description="When bet was settled")
    
    # Settlement details
    outcome_result: Optional[BetOutcome] = Field(default=None, description="Settlement outcome")
    actual_payout: Optional[Decimal] = Field(default=None, description="Actual payout received")
    profit_loss: Optional[Decimal] = Field(default=None, description="Profit or loss")
    
    # Error handling
    error_message: Optional[str] = Field(default=None, description="Error message if failed")
    retry_count: int = Field(default=0, description="Number of retry attempts")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    @validator("stake", "potential_payout")
    def validate_positive_amounts(cls, v: Decimal) -> Decimal:
        """Validate amounts are positive."""
        if v <= 0:
            raise ValueError("Amounts must be positive")
        return v
    
    @property
    def is_active(self) -> bool:
        """Check if bet is active (placed or confirmed)."""
        return self.status in [BetStatus.PLACED, BetStatus.CONFIRMED]
    
    @property
    def is_settled(self) -> bool:
        """Check if bet has been settled."""
        return self.status == BetStatus.SETTLED
    
    @property
    def is_winning(self) -> bool:
        """Check if bet is a winning bet."""
        return self.outcome_result == BetOutcome.WIN
    
    @property
    def is_losing(self) -> bool:
        """Check if bet is a losing bet."""
        return self.outcome_result == BetOutcome.LOSS
    
    @property
    def is_refunded(self) -> bool:
        """Check if bet was refunded."""
        return self.outcome_result in [BetOutcome.PUSH, BetOutcome.VOID]
    
    def calculate_potential_payout(self) -> Decimal:
        """Calculate potential payout based on stake and odds."""
        return self.stake * self.decimal_odds
    
    def calculate_profit_loss(self) -> Optional[Decimal]:
        """Calculate profit or loss for settled bets."""
        if not self.is_settled or self.actual_payout is None:
            return None
        
        if self.is_winning:
            return self.actual_payout - self.stake
        elif self.is_losing:
            return -self.stake
        else:  # Refunded
            return Decimal("0")
    
    def update_settlement(self, outcome: BetOutcome, actual_payout: Optional[Decimal] = None) -> None:
        """Update bet with settlement information."""
        self.outcome_result = outcome
        self.settled_at = datetime.utcnow()
        self.status = BetStatus.SETTLED
        
        if actual_payout is not None:
            self.actual_payout = actual_payout
        else:
            # Calculate based on outcome
            if outcome == BetOutcome.WIN:
                self.actual_payout = self.potential_payout
            elif outcome in [BetOutcome.PUSH, BetOutcome.VOID]:
                self.actual_payout = self.stake  # Refund
            else:  # LOSS
                self.actual_payout = Decimal("0")
        
        self.profit_loss = self.calculate_profit_loss()
        self.updated_at = datetime.utcnow()
