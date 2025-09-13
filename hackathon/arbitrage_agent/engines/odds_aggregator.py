"""Odds aggregation and normalization engine."""

import asyncio
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple
from uuid import UUID

from ..connectors.manager import get_connector_manager
from ..models.odds import BookmakerOdds, Event, Market, Odds, MarketType, SportType
from ..config.risk import load_risk_config

logger = logging.getLogger(__name__)


class OddsAggregator:
    """Aggregates and normalizes odds from multiple bookmakers."""
    
    def __init__(self):
        """Initialize odds aggregator."""
        self.connector_manager = get_connector_manager()
        self.risk_config = load_risk_config()
        self._odds_cache: Dict[str, BookmakerOdds] = {}
        self._cache_ttl = timedelta(seconds=30)  # 30 second cache TTL
    
    async def get_live_odds(
        self, 
        sports: Optional[List[str]] = None,
        market_types: Optional[List[str]] = None
    ) -> Dict[str, List[BookmakerOdds]]:
        """Get live odds from all bookmakers."""
        try:
            # Get events from all bookmakers
            events_by_bookmaker = await self.connector_manager.get_events(
                sport=sports[0] if sports else None,
                limit=100
            )
            
            # Collect all unique events
            all_events = self._collect_unique_events(events_by_bookmaker)
            
            # Get odds for each event and market combination
            odds_by_bookmaker = {}
            
            for bookmaker_id, events in events_by_bookmaker.items():
                bookmaker_odds = []
                
                for event in events:
                    # Skip if event is not in our supported sports
                    if sports and event.sport not in sports:
                        continue
                    
                    # Get markets for this event
                    markets = await self._get_markets_for_event(bookmaker_id, event)
                    
                    for market in markets:
                        # Skip if market type is not supported
                        if market_types and market.market_type not in market_types:
                            continue
                        
                        # Skip if market is excluded by risk config
                        if market.market_type in self.risk_config.excluded_markets:
                            continue
                        
                        try:
                            odds = await self.connector_manager.get_odds_for_event(
                                event.external_id, 
                                market.market_type
                            )
                            
                            if odds and bookmaker_id in odds:
                                bookmaker_odds.append(odds[bookmaker_id])
                                
                        except Exception as e:
                            logger.error(f"Failed to get odds for {event.name} - {market.name}: {e}")
                
                odds_by_bookmaker[bookmaker_id] = bookmaker_odds
            
            return odds_by_bookmaker
            
        except Exception as e:
            logger.error(f"Failed to get live odds: {e}")
            return {}
    
    def _collect_unique_events(self, events_by_bookmaker: Dict[str, List[Event]]) -> List[Event]:
        """Collect unique events across all bookmakers."""
        unique_events = {}
        
        for bookmaker_id, events in events_by_bookmaker.items():
            for event in events:
                # Use event name and start time as unique key
                key = f"{event.name}_{event.start_time.isoformat()}"
                
                if key not in unique_events:
                    unique_events[key] = event
        
        return list(unique_events.values())
    
    async def _get_markets_for_event(self, bookmaker_id: str, event: Event) -> List[Market]:
        """Get markets for a specific event from a bookmaker."""
        try:
            connector = await self.connector_manager.get_connector(bookmaker_id)
            if not connector:
                return []
            
            async with connector:
                return await connector.get_markets(event.external_id)
        except Exception as e:
            logger.error(f"Failed to get markets for event {event.name}: {e}")
            return []
    
    def normalize_odds(self, raw_odds: BookmakerOdds) -> BookmakerOdds:
        """Normalize odds data for consistency."""
        try:
            # Apply commission adjustment
            adjusted_odds = []
            for odd in raw_odds.odds:
                # Adjust for commission: odds = original_odds / (1 - commission)
                if raw_odds.commission > 0:
                    adjusted_odds_value = odd.decimal_odds / (1 - raw_odds.commission)
                else:
                    adjusted_odds_value = odd.decimal_odds
                
                # Create new odds with adjusted value
                adjusted_odd = Odds(
                    market_id=odd.market_id,
                    outcome=odd.outcome,
                    decimal_odds=adjusted_odds_value,
                    fractional_odds=odd.fractional_odds,
                    american_odds=odd.american_odds
                )
                adjusted_odds.append(adjusted_odd)
            
            # Create normalized bookmaker odds
            normalized_odds = BookmakerOdds(
                bookmaker_id=raw_odds.bookmaker_id,
                event=raw_odds.event,
                market=raw_odds.market,
                odds=adjusted_odds,
                commission=Decimal("0"),  # Already applied
                max_bet=raw_odds.max_bet,
                min_bet=raw_odds.min_bet,
                timestamp=raw_odds.timestamp,
                last_updated=datetime.utcnow()
            )
            
            return normalized_odds
            
        except Exception as e:
            logger.error(f"Failed to normalize odds: {e}")
            return raw_odds
    
    def group_odds_by_event_market(
        self, 
        odds_by_bookmaker: Dict[str, List[BookmakerOdds]]
    ) -> Dict[str, Dict[str, List[BookmakerOdds]]]:
        """Group odds by event and market type."""
        grouped_odds = {}
        
        for bookmaker_id, odds_list in odds_by_bookmaker.items():
            for odds in odds_list:
                # Create key for event and market
                event_key = f"{odds.event.name}_{odds.event.start_time.isoformat()}"
                market_key = odds.market.market_type
                
                if event_key not in grouped_odds:
                    grouped_odds[event_key] = {}
                
                if market_key not in grouped_odds[event_key]:
                    grouped_odds[event_key][market_key] = []
                
                # Normalize odds before adding
                normalized_odds = self.normalize_odds(odds)
                grouped_odds[event_key][market_key].append(normalized_odds)
        
        return grouped_odds
    
    def find_best_odds(
        self, 
        odds_list: List[BookmakerOdds]
    ) -> Dict[str, Tuple[BookmakerOdds, Odds]]:
        """Find best odds for each outcome across bookmakers."""
        best_odds = {}
        
        # Collect all outcomes and their odds
        outcome_odds = {}
        
        for bookmaker_odds in odds_list:
            for odd in bookmaker_odds.odds:
                outcome = odd.outcome
                
                if outcome not in outcome_odds:
                    outcome_odds[outcome] = []
                
                outcome_odds[outcome].append((bookmaker_odds, odd))
        
        # Find best odds for each outcome
        for outcome, odds_pairs in outcome_odds.items():
            # Sort by decimal odds (highest first)
            best_pair = max(odds_pairs, key=lambda x: x[1].decimal_odds)
            best_odds[outcome] = best_pair
        
        return best_odds
    
    def validate_odds_quality(self, odds: BookmakerOdds) -> bool:
        """Validate odds quality and consistency."""
        try:
            # Check if odds are within reasonable range
            for odd in odds.odds:
                if odd.decimal_odds < self.risk_config.min_odds:
                    logger.warning(f"Odds too low: {odd.decimal_odds}")
                    return False
                
                if odd.decimal_odds > self.risk_config.max_odds:
                    logger.warning(f"Odds too high: {odd.decimal_odds}")
                    return False
            
            # Check total implied probability
            total_prob = sum(odd.implied_probability for odd in odds.odds)
            
            # Should be close to 1.0 (allowing for margin)
            if total_prob < 0.8 or total_prob > 1.2:
                logger.warning(f"Implied probability out of range: {total_prob}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to validate odds quality: {e}")
            return False
    
    def calculate_odds_deviation(
        self, 
        odds_list: List[BookmakerOdds]
    ) -> Dict[str, Decimal]:
        """Calculate odds deviation across bookmakers."""
        if len(odds_list) < 2:
            return {}
        
        # Group odds by outcome
        outcome_odds = {}
        for bookmaker_odds in odds_list:
            for odd in bookmaker_odds.odds:
                outcome = odd.outcome
                if outcome not in outcome_odds:
                    outcome_odds[outcome] = []
                outcome_odds[outcome].append(odd.decimal_odds)
        
        # Calculate deviation for each outcome
        deviations = {}
        for outcome, odds_values in outcome_odds.items():
            if len(odds_values) < 2:
                continue
            
            # Calculate mean and standard deviation
            mean_odds = sum(odds_values) / len(odds_values)
            variance = sum((x - mean_odds) ** 2 for x in odds_values) / len(odds_values)
            std_dev = variance ** 0.5
            
            # Calculate coefficient of variation
            if mean_odds > 0:
                deviation = std_dev / mean_odds
                deviations[outcome] = deviation
        
        return deviations
    
    def is_odds_anomaly(self, deviations: Dict[str, Decimal]) -> bool:
        """Check if odds show anomalous patterns."""
        if not deviations:
            return False
        
        # Check if any deviation exceeds threshold
        max_deviation = max(deviations.values())
        return max_deviation > self.risk_config.max_odds_deviation
    
    async def get_cached_odds(self, cache_key: str) -> Optional[BookmakerOdds]:
        """Get odds from cache if still valid."""
        if cache_key in self._odds_cache:
            cached_odds = self._odds_cache[cache_key]
            if datetime.utcnow() - cached_odds.last_updated < self._cache_ttl:
                return cached_odds
            else:
                # Remove expired cache entry
                del self._odds_cache[cache_key]
        
        return None
    
    def cache_odds(self, cache_key: str, odds: BookmakerOdds) -> None:
        """Cache odds for future use."""
        self._odds_cache[cache_key] = odds
    
    def clear_cache(self) -> None:
        """Clear all cached odds."""
        self._odds_cache.clear()
    
    def get_cache_stats(self) -> Dict[str, int]:
        """Get cache statistics."""
        return {
            "cached_odds": len(self._odds_cache),
            "cache_ttl_seconds": self._cache_ttl.total_seconds()
        }
