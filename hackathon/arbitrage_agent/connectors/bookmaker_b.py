"""Bookmaker B API connector implementation."""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from ..connectors.base import BaseBookmakerConnector, APIError, AuthenticationError
from ..models.odds import BookmakerOdds, Event, Market, Odds, MarketType, SportType
from ..models.bet import BetPlacement, Bet, BetStatus
from ..models.account import AccountBalance, Transaction, TransactionType

logger = logging.getLogger(__name__)


class BookmakerBConnector(BaseBookmakerConnector):
    """Connector for Bookmaker B API."""
    
    def __init__(self, config):
        """Initialize Bookmaker B connector."""
        super().__init__(config)
        self.bookmaker_id = "bookmaker_b"
    
    def _get_auth_headers(self) -> Dict[str, str]:
        """Get authentication headers."""
        return {
            "X-API-Key": self.config.api_key,
            "X-Client-Version": "1.0.0"
        }
    
    async def get_events(self, sport: Optional[str] = None, limit: int = 100) -> List[Event]:
        """Get list of events from Bookmaker B."""
        try:
            params = {"limit": limit, "status": "active"}
            if sport:
                params["sport_category"] = sport
            
            response = await self._make_request(
                "GET",
                "/sports/events",
                params=params
            )
            
            events = []
            for event_data in response.get("data", []):
                event = self.normalize_event(event_data)
                events.append(event)
            
            logger.info(f"Retrieved {len(events)} events from Bookmaker B")
            return events
            
        except Exception as e:
            logger.error(f"Failed to get events from Bookmaker B: {e}")
            raise APIError(f"Failed to get events: {e}")
    
    async def get_markets(self, event_id: str) -> List[Market]:
        """Get markets for a specific event."""
        try:
            response = await self._make_request(
                "GET",
                f"/sports/events/{event_id}/markets"
            )
            
            markets = []
            for market_data in response.get("markets", []):
                market = self.normalize_market(market_data, UUID(event_id))
                markets.append(market)
            
            logger.info(f"Retrieved {len(markets)} markets for event {event_id}")
            return markets
            
        except Exception as e:
            logger.error(f"Failed to get markets for event {event_id}: {e}")
            raise APIError(f"Failed to get markets: {e}")
    
    async def get_odds(self, event_id: str, market_type: str) -> BookmakerOdds:
        """Get odds for a specific event and market."""
        try:
            response = await self._make_request(
                "GET",
                f"/sports/events/{event_id}/odds",
                params={"market": market_type}
            )
            
            # Bookmaker B returns data in different structure
            event_data = response.get("event", {})
            market_data = response.get("market", {})
            selections = response.get("selections", [])
            
            # Normalize data
            event = self.normalize_event(event_data)
            market = self.normalize_market(market_data, event.id)
            odds = self.normalize_odds(selections, market.id)
            
            bookmaker_odds = BookmakerOdds(
                bookmaker_id=self.bookmaker_id,
                event=event,
                market=market,
                odds=odds,
                commission=Decimal(str(self.config.commission)),
                max_bet=Decimal(str(self.config.max_bet)),
                min_bet=Decimal(str(self.config.min_bet))
            )
            
            logger.debug(f"Retrieved odds for {event.name} - {market.name}")
            return bookmaker_odds
            
        except Exception as e:
            logger.error(f"Failed to get odds for event {event_id}, market {market_type}: {e}")
            raise APIError(f"Failed to get odds: {e}")
    
    async def get_account_balance(self) -> AccountBalance:
        """Get account balance information."""
        try:
            response = await self._make_request(
                "GET",
                "/user/account/balance"
            )
            
            balance_data = response.get("account", {})
            
            balance = AccountBalance(
                bookmaker_id=self.bookmaker_id,
                account_id=balance_data.get("user_id", "default"),
                available_balance=Decimal(str(balance_data.get("available_funds", 0))),
                total_balance=Decimal(str(balance_data.get("total_funds", 0))),
                pending_balance=Decimal(str(balance_data.get("pending_funds", 0))),
                frozen_balance=Decimal(str(balance_data.get("frozen_funds", 0))),
                currency=balance_data.get("currency_code", "USD"),
                max_bet=Decimal(str(balance_data.get("max_bet_amount", self.config.max_bet))),
                min_bet=Decimal(str(balance_data.get("min_bet_amount", self.config.min_bet))),
                daily_limit=Decimal(str(balance_data.get("daily_limit", 0))),
                daily_volume=Decimal(str(balance_data.get("daily_volume", 0))),
                last_updated=datetime.utcnow()
            )
            
            logger.debug(f"Retrieved balance: {balance.available_balance} {balance.currency}")
            return balance
            
        except Exception as e:
            logger.error(f"Failed to get account balance: {e}")
            raise APIError(f"Failed to get balance: {e}")
    
    async def place_bet(self, placement: BetPlacement) -> Bet:
        """Place a bet with Bookmaker B."""
        try:
            bet_data = {
                "event_id": str(placement.event_id),
                "market": placement.market_type,
                "selection": placement.outcome,
                "odds": float(placement.decimal_odds),
                "stake": float(placement.stake),
                "client_reference": placement.request_id
            }
            
            response = await self._make_request(
                "POST",
                "/betting/place",
                data=bet_data
            )
            
            bet_response = response.get("bet", {})
            
            bet = Bet(
                placement_id=placement.id,
                bookmaker_id=self.bookmaker_id,
                bookmaker_bet_id=bet_response.get("bet_reference"),
                event_id=placement.event_id,
                market_type=placement.market_type,
                outcome=placement.outcome,
                decimal_odds=placement.decimal_odds,
                stake=placement.stake,
                potential_payout=placement.stake * placement.decimal_odds,
                status=BetStatus.PLACED,
                placed_at=datetime.utcnow()
            )
            
            logger.info(f"Placed bet {bet.bookmaker_bet_id} for {placement.stake} at odds {placement.decimal_odds}")
            return bet
            
        except Exception as e:
            logger.error(f"Failed to place bet: {e}")
            raise APIError(f"Failed to place bet: {e}")
    
    async def get_bet_status(self, bet_id: str) -> Bet:
        """Get status of a placed bet."""
        try:
            response = await self._make_request(
                "GET",
                f"/betting/bets/{bet_id}"
            )
            
            bet_data = response.get("bet", {})
            
            # Map bookmaker status to our status
            status_mapping = {
                "pending": BetStatus.PENDING,
                "accepted": BetStatus.PLACED,
                "confirmed": BetStatus.CONFIRMED,
                "settled": BetStatus.SETTLED,
                "cancelled": BetStatus.CANCELLED,
                "rejected": BetStatus.FAILED
            }
            
            bet = Bet(
                id=uuid4(),
                placement_id=uuid4(),  # Would need to track this
                bookmaker_id=self.bookmaker_id,
                bookmaker_bet_id=bet_id,
                event_id=UUID(bet_data.get("event_id")),
                market_type=bet_data.get("market"),
                outcome=bet_data.get("selection"),
                decimal_odds=Decimal(str(bet_data.get("odds", 1))),
                stake=Decimal(str(bet_data.get("stake", 0))),
                potential_payout=Decimal(str(bet_data.get("potential_payout", 0))),
                status=status_mapping.get(bet_data.get("status", "pending"), BetStatus.PENDING),
                placed_at=datetime.fromisoformat(bet_data.get("placed_at", datetime.utcnow().isoformat())),
                confirmed_at=datetime.fromisoformat(bet_data.get("confirmed_at")) if bet_data.get("confirmed_at") else None
            )
            
            return bet
            
        except Exception as e:
            logger.error(f"Failed to get bet status for {bet_id}: {e}")
            raise APIError(f"Failed to get bet status: {e}")
    
    async def cancel_bet(self, bet_id: str) -> bool:
        """Cancel a placed bet."""
        try:
            response = await self._make_request(
                "POST",
                f"/betting/bets/{bet_id}/cancel"
            )
            
            success = response.get("success", False)
            if success:
                logger.info(f"Cancelled bet {bet_id}")
            else:
                logger.warning(f"Failed to cancel bet {bet_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to cancel bet {bet_id}: {e}")
            raise APIError(f"Failed to cancel bet: {e}")
    
    def normalize_event(self, raw_event: Dict[str, Any]) -> Event:
        """Normalize event data from Bookmaker B API."""
        return Event(
            external_id=raw_event.get("event_id", ""),
            name=raw_event.get("event_name", ""),
            sport=SportType(raw_event.get("sport_category", "football")),
            start_time=datetime.fromisoformat(raw_event.get("start_time", datetime.utcnow().isoformat())),
            home_team=raw_event.get("home_team", ""),
            away_team=raw_event.get("away_team", ""),
            league=raw_event.get("competition"),
            country=raw_event.get("country")
        )
    
    def normalize_market(self, raw_market: Dict[str, Any], event_id: UUID) -> Market:
        """Normalize market data from Bookmaker B API."""
        return Market(
            event_id=event_id,
            market_type=MarketType(raw_market.get("market_type", "match_winner")),
            name=raw_market.get("market_name", ""),
            parameters=raw_market.get("market_parameters", {})
        )
    
    def normalize_odds(self, raw_odds: List[Dict[str, Any]], market_id: UUID) -> List[Odds]:
        """Normalize odds data from Bookmaker B API."""
        odds_list = []
        
        for selection in raw_odds:
            odds = Odds(
                market_id=market_id,
                outcome=selection.get("selection_name", ""),
                decimal_odds=Decimal(str(selection.get("decimal_odds", 1.01))),
                fractional_odds=selection.get("fractional_odds"),
                american_odds=selection.get("american_odds")
            )
            odds_list.append(odds)
        
        return odds_list
