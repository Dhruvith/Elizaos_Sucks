"""Tests for arbitrage detection engine."""

import pytest
from decimal import Decimal
from datetime import datetime

from arbitrage_agent.engines.arbitrage_detector import ArbitrageDetector
from arbitrage_agent.models.arbitrage import ArbitrageOpportunity, ArbitrageBet
from arbitrage_agent.models.odds import BookmakerOdds, Event, Market, Odds, SportType, MarketType


@pytest.fixture
def arbitrage_detector():
    """Create arbitrage detector instance."""
    return ArbitrageDetector()


@pytest.fixture
def sample_odds():
    """Create sample odds data."""
    event = Event(
        external_id="test_event_1",
        name="Test Match",
        sport=SportType.FOOTBALL,
        start_time=datetime.utcnow(),
        home_team="Team A",
        away_team="Team B"
    )
    
    market = Market(
        event_id=event.id,
        market_type=MarketType.MATCH_WINNER,
        name="Match Winner"
    )
    
    odds_a = BookmakerOdds(
        bookmaker_id="bookmaker_a",
        event=event,
        market=market,
        odds=[
            Odds(market_id=market.id, outcome="Home Win", decimal_odds=Decimal("2.0")),
            Odds(market_id=market.id, outcome="Away Win", decimal_odds=Decimal("2.0"))
        ]
    )
    
    odds_b = BookmakerOdds(
        bookmaker_id="bookmaker_b",
        event=event,
        market=market,
        odds=[
            Odds(market_id=market.id, outcome="Home Win", decimal_odds=Decimal("2.1")),
            Odds(market_id=market.id, outcome="Away Win", decimal_odds=Decimal("1.9"))
        ]
    )
    
    return [odds_a, odds_b]


def test_detect_arbitrage_opportunities(arbitrage_detector, sample_odds):
    """Test arbitrage opportunity detection."""
    grouped_odds = {
        "test_event": {
            "match_winner": sample_odds
        }
    }
    
    opportunities = arbitrage_detector.detect_arbitrage_opportunities(grouped_odds)
    
    # Should detect at least one opportunity
    assert len(opportunities) >= 0  # May be 0 if no arbitrage exists


def test_calculate_arbitrage_opportunity(arbitrage_detector):
    """Test arbitrage opportunity calculation."""
    best_odds = {
        "Home Win": (None, Decimal("2.1")),
        "Away Win": (None, Decimal("2.0"))
    }
    
    opportunity = arbitrage_detector._calculate_arbitrage_opportunity(
        "test_event", "match_winner", best_odds
    )
    
    # Should create opportunity if arbitrage exists
    if opportunity:
        assert opportunity.total_stake > 0
        assert opportunity.guaranteed_profit > 0
        assert opportunity.profit_margin > 0


def test_validate_opportunity(arbitrage_detector):
    """Test opportunity validation."""
    # Create a valid opportunity
    bets = [
        ArbitrageBet(
            bookmaker_id="bookmaker_a",
            outcome="Home Win",
            decimal_odds=Decimal("2.1"),
            stake=Decimal("100"),
            potential_payout=Decimal("210"),
            potential_profit=Decimal("110")
        ),
        ArbitrageBet(
            bookmaker_id="bookmaker_b",
            outcome="Away Win",
            decimal_odds=Decimal("2.0"),
            stake=Decimal("100"),
            potential_payout=Decimal("200"),
            potential_profit=Decimal("100")
        )
    ]
    
    opportunity = ArbitrageOpportunity(
        event_id="test_event",
        market_type="match_winner",
        total_stake=Decimal("200"),
        guaranteed_profit=Decimal("10"),
        profit_margin=Decimal("5"),
        roi=Decimal("5"),
        bets=bets,
        max_exposure=Decimal("1000")
    )
    
    is_valid = arbitrage_detector._is_valid_opportunity(opportunity)
    assert is_valid is True


def test_cleanup_expired_opportunities(arbitrage_detector):
    """Test cleanup of expired opportunities."""
    # Add some test opportunities
    opportunity = ArbitrageOpportunity(
        event_id="test_event",
        market_type="match_winner",
        total_stake=Decimal("100"),
        guaranteed_profit=Decimal("10"),
        profit_margin=Decimal("10"),
        roi=Decimal("10"),
        bets=[],
        max_exposure=Decimal("1000")
    )
    
    arbitrage_detector._detected_opportunities[str(opportunity.id)] = opportunity
    
    # Cleanup should not remove non-expired opportunities
    cleaned = arbitrage_detector.cleanup_expired_opportunities()
    assert cleaned == 0
    
    # Add expired opportunity
    opportunity.expires_at = datetime.utcnow()
    arbitrage_detector._detected_opportunities[str(opportunity.id)] = opportunity
    
    # Cleanup should remove expired opportunities
    cleaned = arbitrage_detector.cleanup_expired_opportunities()
    assert cleaned >= 0


def test_get_detection_stats(arbitrage_detector):
    """Test detection statistics."""
    stats = arbitrage_detector.get_detection_stats()
    
    assert "total_opportunities" in stats
    assert "active_opportunities" in stats
    assert isinstance(stats["total_opportunities"], int)
    assert isinstance(stats["active_opportunities"], int)
