"""Base bookmaker connector interface."""

import asyncio
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from uuid import UUID

import httpx
from pydantic import BaseModel

from ..config.bookmakers import BookmakerConfig
from ..models.odds import BookmakerOdds, Event, Market, Odds, MarketType, SportType
from ..models.bet import BetPlacement, Bet, BetStatus
from ..models.account import Account, AccountBalance, Transaction, TransactionType


logger = logging.getLogger(__name__)


class ConnectorError(Exception):
    """Base exception for connector errors."""
    pass


class APIError(ConnectorError):
    """API-related errors."""
    pass


class AuthenticationError(ConnectorError):
    """Authentication errors."""
    pass


class RateLimitError(ConnectorError):
    """Rate limiting errors."""
    pass


class BetPlacementError(ConnectorError):
    """Bet placement errors."""
    pass


class BaseBookmakerConnector(ABC):
    """Base class for bookmaker API connectors."""
    
    def __init__(self, config: BookmakerConfig):
        """Initialize connector with configuration."""
        self.config = config
        self.bookmaker_id = config.name.lower().replace(" ", "_")
        self.client: Optional[httpx.AsyncClient] = None
        self._rate_limiter = asyncio.Semaphore(config.rate_limit)
        self._last_request_time = datetime.utcnow()
        
    async def __aenter__(self):
        """Async context manager entry."""
        await self.connect()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.disconnect()
    
    async def connect(self) -> None:
        """Establish connection to bookmaker API."""
        if self.client is None:
            self.client = httpx.AsyncClient(
                base_url=self.config.api_url,
                timeout=self.config.timeout,
                headers=self._get_default_headers()
            )
            logger.info(f"Connected to {self.config.name} API")
    
    async def disconnect(self) -> None:
        """Close connection to bookmaker API."""
        if self.client:
            await self.client.aclose()
            self.client = None
            logger.info(f"Disconnected from {self.config.name} API")
    
    def _get_default_headers(self) -> Dict[str, str]:
        """Get default HTTP headers."""
        headers = {
            "User-Agent": "ArbitrageAgent/1.0.0",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        headers.update(self.config.headers)
        return headers
    
    async def _rate_limit(self) -> None:
        """Apply rate limiting."""
        async with self._rate_limiter:
            now = datetime.utcnow()
            time_since_last = (now - self._last_request_time).total_seconds()
            min_interval = 60.0 / self.config.rate_limit
            
            if time_since_last < min_interval:
                sleep_time = min_interval - time_since_last
                await asyncio.sleep(sleep_time)
            
            self._last_request_time = datetime.utcnow()
    
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        retries: Optional[int] = None
    ) -> Dict[str, Any]:
        """Make HTTP request with rate limiting and retry logic."""
        if retries is None:
            retries = self.config.retry_attempts
        
        await self._rate_limit()
        
        for attempt in range(retries + 1):
            try:
                response = await self.client.request(
                    method=method,
                    url=endpoint,
                    params=params,
                    json=data
                )
                
                if response.status_code == 429:
                    raise RateLimitError(f"Rate limit exceeded: {response.text}")
                
                if response.status_code == 401:
                    raise AuthenticationError(f"Authentication failed: {response.text}")
                
                if response.status_code >= 400:
                    raise APIError(f"API error {response.status_code}: {response.text}")
                
                return response.json()
                
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                if attempt == retries:
                    raise APIError(f"Request failed after {retries} retries: {e}")
                
                delay = self.config.retry_delay * (2 ** attempt)
                logger.warning(f"Request failed, retrying in {delay}s: {e}")
                await asyncio.sleep(delay)
    
    @abstractmethod
    async def get_events(self, sport: Optional[str] = None, limit: int = 100) -> List[Event]:
        """Get list of events from bookmaker."""
        pass
    
    @abstractmethod
    async def get_markets(self, event_id: str) -> List[Market]:
        """Get markets for a specific event."""
        pass
    
    @abstractmethod
    async def get_odds(self, event_id: str, market_type: str) -> BookmakerOdds:
        """Get odds for a specific event and market."""
        pass
    
    @abstractmethod
    async def get_account_balance(self) -> AccountBalance:
        """Get account balance information."""
        pass
    
    @abstractmethod
    async def place_bet(self, placement: BetPlacement) -> Bet:
        """Place a bet with the bookmaker."""
        pass
    
    @abstractmethod
    async def get_bet_status(self, bet_id: str) -> Bet:
        """Get status of a placed bet."""
        pass
    
    @abstractmethod
    async def cancel_bet(self, bet_id: str) -> bool:
        """Cancel a placed bet."""
        pass
    
    async def get_live_odds(self, event_ids: List[str]) -> List[BookmakerOdds]:
        """Get live odds for multiple events."""
        tasks = []
        for event_id in event_ids:
            # Get all market types for each event
            markets = await self.get_markets(event_id)
            for market in markets:
                task = self.get_odds(event_id, market.market_type)
                tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions and return valid odds
        valid_odds = []
        for result in results:
            if isinstance(result, BookmakerOdds):
                valid_odds.append(result)
            elif isinstance(result, Exception):
                logger.error(f"Failed to get odds: {result}")
        
        return valid_odds
    
    def normalize_event(self, raw_event: Dict[str, Any]) -> Event:
        """Normalize event data from bookmaker API."""
        # This should be implemented by each connector to handle
        # bookmaker-specific event format
        raise NotImplementedError("Subclasses must implement normalize_event")
    
    def normalize_market(self, raw_market: Dict[str, Any], event_id: UUID) -> Market:
        """Normalize market data from bookmaker API."""
        # This should be implemented by each connector to handle
        # bookmaker-specific market format
        raise NotImplementedError("Subclasses must implement normalize_market")
    
    def normalize_odds(self, raw_odds: Dict[str, Any], market_id: UUID) -> List[Odds]:
        """Normalize odds data from bookmaker API."""
        # This should be implemented by each connector to handle
        # bookmaker-specific odds format
        raise NotImplementedError("Subclasses must implement normalize_odds")
    
    def calculate_stake_limits(self, odds: Decimal, available_balance: Decimal) -> Tuple[Decimal, Decimal]:
        """Calculate min and max stake based on odds and balance."""
        min_stake = max(self.config.min_bet, Decimal("1"))
        max_stake = min(
            self.config.max_bet,
            available_balance * Decimal("0.1"),  # Max 10% of balance
            self.config.max_exposure
        )
        
        # Adjust for odds (higher odds = lower max stake)
        if odds > Decimal("10"):
            max_stake = min(max_stake, available_balance * Decimal("0.05"))
        
        return min_stake, max_stake
    
    def is_market_supported(self, market_type: str) -> bool:
        """Check if market type is supported."""
        return market_type in self.config.supported_markets
    
    def is_sport_supported(self, sport: str) -> bool:
        """Check if sport is supported."""
        return sport in self.config.supported_sports
    
    async def health_check(self) -> bool:
        """Check if connector is healthy."""
        try:
            await self.get_account_balance()
            return True
        except Exception as e:
            logger.error(f"Health check failed for {self.config.name}: {e}")
            return False
