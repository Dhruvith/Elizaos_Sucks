"""Stake calculation engine for arbitrage betting."""

import logging
from decimal import Decimal, ROUND_DOWN
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from ..models.arbitrage import ArbitrageOpportunity, ArbitrageBet
from ..models.account import AccountBalance
from ..config.risk import load_risk_config

logger = logging.getLogger(__name__)


class StakeCalculator:
    """Calculates optimal stakes for arbitrage opportunities."""
    
    def __init__(self):
        """Initialize stake calculator."""
        self.risk_config = load_risk_config()
    
    def calculate_optimal_stakes(
        self, 
        opportunity: ArbitrageOpportunity,
        account_balances: Dict[str, AccountBalance]
    ) -> Optional[Dict[str, Decimal]]:
        """Calculate optimal stakes for an arbitrage opportunity."""
        try:
            # Check if we have sufficient balances
            if not self._check_sufficient_balances(opportunity, account_balances):
                logger.warning(f"Insufficient balances for opportunity {opportunity.id}")
                return None
            
            # Calculate maximum possible stake
            max_stake = self._calculate_max_stake(opportunity, account_balances)
            
            if max_stake <= 0:
                logger.warning(f"No stake possible for opportunity {opportunity.id}")
                return None
            
            # Calculate stakes for equal payout
            stakes = self._calculate_equal_payout_stakes(opportunity, max_stake)
            
            # Apply rounding and limits
            stakes = self._apply_stake_limits(stakes, opportunity, account_balances)
            
            # Validate final stakes
            if not self._validate_stakes(stakes, opportunity, account_balances):
                logger.warning(f"Invalid stakes for opportunity {opportunity.id}")
                return None
            
            return stakes
            
        except Exception as e:
            logger.error(f"Failed to calculate stakes for opportunity {opportunity.id}: {e}")
            return None
    
    def _check_sufficient_balances(
        self, 
        opportunity: ArbitrageOpportunity, 
        account_balances: Dict[str, AccountBalance]
    ) -> bool:
        """Check if we have sufficient balances for all bets."""
        for bet in opportunity.bets:
            bookmaker_id = bet.bookmaker_id
            
            if bookmaker_id not in account_balances:
                logger.warning(f"No balance info for bookmaker {bookmaker_id}")
                return False
            
            balance = account_balances[bookmaker_id]
            
            # Check if balance is sufficient (with buffer)
            required_balance = bet.stake * (1 + self.risk_config.account_balance_buffer)
            
            if balance.available_balance < required_balance:
                logger.warning(
                    f"Insufficient balance for {bookmaker_id}: "
                    f"required {required_balance}, available {balance.available_balance}"
                )
                return False
        
        return True
    
    def _calculate_max_stake(
        self, 
        opportunity: ArbitrageOpportunity, 
        account_balances: Dict[str, AccountBalance]
    ) -> Decimal:
        """Calculate maximum possible stake based on available balances."""
        max_stakes = []
        
        for bet in opportunity.bets:
            bookmaker_id = bet.bookmaker_id
            balance = account_balances[bookmaker_id]
            
            # Calculate max stake for this bookmaker
            # Use the ratio of this bet's stake to total stake
            bet_ratio = bet.stake / opportunity.total_stake
            
            # Available balance with buffer
            available = balance.available_balance / (1 + self.risk_config.account_balance_buffer)
            
            # Max stake for this bookmaker
            max_bet_stake = available / bet_ratio
            
            # Apply bookmaker limits
            if balance.max_bet:
                max_bet_stake = min(max_bet_stake, balance.max_bet)
            
            if balance.daily_limit:
                remaining_daily = balance.daily_limit - balance.daily_volume
                max_bet_stake = min(max_bet_stake, remaining_daily)
            
            # Apply global limits
            max_bet_stake = min(max_bet_stake, self.risk_config.max_bet_per_bookmaker)
            
            max_stakes.append(max_bet_stake)
        
        # Return the minimum (bottleneck)
        return min(max_stakes) if max_stakes else Decimal("0")
    
    def _calculate_equal_payout_stakes(
        self, 
        opportunity: ArbitrageOpportunity, 
        total_stake: Decimal
    ) -> Dict[str, Decimal]:
        """Calculate stakes that result in equal payouts."""
        stakes = {}
        
        # Calculate total implied probability
        total_prob = sum(Decimal("1") / bet.decimal_odds for bet in opportunity.bets)
        
        for bet in opportunity.bets:
            # Calculate stake for equal payout
            stake = total_stake * (Decimal("1") / bet.decimal_odds) / total_prob
            stakes[bet.bookmaker_id] = stake
        
        return stakes
    
    def _apply_stake_limits(
        self, 
        stakes: Dict[str, Decimal], 
        opportunity: ArbitrageOpportunity,
        account_balances: Dict[str, AccountBalance]
    ) -> Dict[str, Decimal]:
        """Apply rounding and limits to stakes."""
        adjusted_stakes = {}
        
        for bookmaker_id, stake in stakes.items():
            balance = account_balances[bookmaker_id]
            
            # Apply minimum bet limit
            min_bet = balance.min_bet or self.risk_config.min_bet_per_bookmaker
            if stake < min_bet:
                stake = min_bet
            
            # Apply maximum bet limit
            max_bet = balance.max_bet or self.risk_config.max_bet_per_bookmaker
            if stake > max_bet:
                stake = max_bet
            
            # Round down to avoid over-betting
            stake = stake.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
            
            adjusted_stakes[bookmaker_id] = stake
        
        return adjusted_stakes
    
    def _validate_stakes(
        self, 
        stakes: Dict[str, Decimal], 
        opportunity: ArbitrageOpportunity,
        account_balances: Dict[str, AccountBalance]
    ) -> bool:
        """Validate calculated stakes."""
        try:
            # Check all bookmakers have stakes
            if len(stakes) != len(opportunity.bets):
                return False
            
            # Check stakes are positive
            for stake in stakes.values():
                if stake <= 0:
                    return False
            
            # Check balance sufficiency
            for bookmaker_id, stake in stakes.items():
                balance = account_balances[bookmaker_id]
                if balance.available_balance < stake:
                    return False
            
            # Check total exposure
            total_stake = sum(stakes.values())
            if total_stake > self.risk_config.max_total_exposure:
                return False
            
            # Verify arbitrage still exists with adjusted stakes
            if not self._verify_arbitrage_with_stakes(stakes, opportunity):
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to validate stakes: {e}")
            return False
    
    def _verify_arbitrage_with_stakes(
        self, 
        stakes: Dict[str, Decimal], 
        opportunity: ArbitrageOpportunity
    ) -> bool:
        """Verify arbitrage still exists with adjusted stakes."""
        try:
            # Calculate payouts for each outcome
            payouts = []
            
            for bet in opportunity.bets:
                if bet.bookmaker_id in stakes:
                    payout = stakes[bet.bookmaker_id] * bet.decimal_odds
                    payouts.append(payout)
            
            if not payouts:
                return False
            
            # All payouts should be equal (within small tolerance)
            first_payout = payouts[0]
            tolerance = Decimal("0.01")  # 1 cent tolerance
            
            for payout in payouts[1:]:
                if abs(payout - first_payout) > tolerance:
                    return False
            
            # Calculate total stake and profit
            total_stake = sum(stakes.values())
            guaranteed_profit = first_payout - total_stake
            
            # Check if still profitable
            return guaranteed_profit > 0
            
        except Exception as e:
            logger.error(f"Failed to verify arbitrage: {e}")
            return False
    
    def calculate_profit_margin(self, stakes: Dict[str, Decimal], opportunity: ArbitrageOpportunity) -> Decimal:
        """Calculate profit margin for given stakes."""
        try:
            # Calculate total stake
            total_stake = sum(stakes.values())
            
            if total_stake <= 0:
                return Decimal("0")
            
            # Calculate payout (should be same for all outcomes)
            first_bet = opportunity.bets[0]
            if first_bet.bookmaker_id in stakes:
                payout = stakes[first_bet.bookmaker_id] * first_bet.decimal_odds
                profit = payout - total_stake
                margin = (profit / total_stake) * Decimal("100")
                return margin
            
            return Decimal("0")
            
        except Exception as e:
            logger.error(f"Failed to calculate profit margin: {e}")
            return Decimal("0")
    
    def calculate_roi(self, stakes: Dict[str, Decimal], opportunity: ArbitrageOpportunity) -> Decimal:
        """Calculate return on investment for given stakes."""
        try:
            total_stake = sum(stakes.values())
            
            if total_stake <= 0:
                return Decimal("0")
            
            # Calculate guaranteed profit
            first_bet = opportunity.bets[0]
            if first_bet.bookmaker_id in stakes:
                payout = stakes[first_bet.bookmaker_id] * first_bet.decimal_odds
                profit = payout - total_stake
                roi = (profit / total_stake) * Decimal("100")
                return roi
            
            return Decimal("0")
            
        except Exception as e:
            logger.error(f"Failed to calculate ROI: {e}")
            return Decimal("0")
    
    def optimize_stakes_for_profit(
        self, 
        opportunity: ArbitrageOpportunity,
        account_balances: Dict[str, AccountBalance],
        target_profit: Optional[Decimal] = None
    ) -> Optional[Dict[str, Decimal]]:
        """Optimize stakes to achieve target profit."""
        try:
            # Calculate base stakes
            base_stakes = self.calculate_optimal_stakes(opportunity, account_balances)
            
            if not base_stakes:
                return None
            
            if target_profit is None:
                return base_stakes
            
            # Calculate current profit
            current_profit = self.calculate_guaranteed_profit(base_stakes, opportunity)
            
            if current_profit >= target_profit:
                return base_stakes
            
            # Scale up stakes to achieve target profit
            scale_factor = target_profit / current_profit
            
            scaled_stakes = {}
            for bookmaker_id, stake in base_stakes.items():
                scaled_stake = stake * scale_factor
                
                # Apply limits
                balance = account_balances[bookmaker_id]
                max_bet = balance.max_bet or self.risk_config.max_bet_per_bookmaker
                scaled_stake = min(scaled_stake, max_bet)
                
                scaled_stakes[bookmaker_id] = scaled_stake.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
            
            # Validate scaled stakes
            if self._validate_stakes(scaled_stakes, opportunity, account_balances):
                return scaled_stakes
            else:
                return base_stakes
                
        except Exception as e:
            logger.error(f"Failed to optimize stakes: {e}")
            return None
    
    def calculate_guaranteed_profit(
        self, 
        stakes: Dict[str, Decimal], 
        opportunity: ArbitrageOpportunity
    ) -> Decimal:
        """Calculate guaranteed profit for given stakes."""
        try:
            total_stake = sum(stakes.values())
            
            # Calculate payout (same for all outcomes)
            first_bet = opportunity.bets[0]
            if first_bet.bookmaker_id in stakes:
                payout = stakes[first_bet.bookmaker_id] * first_bet.decimal_odds
                return payout - total_stake
            
            return Decimal("0")
            
        except Exception as e:
            logger.error(f"Failed to calculate guaranteed profit: {e}")
            return Decimal("0")
    
    def get_stake_recommendations(
        self, 
        opportunity: ArbitrageOpportunity,
        account_balances: Dict[str, AccountBalance]
    ) -> Dict[str, any]:
        """Get stake calculation recommendations and analysis."""
        try:
            stakes = self.calculate_optimal_stakes(opportunity, account_balances)
            
            if not stakes:
                return {
                    "feasible": False,
                    "reason": "Insufficient balances or invalid opportunity"
                }
            
            profit_margin = self.calculate_profit_margin(stakes, opportunity)
            roi = self.calculate_roi(stakes, opportunity)
            guaranteed_profit = self.calculate_guaranteed_profit(stakes, opportunity)
            total_stake = sum(stakes.values())
            
            return {
                "feasible": True,
                "stakes": stakes,
                "total_stake": total_stake,
                "guaranteed_profit": guaranteed_profit,
                "profit_margin": profit_margin,
                "roi": roi,
                "recommendation": self._get_recommendation(profit_margin, roi)
            }
            
        except Exception as e:
            logger.error(f"Failed to get stake recommendations: {e}")
            return {
                "feasible": False,
                "reason": f"Calculation error: {e}"
            }
    
    def _get_recommendation(self, profit_margin: Decimal, roi: Decimal) -> str:
        """Get recommendation based on profit metrics."""
        if profit_margin < Decimal("1"):
            return "Low profit margin - consider skipping"
        elif profit_margin < Decimal("2"):
            return "Moderate profit - proceed with caution"
        elif profit_margin < Decimal("5"):
            return "Good profit opportunity - recommended"
        else:
            return "Excellent profit opportunity - highly recommended"
