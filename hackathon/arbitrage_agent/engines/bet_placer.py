"""Automated bet placement engine."""

import asyncio
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from ..connectors.manager import get_connector_manager
from ..models.arbitrage import ArbitrageOpportunity, ArbitrageBet, ArbitrageStatus
from ..models.bet import BetPlacement, Bet, BetStatus
from ..models.account import AccountBalance
from ..config.risk import load_risk_config

logger = logging.getLogger(__name__)


class BetPlacer:
    """Handles automated bet placement for arbitrage opportunities."""
    
    def __init__(self):
        """Initialize bet placer."""
        self.connector_manager = get_connector_manager()
        self.risk_config = load_risk_config()
        self._active_placements: Dict[str, List[BetPlacement]] = {}
    
    async def place_arbitrage_bets(
        self, 
        opportunity: ArbitrageOpportunity,
        stakes: Dict[str, Decimal]
    ) -> Tuple[bool, List[Bet], List[str]]:
        """Place all bets for an arbitrage opportunity."""
        try:
            # Update opportunity status
            opportunity.status = ArbitrageStatus.PLACING_BETS
            
            # Create bet placements
            placements = self._create_bet_placements(opportunity, stakes)
            
            # Store active placements
            self._active_placements[str(opportunity.id)] = placements
            
            # Place bets concurrently
            placement_tasks = []
            for placement in placements:
                task = self._place_single_bet(placement)
                placement_tasks.append(task)
            
            # Wait for all placements to complete
            results = await asyncio.gather(*placement_tasks, return_exceptions=True)
            
            # Process results
            successful_bets = []
            failed_placements = []
            
            for i, result in enumerate(results):
                placement = placements[i]
                
                if isinstance(result, Exception):
                    logger.error(f"Failed to place bet {placement.id}: {result}")
                    failed_placements.append(str(placement.id))
                elif result:
                    successful_bets.append(result)
                else:
                    failed_placements.append(str(placement.id))
            
            # Update opportunity status
            if len(successful_bets) == len(placements):
                opportunity.status = ArbitrageStatus.FILLED
                opportunity.completed_at = datetime.utcnow()
            elif len(successful_bets) > 0:
                opportunity.status = ArbitrageStatus.PARTIALLY_FILLED
            else:
                opportunity.status = ArbitrageStatus.FAILED
            
            # Clean up active placements
            if str(opportunity.id) in self._active_placements:
                del self._active_placements[str(opportunity.id)]
            
            success = len(successful_bets) == len(placements)
            
            logger.info(
                f"Bet placement completed for opportunity {opportunity.id}: "
                f"{len(successful_bets)}/{len(placements)} successful"
            )
            
            return success, successful_bets, failed_placements
            
        except Exception as e:
            logger.error(f"Failed to place arbitrage bets: {e}")
            opportunity.status = ArbitrageStatus.FAILED
            return False, [], []
    
    def _create_bet_placements(
        self, 
        opportunity: ArbitrageOpportunity, 
        stakes: Dict[str, Decimal]
    ) -> List[BetPlacement]:
        """Create bet placement requests."""
        placements = []
        
        for bet in opportunity.bets:
            if bet.bookmaker_id in stakes:
                placement = BetPlacement(
                    bookmaker_id=bet.bookmaker_id,
                    event_id=opportunity.event_id,
                    market_type=opportunity.market_type,
                    outcome=bet.outcome,
                    decimal_odds=bet.decimal_odds,
                    stake=stakes[bet.bookmaker_id],
                    correlation_id=str(opportunity.id),
                    priority=1  # High priority for arbitrage bets
                )
                placements.append(placement)
        
        return placements
    
    async def _place_single_bet(self, placement: BetPlacement) -> Optional[Bet]:
        """Place a single bet."""
        try:
            # Get connector for bookmaker
            connector = await self.connector_manager.get_connector(placement.bookmaker_id)
            if not connector:
                logger.error(f"No connector found for bookmaker {placement.bookmaker_id}")
                return None
            
            # Place bet
            async with connector:
                bet = await connector.place_bet(placement)
                
                if bet:
                    logger.info(
                        f"Successfully placed bet {bet.bookmaker_bet_id} "
                        f"for {placement.stake} at odds {placement.decimal_odds}"
                    )
                else:
                    logger.error(f"Failed to place bet with {placement.bookmaker_id}")
                
                return bet
                
        except Exception as e:
            logger.error(f"Error placing bet {placement.id}: {e}")
            return None
    
    async def cancel_arbitrage_bets(
        self, 
        opportunity: ArbitrageOpportunity,
        bet_ids: List[str]
    ) -> Tuple[bool, List[str]]:
        """Cancel bets for an arbitrage opportunity."""
        try:
            cancellation_tasks = []
            
            for bet_id in bet_ids:
                # Find which bookmaker this bet belongs to
                bookmaker_id = self._find_bookmaker_for_bet(opportunity, bet_id)
                if bookmaker_id:
                    task = self._cancel_single_bet(bookmaker_id, bet_id)
                    cancellation_tasks.append(task)
            
            # Wait for all cancellations to complete
            results = await asyncio.gather(*cancellation_tasks, return_exceptions=True)
            
            # Process results
            successful_cancellations = []
            failed_cancellations = []
            
            for i, result in enumerate(results):
                bet_id = bet_ids[i]
                
                if isinstance(result, Exception):
                    logger.error(f"Failed to cancel bet {bet_id}: {result}")
                    failed_cancellations.append(bet_id)
                elif result:
                    successful_cancellations.append(bet_id)
                else:
                    failed_cancellations.append(bet_id)
            
            success = len(failed_cancellations) == 0
            
            logger.info(
                f"Bet cancellation completed: "
                f"{len(successful_cancellations)}/{len(bet_ids)} successful"
            )
            
            return success, failed_cancellations
            
        except Exception as e:
            logger.error(f"Failed to cancel arbitrage bets: {e}")
            return False, bet_ids
    
    def _find_bookmaker_for_bet(
        self, 
        opportunity: ArbitrageOpportunity, 
        bet_id: str
    ) -> Optional[str]:
        """Find which bookmaker a bet belongs to."""
        for bet in opportunity.bets:
            if bet.bet_id == bet_id:
                return bet.bookmaker_id
        return None
    
    async def _cancel_single_bet(self, bookmaker_id: str, bet_id: str) -> bool:
        """Cancel a single bet."""
        try:
            connector = await self.connector_manager.get_connector(bookmaker_id)
            if not connector:
                logger.error(f"No connector found for bookmaker {bookmaker_id}")
                return False
            
            async with connector:
                success = await connector.cancel_bet(bet_id)
                
                if success:
                    logger.info(f"Successfully cancelled bet {bet_id}")
                else:
                    logger.warning(f"Failed to cancel bet {bet_id}")
                
                return success
                
        except Exception as e:
            logger.error(f"Error cancelling bet {bet_id}: {e}")
            return False
    
    async def monitor_bet_status(
        self, 
        opportunity: ArbitrageOpportunity,
        check_interval: float = 5.0
    ) -> Dict[str, BetStatus]:
        """Monitor status of placed bets."""
        try:
            bet_statuses = {}
            
            for bet in opportunity.bets:
                if bet.bet_id:
                    connector = await self.connector_manager.get_connector(bet.bookmaker_id)
                    if connector:
                        async with connector:
                            bet_info = await connector.get_bet_status(bet.bet_id)
                            if bet_info:
                                bet_statuses[bet.bet_id] = bet_info.status
                            else:
                                bet_statuses[bet.bet_id] = BetStatus.FAILED
                    else:
                        bet_statuses[bet.bet_id] = BetStatus.FAILED
            
            return bet_statuses
            
        except Exception as e:
            logger.error(f"Failed to monitor bet status: {e}")
            return {}
    
    async def handle_partial_fill(
        self, 
        opportunity: ArbitrageOpportunity,
        successful_bets: List[Bet]
    ) -> bool:
        """Handle partial fill scenario."""
        try:
            # Calculate exposure from successful bets
            total_exposure = sum(bet.stake for bet in successful_bets)
            
            # Check if we can still profit
            if total_exposure > 0:
                # Calculate potential profit from successful bets
                potential_profit = self._calculate_potential_profit(successful_bets)
                
                if potential_profit > 0:
                    logger.info(
                        f"Partial fill still profitable: {potential_profit} profit "
                        f"from {total_exposure} exposure"
                    )
                    return True
                else:
                    logger.warning("Partial fill not profitable - consider cancelling")
                    return False
            else:
                logger.warning("No successful bets in partial fill")
                return False
                
        except Exception as e:
            logger.error(f"Failed to handle partial fill: {e}")
            return False
    
    def _calculate_potential_profit(self, bets: List[Bet]) -> Decimal:
        """Calculate potential profit from successful bets."""
        try:
            if not bets:
                return Decimal("0")
            
            # Calculate total stake
            total_stake = sum(bet.stake for bet in bets)
            
            # Calculate payout (should be same for all bets)
            first_bet = bets[0]
            payout = first_bet.stake * first_bet.decimal_odds
            
            return payout - total_stake
            
        except Exception as e:
            logger.error(f"Failed to calculate potential profit: {e}")
            return Decimal("0")
    
    async def retry_failed_bets(
        self, 
        opportunity: ArbitrageOpportunity,
        max_retries: int = 3
    ) -> List[Bet]:
        """Retry failed bet placements."""
        try:
            retried_bets = []
            
            for bet in opportunity.bets:
                if bet.status == "failed" and bet.retry_count < max_retries:
                    # Create new placement
                    placement = BetPlacement(
                        bookmaker_id=bet.bookmaker_id,
                        event_id=opportunity.event_id,
                        market_type=opportunity.market_type,
                        outcome=bet.outcome,
                        decimal_odds=bet.decimal_odds,
                        stake=bet.stake,
                        correlation_id=str(opportunity.id)
                    )
                    
                    # Place bet
                    new_bet = await self._place_single_bet(placement)
                    if new_bet:
                        retried_bets.append(new_bet)
                        bet.retry_count += 1
                        bet.status = "retried"
            
            return retried_bets
            
        except Exception as e:
            logger.error(f"Failed to retry bets: {e}")
            return []
    
    def get_placement_status(self, opportunity_id: str) -> Dict[str, any]:
        """Get status of active placements."""
        if opportunity_id not in self._active_placements:
            return {"active": False}
        
        placements = self._active_placements[opportunity_id]
        
        return {
            "active": True,
            "total_placements": len(placements),
            "placements": [
                {
                    "id": str(placement.id),
                    "bookmaker_id": placement.bookmaker_id,
                    "stake": float(placement.stake),
                    "odds": float(placement.decimal_odds)
                }
                for placement in placements
            ]
        }
    
    def cleanup_expired_placements(self) -> int:
        """Clean up expired active placements."""
        now = datetime.utcnow()
        expired_opportunities = []
        
        for opportunity_id, placements in self._active_placements.items():
            # Check if any placement is older than timeout
            for placement in placements:
                if placement.timeout_at and placement.timeout_at < now:
                    expired_opportunities.append(opportunity_id)
                    break
        
        for opportunity_id in expired_opportunities:
            del self._active_placements[opportunity_id]
        
        if expired_opportunities:
            logger.info(f"Cleaned up {len(expired_opportunities)} expired placements")
        
        return len(expired_opportunities)
    
    def get_placement_stats(self) -> Dict[str, int]:
        """Get placement statistics."""
        total_placements = sum(len(placements) for placements in self._active_placements.values())
        
        return {
            "active_opportunities": len(self._active_placements),
            "total_active_placements": total_placements
        }
