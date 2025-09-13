"""Connector management system."""

import asyncio
import logging
from typing import Dict, List, Optional, Any
from uuid import UUID

from .base import BaseBookmakerConnector
from .bookmaker_a import BookmakerAConnector
from .bookmaker_b import BookmakerBConnector
from ..config.bookmakers import load_all_bookmaker_configs, BookmakerConfig
from ..models.odds import BookmakerOdds, Event, Market
from ..models.bet import BetPlacement, Bet
from ..models.account import AccountBalance

logger = logging.getLogger(__name__)


class ConnectorManager:
    """Manages all bookmaker connectors."""
    
    def __init__(self):
        """Initialize connector manager."""
        self.connectors: Dict[str, BaseBookmakerConnector] = {}
        self._initialized = False
    
    async def initialize(self) -> None:
        """Initialize all connectors."""
        if self._initialized:
            return
        
        try:
            configs = load_all_bookmaker_configs()
            
            for bookmaker_id, config in configs.items():
                connector = self._create_connector(bookmaker_id, config)
                if connector:
                    self.connectors[bookmaker_id] = connector
                    logger.info(f"Initialized connector for {bookmaker_id}")
            
            self._initialized = True
            logger.info(f"Initialized {len(self.connectors)} connectors")
            
        except Exception as e:
            logger.error(f"Failed to initialize connectors: {e}")
            raise
    
    def _create_connector(self, bookmaker_id: str, config: BookmakerConfig) -> Optional[BaseBookmakerConnector]:
        """Create connector instance based on bookmaker ID."""
        connector_map = {
            "bookmaker_a": BookmakerAConnector,
            "bookmaker_b": BookmakerBConnector,
        }
        
        connector_class = connector_map.get(bookmaker_id)
        if not connector_class:
            logger.warning(f"No connector found for bookmaker: {bookmaker_id}")
            return None
        
        try:
            return connector_class(config)
        except Exception as e:
            logger.error(f"Failed to create connector for {bookmaker_id}: {e}")
            return None
    
    async def get_connector(self, bookmaker_id: str) -> Optional[BaseBookmakerConnector]:
        """Get connector for specific bookmaker."""
        if not self._initialized:
            await self.initialize()
        
        return self.connectors.get(bookmaker_id)
    
    async def get_all_connectors(self) -> Dict[str, BaseBookmakerConnector]:
        """Get all connectors."""
        if not self._initialized:
            await self.initialize()
        
        return self.connectors.copy()
    
    async def get_events(self, sport: Optional[str] = None, limit: int = 100) -> Dict[str, List[Event]]:
        """Get events from all bookmakers."""
        if not self._initialized:
            await self.initialize()
        
        tasks = []
        for bookmaker_id, connector in self.connectors.items():
            task = self._get_events_safe(bookmaker_id, connector, sport, limit)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        events_by_bookmaker = {}
        for i, (bookmaker_id, _) in enumerate(self.connectors.items()):
            result = results[i]
            if isinstance(result, Exception):
                logger.error(f"Failed to get events from {bookmaker_id}: {result}")
                events_by_bookmaker[bookmaker_id] = []
            else:
                events_by_bookmaker[bookmaker_id] = result
        
        return events_by_bookmaker
    
    async def _get_events_safe(
        self, 
        bookmaker_id: str, 
        connector: BaseBookmakerConnector, 
        sport: Optional[str], 
        limit: int
    ) -> List[Event]:
        """Safely get events from a connector."""
        try:
            async with connector:
                return await connector.get_events(sport, limit)
        except Exception as e:
            logger.error(f"Error getting events from {bookmaker_id}: {e}")
            return []
    
    async def get_odds_for_event(self, event_id: str, market_type: str) -> Dict[str, BookmakerOdds]:
        """Get odds for specific event and market from all bookmakers."""
        if not self._initialized:
            await self.initialize()
        
        tasks = []
        for bookmaker_id, connector in self.connectors.items():
            task = self._get_odds_safe(bookmaker_id, connector, event_id, market_type)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        odds_by_bookmaker = {}
        for i, (bookmaker_id, _) in enumerate(self.connectors.items()):
            result = results[i]
            if isinstance(result, Exception):
                logger.error(f"Failed to get odds from {bookmaker_id}: {result}")
            else:
                odds_by_bookmaker[bookmaker_id] = result
        
        return odds_by_bookmaker
    
    async def _get_odds_safe(
        self, 
        bookmaker_id: str, 
        connector: BaseBookmakerConnector, 
        event_id: str, 
        market_type: str
    ) -> Optional[BookmakerOdds]:
        """Safely get odds from a connector."""
        try:
            async with connector:
                return await connector.get_odds(event_id, market_type)
        except Exception as e:
            logger.error(f"Error getting odds from {bookmaker_id}: {e}")
            return None
    
    async def get_account_balances(self) -> Dict[str, AccountBalance]:
        """Get account balances from all bookmakers."""
        if not self._initialized:
            await self.initialize()
        
        tasks = []
        for bookmaker_id, connector in self.connectors.items():
            task = self._get_balance_safe(bookmaker_id, connector)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        balances_by_bookmaker = {}
        for i, (bookmaker_id, _) in enumerate(self.connectors.items()):
            result = results[i]
            if isinstance(result, Exception):
                logger.error(f"Failed to get balance from {bookmaker_id}: {result}")
            else:
                balances_by_bookmaker[bookmaker_id] = result
        
        return balances_by_bookmaker
    
    async def _get_balance_safe(
        self, 
        bookmaker_id: str, 
        connector: BaseBookmakerConnector
    ) -> Optional[AccountBalance]:
        """Safely get balance from a connector."""
        try:
            async with connector:
                return await connector.get_account_balance()
        except Exception as e:
            logger.error(f"Error getting balance from {bookmaker_id}: {e}")
            return None
    
    async def place_bet(self, bookmaker_id: str, placement: BetPlacement) -> Optional[Bet]:
        """Place bet with specific bookmaker."""
        connector = await self.get_connector(bookmaker_id)
        if not connector:
            logger.error(f"No connector found for bookmaker: {bookmaker_id}")
            return None
        
        try:
            async with connector:
                return await connector.place_bet(placement)
        except Exception as e:
            logger.error(f"Failed to place bet with {bookmaker_id}: {e}")
            return None
    
    async def get_bet_status(self, bookmaker_id: str, bet_id: str) -> Optional[Bet]:
        """Get bet status from specific bookmaker."""
        connector = await self.get_connector(bookmaker_id)
        if not connector:
            logger.error(f"No connector found for bookmaker: {bookmaker_id}")
            return None
        
        try:
            async with connector:
                return await connector.get_bet_status(bet_id)
        except Exception as e:
            logger.error(f"Failed to get bet status from {bookmaker_id}: {e}")
            return None
    
    async def cancel_bet(self, bookmaker_id: str, bet_id: str) -> bool:
        """Cancel bet with specific bookmaker."""
        connector = await self.get_connector(bookmaker_id)
        if not connector:
            logger.error(f"No connector found for bookmaker: {bookmaker_id}")
            return False
        
        try:
            async with connector:
                return await connector.cancel_bet(bet_id)
        except Exception as e:
            logger.error(f"Failed to cancel bet with {bookmaker_id}: {e}")
            return False
    
    async def health_check(self) -> Dict[str, bool]:
        """Check health of all connectors."""
        if not self._initialized:
            await self.initialize()
        
        tasks = []
        for bookmaker_id, connector in self.connectors.items():
            task = self._health_check_safe(bookmaker_id, connector)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        health_status = {}
        for i, (bookmaker_id, _) in enumerate(self.connectors.items()):
            result = results[i]
            if isinstance(result, Exception):
                logger.error(f"Health check failed for {bookmaker_id}: {result}")
                health_status[bookmaker_id] = False
            else:
                health_status[bookmaker_id] = result
        
        return health_status
    
    async def _health_check_safe(
        self, 
        bookmaker_id: str, 
        connector: BaseBookmakerConnector
    ) -> bool:
        """Safely check health of a connector."""
        try:
            async with connector:
                return await connector.health_check()
        except Exception as e:
            logger.error(f"Health check error for {bookmaker_id}: {e}")
            return False
    
    async def close_all(self) -> None:
        """Close all connectors."""
        for bookmaker_id, connector in self.connectors.items():
            try:
                await connector.disconnect()
                logger.info(f"Closed connector for {bookmaker_id}")
            except Exception as e:
                logger.error(f"Error closing connector for {bookmaker_id}: {e}")
        
        self.connectors.clear()
        self._initialized = False


# Global instance
_connector_manager: Optional[ConnectorManager] = None


def get_connector_manager() -> ConnectorManager:
    """Get the global connector manager."""
    global _connector_manager
    if _connector_manager is None:
        _connector_manager = ConnectorManager()
    return _connector_manager
