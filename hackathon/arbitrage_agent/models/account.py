"""Account and balance management models."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, validator


class AccountStatus(str, Enum):
    """Status of a bookmaker account."""
    ACTIVE = "active"
    SUSPENDED = "suspended"
    CLOSED = "closed"
    PENDING_VERIFICATION = "pending_verification"
    RESTRICTED = "restricted"


class TransactionType(str, Enum):
    """Type of account transaction."""
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    BET_PLACED = "bet_placed"
    BET_WON = "bet_won"
    BET_LOST = "bet_lost"
    BET_REFUNDED = "bet_refunded"
    COMMISSION = "commission"
    BONUS = "bonus"
    PENALTY = "penalty"


class AccountBalance(BaseModel):
    """Account balance information."""
    
    id: UUID = Field(default_factory=uuid4)
    bookmaker_id: str = Field(..., description="Bookmaker identifier")
    account_id: str = Field(..., description="Account identifier")
    
    # Balance details
    available_balance: Decimal = Field(..., description="Available balance for betting")
    total_balance: Decimal = Field(..., description="Total account balance")
    pending_balance: Decimal = Field(default=Decimal("0"), description="Pending balance")
    frozen_balance: Decimal = Field(default=Decimal("0"), description="Frozen balance")
    
    # Currency
    currency: str = Field(default="USD", description="Account currency")
    
    # Limits
    max_bet: Optional[Decimal] = Field(default=None, description="Maximum bet amount")
    min_bet: Optional[Decimal] = Field(default=None, description="Minimum bet amount")
    daily_limit: Optional[Decimal] = Field(default=None, description="Daily betting limit")
    weekly_limit: Optional[Decimal] = Field(default=None, description="Weekly betting limit")
    monthly_limit: Optional[Decimal] = Field(default=None, description="Monthly betting limit")
    
    # Usage tracking
    daily_volume: Decimal = Field(default=Decimal("0"), description="Today's betting volume")
    weekly_volume: Decimal = Field(default=Decimal("0"), description="This week's betting volume")
    monthly_volume: Decimal = Field(default=Decimal("0"), description="This month's betting volume")
    
    # Timing
    last_updated: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = Field(default=None, description="When balance info expires")
    
    @validator("available_balance", "total_balance", "pending_balance", "frozen_balance")
    def validate_balance_non_negative(cls, v: Decimal) -> Decimal:
        """Validate balance amounts are non-negative."""
        if v < 0:
            raise ValueError("Balance amounts cannot be negative")
        return v
    
    @property
    def is_sufficient_for_bet(self, stake: Decimal) -> bool:
        """Check if account has sufficient balance for a bet."""
        return self.available_balance >= stake
    
    @property
    def utilization_rate(self) -> Decimal:
        """Calculate account utilization rate."""
        if self.total_balance == 0:
            return Decimal("0")
        return (self.total_balance - self.available_balance) / self.total_balance
    
    def can_place_bet(self, stake: Decimal) -> bool:
        """Check if account can place a bet of given stake."""
        if not self.is_sufficient_for_bet(stake):
            return False
        
        # Check minimum bet
        if self.min_bet and stake < self.min_bet:
            return False
        
        # Check maximum bet
        if self.max_bet and stake > self.max_bet:
            return False
        
        # Check daily limit
        if self.daily_limit and (self.daily_volume + stake) > self.daily_limit:
            return False
        
        return True


class Account(BaseModel):
    """Represents a bookmaker account."""
    
    id: UUID = Field(default_factory=uuid4)
    bookmaker_id: str = Field(..., description="Bookmaker identifier")
    account_id: str = Field(..., description="Account identifier")
    
    # Account details
    username: str = Field(..., description="Account username")
    email: Optional[str] = Field(default=None, description="Account email")
    status: AccountStatus = Field(default=AccountStatus.ACTIVE)
    
    # Balance
    balance: AccountBalance = Field(..., description="Current balance information")
    
    # Account limits and restrictions
    max_exposure: Decimal = Field(default=Decimal("10000"), description="Maximum exposure")
    max_concurrent_bets: int = Field(default=10, description="Maximum concurrent bets")
    
    # API access
    api_key: str = Field(..., description="API key for account access")
    api_secret: Optional[str] = Field(default=None, description="API secret")
    rate_limit: int = Field(default=60, description="API rate limit per minute")
    
    # Geographic and regulatory
    country: Optional[str] = Field(default=None, description="Account country")
    jurisdiction: Optional[str] = Field(default=None, description="Regulatory jurisdiction")
    restricted_markets: List[str] = Field(default_factory=list, description="Restricted markets")
    restricted_sports: List[str] = Field(default_factory=list, description="Restricted sports")
    
    # Timing
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_activity: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    @validator("max_exposure")
    def validate_max_exposure_positive(cls, v: Decimal) -> Decimal:
        """Validate max exposure is positive."""
        if v <= 0:
            raise ValueError("Max exposure must be positive")
        return v
    
    @property
    def is_active(self) -> bool:
        """Check if account is active."""
        return self.status == AccountStatus.ACTIVE
    
    @property
    def is_restricted(self) -> bool:
        """Check if account has restrictions."""
        return self.status in [AccountStatus.RESTRICTED, AccountStatus.SUSPENDED]
    
    def can_bet_on_market(self, market_type: str) -> bool:
        """Check if account can bet on specific market type."""
        return market_type not in self.restricted_markets
    
    def can_bet_on_sport(self, sport: str) -> bool:
        """Check if account can bet on specific sport."""
        return sport not in self.restricted_sports
    
    def update_balance(self, new_balance: AccountBalance) -> None:
        """Update account balance."""
        self.balance = new_balance
        self.last_activity = datetime.utcnow()
        self.updated_at = datetime.utcnow()
    
    def update_activity(self) -> None:
        """Update last activity timestamp."""
        self.last_activity = datetime.utcnow()
        self.updated_at = datetime.utcnow()


class Transaction(BaseModel):
    """Represents an account transaction."""
    
    id: UUID = Field(default_factory=uuid4)
    account_id: UUID = Field(..., description="Account ID")
    bookmaker_id: str = Field(..., description="Bookmaker identifier")
    
    # Transaction details
    transaction_type: TransactionType = Field(..., description="Type of transaction")
    amount: Decimal = Field(..., description="Transaction amount")
    currency: str = Field(default="USD", description="Transaction currency")
    
    # Reference information
    reference_id: Optional[str] = Field(default=None, description="External reference ID")
    bet_id: Optional[UUID] = Field(default=None, description="Associated bet ID")
    description: Optional[str] = Field(default=None, description="Transaction description")
    
    # Balance impact
    balance_before: Decimal = Field(..., description="Balance before transaction")
    balance_after: Decimal = Field(..., description="Balance after transaction")
    
    # Timing
    created_at: datetime = Field(default_factory=datetime.utcnow)
    processed_at: Optional[datetime] = Field(default=None, description="When transaction was processed")
    
    @validator("amount")
    def validate_amount_non_zero(cls, v: Decimal) -> Decimal:
        """Validate amount is not zero."""
        if v == 0:
            raise ValueError("Transaction amount cannot be zero")
        return v
    
    @property
    def is_credit(self) -> bool:
        """Check if transaction is a credit (increases balance)."""
        return self.transaction_type in [
            TransactionType.DEPOSIT,
            TransactionType.BET_WON,
            TransactionType.BET_REFUNDED,
            TransactionType.BONUS
        ]
    
    @property
    def is_debit(self) -> bool:
        """Check if transaction is a debit (decreases balance)."""
        return self.transaction_type in [
            TransactionType.WITHDRAWAL,
            TransactionType.BET_PLACED,
            TransactionType.BET_LOST,
            TransactionType.COMMISSION,
            TransactionType.PENALTY
        ]
