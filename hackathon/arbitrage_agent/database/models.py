"""SQLAlchemy database models."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, Column, DateTime, Enum as SQLEnum, Float, Integer, 
    String, Text, Numeric, ForeignKey, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID as PostgresUUID
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class EventModel(Base):
    """Event database model."""
    __tablename__ = "events"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    external_id = Column(String(255), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    sport = Column(String(50), nullable=False, index=True)
    start_time = Column(DateTime, nullable=False, index=True)
    home_team = Column(String(255), nullable=False)
    away_team = Column(String(255), nullable=False)
    league = Column(String(255), nullable=True)
    country = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    markets = relationship("MarketModel", back_populates="event", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_events_sport_start", "sport", "start_time"),
        UniqueConstraint("external_id", name="uq_events_external_id"),
    )


class MarketModel(Base):
    """Market database model."""
    __tablename__ = "markets"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    event_id = Column(PostgresUUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    market_type = Column(String(100), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    parameters = Column(Text, nullable=True)  # JSON string
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    event = relationship("EventModel", back_populates="markets")
    odds = relationship("OddsModel", back_populates="market", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_markets_event_type", "event_id", "market_type"),
    )


class OddsModel(Base):
    """Odds database model."""
    __tablename__ = "odds"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    market_id = Column(PostgresUUID(as_uuid=True), ForeignKey("markets.id"), nullable=False)
    outcome = Column(String(255), nullable=False)
    decimal_odds = Column(Numeric(10, 3), nullable=False)
    fractional_odds = Column(String(50), nullable=True)
    american_odds = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    market = relationship("MarketModel", back_populates="odds")
    
    __table_args__ = (
        Index("idx_odds_market_outcome", "market_id", "outcome"),
    )


class BookmakerOddsModel(Base):
    """Bookmaker odds aggregation model."""
    __tablename__ = "bookmaker_odds"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    bookmaker_id = Column(String(100), nullable=False, index=True)
    event_id = Column(PostgresUUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    market_id = Column(PostgresUUID(as_uuid=True), ForeignKey("markets.id"), nullable=False)
    commission = Column(Numeric(5, 4), default=0)
    max_bet = Column(Numeric(12, 2), nullable=True)
    min_bet = Column(Numeric(12, 2), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    last_updated = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    event = relationship("EventModel")
    market = relationship("MarketModel")
    
    __table_args__ = (
        Index("idx_bookmaker_odds_timestamp", "timestamp"),
        Index("idx_bookmaker_odds_bookmaker_event", "bookmaker_id", "event_id"),
    )


class ArbitrageOpportunityModel(Base):
    """Arbitrage opportunity database model."""
    __tablename__ = "arbitrage_opportunities"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    event_id = Column(PostgresUUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    market_type = Column(String(100), nullable=False)
    total_stake = Column(Numeric(12, 2), nullable=False)
    guaranteed_profit = Column(Numeric(12, 2), nullable=False)
    profit_margin = Column(Numeric(5, 4), nullable=False)
    roi = Column(Numeric(5, 4), nullable=False)
    status = Column(String(50), nullable=False, default="detected")
    detected_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    max_exposure = Column(Numeric(12, 2), nullable=False)
    risk_score = Column(Numeric(3, 2), default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    event = relationship("EventModel")
    bets = relationship("ArbitrageBetModel", back_populates="opportunity", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_arb_opp_status_detected", "status", "detected_at"),
        Index("idx_arb_opp_profit_margin", "profit_margin"),
    )


class ArbitrageBetModel(Base):
    """Arbitrage bet database model."""
    __tablename__ = "arbitrage_bets"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    opportunity_id = Column(PostgresUUID(as_uuid=True), ForeignKey("arbitrage_opportunities.id"), nullable=False)
    bookmaker_id = Column(String(100), nullable=False)
    outcome = Column(String(255), nullable=False)
    decimal_odds = Column(Numeric(10, 3), nullable=False)
    stake = Column(Numeric(12, 2), nullable=False)
    potential_payout = Column(Numeric(12, 2), nullable=False)
    potential_profit = Column(Numeric(12, 2), nullable=False)
    bet_id = Column(String(255), nullable=True)
    status = Column(String(50), default="pending")
    placed_at = Column(DateTime, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    
    # Relationships
    opportunity = relationship("ArbitrageOpportunityModel", back_populates="bets")
    
    __table_args__ = (
        Index("idx_arb_bets_opportunity", "opportunity_id"),
        Index("idx_arb_bets_bookmaker", "bookmaker_id"),
        Index("idx_arb_bets_status", "status"),
    )


class BetModel(Base):
    """Bet database model."""
    __tablename__ = "bets"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    placement_id = Column(PostgresUUID(as_uuid=True), nullable=False)
    bookmaker_id = Column(String(100), nullable=False, index=True)
    bookmaker_bet_id = Column(String(255), nullable=False, index=True)
    event_id = Column(PostgresUUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    market_type = Column(String(100), nullable=False)
    outcome = Column(String(255), nullable=False)
    decimal_odds = Column(Numeric(10, 3), nullable=False)
    stake = Column(Numeric(12, 2), nullable=False)
    potential_payout = Column(Numeric(12, 2), nullable=False)
    status = Column(String(50), nullable=False, default="pending")
    placed_at = Column(DateTime, default=datetime.utcnow)
    confirmed_at = Column(DateTime, nullable=True)
    settled_at = Column(DateTime, nullable=True)
    outcome_result = Column(String(50), nullable=True)
    actual_payout = Column(Numeric(12, 2), nullable=True)
    profit_loss = Column(Numeric(12, 2), nullable=True)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    event = relationship("EventModel")
    
    __table_args__ = (
        Index("idx_bets_bookmaker_status", "bookmaker_id", "status"),
        Index("idx_bets_placed_at", "placed_at"),
        UniqueConstraint("bookmaker_id", "bookmaker_bet_id", name="uq_bets_bookmaker_bet_id"),
    )


class AccountModel(Base):
    """Account database model."""
    __tablename__ = "accounts"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    bookmaker_id = Column(String(100), nullable=False, index=True)
    account_id = Column(String(255), nullable=False)
    username = Column(String(255), nullable=False)
    email = Column(String(255), nullable=True)
    status = Column(String(50), nullable=False, default="active")
    max_exposure = Column(Numeric(12, 2), nullable=False, default=10000)
    max_concurrent_bets = Column(Integer, default=10)
    api_key = Column(Text, nullable=False)  # Encrypted
    api_secret = Column(Text, nullable=True)  # Encrypted
    rate_limit = Column(Integer, default=60)
    country = Column(String(100), nullable=True)
    jurisdiction = Column(String(100), nullable=True)
    restricted_markets = Column(Text, nullable=True)  # JSON array
    restricted_sports = Column(Text, nullable=True)  # JSON array
    created_at = Column(DateTime, default=datetime.utcnow)
    last_activity = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    balances = relationship("AccountBalanceModel", back_populates="account", cascade="all, delete-orphan")
    transactions = relationship("TransactionModel", back_populates="account", cascade="all, delete-orphan")
    
    __table_args__ = (
        UniqueConstraint("bookmaker_id", "account_id", name="uq_accounts_bookmaker_account"),
    )


class AccountBalanceModel(Base):
    """Account balance database model."""
    __tablename__ = "account_balances"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    account_id = Column(PostgresUUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False)
    bookmaker_id = Column(String(100), nullable=False)
    available_balance = Column(Numeric(12, 2), nullable=False)
    total_balance = Column(Numeric(12, 2), nullable=False)
    pending_balance = Column(Numeric(12, 2), default=0)
    frozen_balance = Column(Numeric(12, 2), default=0)
    currency = Column(String(10), nullable=False, default="USD")
    max_bet = Column(Numeric(12, 2), nullable=True)
    min_bet = Column(Numeric(12, 2), nullable=True)
    daily_limit = Column(Numeric(12, 2), nullable=True)
    weekly_limit = Column(Numeric(12, 2), nullable=True)
    monthly_limit = Column(Numeric(12, 2), nullable=True)
    daily_volume = Column(Numeric(12, 2), default=0)
    weekly_volume = Column(Numeric(12, 2), default=0)
    monthly_volume = Column(Numeric(12, 2), default=0)
    last_updated = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    
    # Relationships
    account = relationship("AccountModel", back_populates="balances")
    
    __table_args__ = (
        Index("idx_account_balances_account", "account_id"),
        Index("idx_account_balances_last_updated", "last_updated"),
    )


class TransactionModel(Base):
    """Transaction database model."""
    __tablename__ = "transactions"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    account_id = Column(PostgresUUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False)
    bookmaker_id = Column(String(100), nullable=False)
    transaction_type = Column(String(50), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), nullable=False, default="USD")
    reference_id = Column(String(255), nullable=True)
    bet_id = Column(PostgresUUID(as_uuid=True), ForeignKey("bets.id"), nullable=True)
    description = Column(Text, nullable=True)
    balance_before = Column(Numeric(12, 2), nullable=False)
    balance_after = Column(Numeric(12, 2), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)
    
    # Relationships
    account = relationship("AccountModel", back_populates="transactions")
    bet = relationship("BetModel")
    
    __table_args__ = (
        Index("idx_transactions_account", "account_id"),
        Index("idx_transactions_type", "transaction_type"),
        Index("idx_transactions_created_at", "created_at"),
    )


class SystemMetricsModel(Base):
    """System metrics database model."""
    __tablename__ = "system_metrics"
    
    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid4)
    metric_name = Column(String(100), nullable=False, index=True)
    metric_value = Column(Numeric(15, 4), nullable=False)
    metric_unit = Column(String(50), nullable=True)
    tags = Column(Text, nullable=True)  # JSON object
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    
    __table_args__ = (
        Index("idx_system_metrics_name_timestamp", "metric_name", "timestamp"),
    )
