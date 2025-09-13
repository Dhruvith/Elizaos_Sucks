"""Arbitrage detection engine."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from ..models.odds import BookmakerOdds, MarketType
from ..models.arbitrage import ArbitrageOpportunity, ArbitrageBet, ArbitrageStatus
from ..config.risk import load_risk_config

logger = logging.getLogger(__name__)


class ArbitrageDetector:
    """Detects arbitrage opportunities from odds data."""
    
    def __init__(self):
        """Initialize arbitrage detector."""
        self.risk_config = load_risk_config()
        self._detected_opportunities: Dict[str, ArbitrageOpportunity] = {}
    
    def detect_arbitrage_opportunities(
        self, 
        grouped_odds: Dict[str, Dict[str, List[BookmakerOdds]]]
    ) -> List[ArbitrageOpportunity]:
        """Detect arbitrage opportunities from grouped odds."""
        opportunities = []
        
        for event_key, markets in grouped_odds.items():
            for market_type, odds_list in markets.items():
                try:
                    # Skip if market is excluded
                    if market_type in self.risk_config.excluded_markets:
                        continue
                    
                    # Find arbitrage opportunities for this market
                    market_opportunities = self._detect_market_arbitrage(
                        event_key, market_type, odds_list
                    )
                    
                    opportunities.extend(market_opportunities)
                    
                except Exception as e:
                    logger.error(f"Failed to detect arbitrage for {event_key} - {market_type}: {e}")
        
        # Filter opportunities by risk criteria
        filtered_opportunities = self._filter_opportunities(opportunities)
        
        # Store detected opportunities
        for opportunity in filtered_opportunities:
            self._detected_opportunities[str(opportunity.id)] = opportunity
        
        logger.info(f"Detected {len(filtered_opportunities)} arbitrage opportunities")
        return filtered_opportunities
    
    def _detect_market_arbitrage(
        self, 
        event_key: str, 
        market_type: str, 
        odds_list: List[BookmakerOdds]
    ) -> List[ArbitrageOpportunity]:
        """Detect arbitrage opportunities for a specific market."""
        if len(odds_list) < 2:
            return []
        
        # Group odds by outcome
        outcome_odds = self._group_odds_by_outcome(odds_list)
        
        if len(outcome_odds) < 2:
            return []
        
        # Find best odds for each outcome
        best_odds = self._find_best_odds_per_outcome(outcome_odds)
        
        # Check if this creates an arbitrage opportunity
        opportunity = self._calculate_arbitrage_opportunity(
            event_key, market_type, best_odds
        )
        
        if opportunity and self._is_valid_opportunity(opportunity):
            return [opportunity]
        
        return []
    
    def _group_odds_by_outcome(
        self, 
        odds_list: List[BookmakerOdds]
    ) -> Dict[str, List[Tuple[BookmakerOdds, Decimal]]]:
        """Group odds by outcome across all bookmakers."""
        outcome_odds = {}
        
        for bookmaker_odds in odds_list:
            for odd in bookmaker_odds.odds:
                outcome = odd.outcome
                
                if outcome not in outcome_odds:
                    outcome_odds[outcome] = []
                
                outcome_odds[outcome].append((bookmaker_odds, odd.decimal_odds))
        
        return outcome_odds
    
    def _find_best_odds_per_outcome(
        self, 
        outcome_odds: Dict[str, List[Tuple[BookmakerOdds, Decimal]]]
    ) -> Dict[str, Tuple[BookmakerOdds, Decimal]]:
        """Find best odds for each outcome."""
        best_odds = {}
        
        for outcome, odds_pairs in outcome_odds.items():
            # Find the highest odds for this outcome
            best_pair = max(odds_pairs, key=lambda x: x[1])
            best_odds[outcome] = best_pair
        
        return best_odds
    
    def _calculate_arbitrage_opportunity(
        self, 
        event_key: str, 
        market_type: str, 
        best_odds: Dict[str, Tuple[BookmakerOdds, Decimal]]
    ) -> Optional[ArbitrageOpportunity]:
        """Calculate arbitrage opportunity from best odds."""
        if len(best_odds) < 2:
            return None
        
        # Calculate total implied probability
        total_prob = sum(Decimal("1") / odds for _, odds in best_odds.values())
        
        # Check if arbitrage exists (total probability < 1)
        if total_prob >= Decimal("1"):
            return None
        
        # Calculate profit margin
        profit_margin = Decimal("1") - total_prob
        
        # Check if profit margin meets minimum requirement
        if profit_margin < self.risk_config.min_profit_margin:
            return None
        
        # Calculate stakes for equal payout
        stakes = self._calculate_optimal_stakes(best_odds, total_prob)
        
        if not stakes:
            return None
        
        # Calculate guaranteed profit
        total_stake = sum(stakes.values())
        guaranteed_profit = self._calculate_guaranteed_profit(stakes, best_odds)
        
        # Check if absolute profit meets minimum requirement
        if guaranteed_profit < self.risk_config.min_absolute_profit:
            return None
        
        # Create arbitrage bets
        bets = self._create_arbitrage_bets(stakes, best_odds)
        
        # Calculate ROI
        roi = (guaranteed_profit / total_stake) * Decimal("100")
        
        # Create opportunity
        opportunity = ArbitrageOpportunity(
            event_id=uuid4(),  # Would need to map from event_key
            market_type=market_type,
            total_stake=total_stake,
            guaranteed_profit=guaranteed_profit,
            profit_margin=profit_margin * Decimal("100"),
            roi=roi,
            bets=bets,
            max_exposure=total_stake,
            risk_score=self._calculate_risk_score(bets),
            expires_at=datetime.utcnow() + timedelta(minutes=5)  # 5 minute expiry
        )
        
        return opportunity
    
    def _calculate_optimal_stakes(
        self, 
        best_odds: Dict[str, Tuple[BookmakerOdds, Decimal]], 
        total_prob: Decimal
    ) -> Dict[str, Decimal]:
        """Calculate optimal stakes for arbitrage."""
        stakes = {}
        
        # Use a fixed total stake for calculation
        total_stake = Decimal("1000")  # Would be configurable
        
        for outcome, (bookmaker_odds, odds) in best_odds.items():
            # Calculate stake for this outcome
            stake = total_stake * (Decimal("1") / odds) / total_prob
            stakes[outcome] = stake
        
        return stakes
    
    def _calculate_guaranteed_profit(
        self, 
        stakes: Dict[str, Decimal], 
        best_odds: Dict[str, Tuple[BookmakerOdds, Decimal]]
    ) -> Decimal:
        """Calculate guaranteed profit from arbitrage."""
        # Calculate payout for first outcome (all should be equal)
        first_outcome = list(stakes.keys())[0]
        first_stake = stakes[first_outcome]
        first_odds = best_odds[first_outcome][1]
        
        payout = first_stake * first_odds
        total_stake = sum(stakes.values())
        
        return payout - total_stake
    
    def _create_arbitrage_bets(
        self, 
        stakes: Dict[str, Decimal], 
        best_odds: Dict[str, Tuple[BookmakerOdds, Decimal]]
    ) -> List[ArbitrageBet]:
        """Create arbitrage bet objects."""
        bets = []
        
        for outcome, stake in stakes.items():
            bookmaker_odds, odds = best_odds[outcome]
            
            bet = ArbitrageBet(
                bookmaker_id=bookmaker_odds.bookmaker_id,
                outcome=outcome,
                decimal_odds=odds,
                stake=stake,
                potential_payout=stake * odds,
                potential_profit=stake * odds - stake
            )
            
            bets.append(bet)
        
        return bets
    
    def _calculate_risk_score(self, bets: List[ArbitrageBet]) -> Decimal:
        """Calculate risk score for arbitrage opportunity."""
        # Simple risk scoring based on number of bets and total stake
        num_bets = len(bets)
        total_stake = sum(bet.stake for bet in bets)
        
        # Higher number of bets = higher risk
        bet_risk = min(Decimal(num_bets) / Decimal("10"), Decimal("1"))
        
        # Higher total stake = higher risk
        stake_risk = min(total_stake / Decimal("10000"), Decimal("1"))
        
        # Average the risks
        risk_score = (bet_risk + stake_risk) / Decimal("2")
        
        return risk_score
    
    def _is_valid_opportunity(self, opportunity: ArbitrageOpportunity) -> bool:
        """Validate arbitrage opportunity against risk criteria."""
        # Check minimum profit margin
        if opportunity.profit_margin < self.risk_config.min_profit_margin * Decimal("100"):
            return False
        
        # Check minimum absolute profit
        if opportunity.guaranteed_profit < self.risk_config.min_absolute_profit:
            return False
        
        # Check maximum exposure
        if opportunity.total_stake > self.risk_config.max_total_exposure:
            return False
        
        # Check individual bet limits
        for bet in opportunity.bets:
            if bet.stake > self.risk_config.max_bet_per_bookmaker:
                return False
        
        # Check risk score
        if opportunity.risk_score > Decimal("0.8"):  # High risk threshold
            return False
        
        return True
    
    def _filter_opportunities(
        self, 
        opportunities: List[ArbitrageOpportunity]
    ) -> List[ArbitrageOpportunity]:
        """Filter opportunities based on risk criteria."""
        filtered = []
        
        for opportunity in opportunities:
            if self._is_valid_opportunity(opportunity):
                filtered.append(opportunity)
            else:
                logger.debug(f"Filtered out opportunity: {opportunity.id}")
        
        return filtered
    
    def get_opportunity(self, opportunity_id: str) -> Optional[ArbitrageOpportunity]:
        """Get opportunity by ID."""
        return self._detected_opportunities.get(opportunity_id)
    
    def get_all_opportunities(self) -> List[ArbitrageOpportunity]:
        """Get all detected opportunities."""
        return list(self._detected_opportunities.values())
    
    def remove_opportunity(self, opportunity_id: str) -> bool:
        """Remove opportunity from detected list."""
        if opportunity_id in self._detected_opportunities:
            del self._detected_opportunities[opportunity_id]
            return True
        return False
    
    def cleanup_expired_opportunities(self) -> int:
        """Remove expired opportunities."""
        now = datetime.utcnow()
        expired_ids = []
        
        for opportunity_id, opportunity in self._detected_opportunities.items():
            if opportunity.expires_at and opportunity.expires_at < now:
                expired_ids.append(opportunity_id)
        
        for opportunity_id in expired_ids:
            del self._detected_opportunities[opportunity_id]
        
        if expired_ids:
            logger.info(f"Cleaned up {len(expired_ids)} expired opportunities")
        
        return len(expired_ids)
    
    def get_detection_stats(self) -> Dict[str, int]:
        """Get detection statistics."""
        return {
            "total_opportunities": len(self._detected_opportunities),
            "active_opportunities": len([
                opp for opp in self._detected_opportunities.values()
                if opp.status == ArbitrageStatus.DETECTED
            ])
        }
