"""API routes for the arbitrage agent."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from pydantic import BaseModel

from ..engines.odds_aggregator import OddsAggregator
from ..engines.arbitrage_detector import ArbitrageDetector
from ..engines.stake_calculator import StakeCalculator
from ..engines.bet_placer import BetPlacer
from ..connectors.manager import get_connector_manager
from ..models.arbitrage import ArbitrageOpportunity, ArbitrageStatus
from ..models.bet import Bet, BetStatus
from ..models.account import AccountBalance

logger = logging.getLogger(__name__)

router = APIRouter()

# Global instances (will be injected)
odds_aggregator: Optional[OddsAggregator] = None
arbitrage_detector: Optional[ArbitrageDetector] = None
stake_calculator: Optional[StakeCalculator] = None
bet_placer: Optional[BetPlacer] = None


# Pydantic models for API responses
class HealthResponse(BaseModel):
    healthy: bool
    timestamp: datetime
    components: Dict[str, bool]
    uptime: float


class OddsResponse(BaseModel):
    bookmaker_id: str
    event_name: str
    market_type: str
    outcomes: List[Dict[str, Any]]
    timestamp: datetime


class ArbitrageOpportunityResponse(BaseModel):
    id: str
    event_name: str
    market_type: str
    total_stake: Decimal
    guaranteed_profit: Decimal
    profit_margin: Decimal
    roi: Decimal
    status: str
    detected_at: datetime
    expires_at: Optional[datetime]


class BetResponse(BaseModel):
    id: str
    bookmaker_id: str
    bookmaker_bet_id: str
    event_name: str
    outcome: str
    decimal_odds: Decimal
    stake: Decimal
    potential_payout: Decimal
    status: str
    placed_at: datetime


class AccountBalanceResponse(BaseModel):
    bookmaker_id: str
    available_balance: Decimal
    total_balance: Decimal
    currency: str
    last_updated: datetime


class MetricsResponse(BaseModel):
    total_opportunities: int
    active_opportunities: int
    total_bets_placed: int
    successful_bets: int
    total_profit: Decimal
    success_rate: float


# Dependency injection
def get_odds_aggregator() -> OddsAggregator:
    """Get odds aggregator instance."""
    global odds_aggregator
    if not odds_aggregator:
        odds_aggregator = OddsAggregator()
    return odds_aggregator


def get_arbitrage_detector() -> ArbitrageDetector:
    """Get arbitrage detector instance."""
    global arbitrage_detector
    if not arbitrage_detector:
        arbitrage_detector = ArbitrageDetector()
    return arbitrage_detector


def get_stake_calculator() -> StakeCalculator:
    """Get stake calculator instance."""
    global stake_calculator
    if not stake_calculator:
        stake_calculator = StakeCalculator()
    return stake_calculator


def get_bet_placer() -> BetPlacer:
    """Get bet placer instance."""
    global bet_placer
    if not bet_placer:
        bet_placer = BetPlacer()
    return bet_placer


# Health endpoints
@router.get("/health", response_model=HealthResponse)
async def get_health():
    """Get system health status."""
    try:
        connector_manager = get_connector_manager()
        health_status = await connector_manager.health_check()
        
        # Check if all components are healthy
        all_healthy = all(health_status.values())
        
        return HealthResponse(
            healthy=all_healthy,
            timestamp=datetime.utcnow(),
            components=health_status,
            uptime=0.0  # Would calculate actual uptime
        )
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail="Health check failed")


# Odds endpoints
@router.get("/odds", response_model=List[OddsResponse])
async def get_odds(
    sports: Optional[List[str]] = Query(None, description="Filter by sports"),
    market_types: Optional[List[str]] = Query(None, description="Filter by market types"),
    aggregator: OddsAggregator = Depends(get_odds_aggregator)
):
    """Get current odds from all bookmakers."""
    try:
        odds_by_bookmaker = await aggregator.get_live_odds(sports, market_types)
        
        responses = []
        for bookmaker_id, odds_list in odds_by_bookmaker.items():
            for odds in odds_list:
                response = OddsResponse(
                    bookmaker_id=bookmaker_id,
                    event_name=odds.event.name,
                    market_type=odds.market.market_type,
                    outcomes=[
                        {
                            "outcome": odd.outcome,
                            "decimal_odds": float(odd.decimal_odds),
                            "implied_probability": float(odd.implied_probability)
                        }
                        for odd in odds.odds
                    ],
                    timestamp=odds.timestamp
                )
                responses.append(response)
        
        return responses
        
    except Exception as e:
        logger.error(f"Failed to get odds: {e}")
        raise HTTPException(status_code=500, detail="Failed to get odds")


# Arbitrage endpoints
@router.get("/opportunities", response_model=List[ArbitrageOpportunityResponse])
async def get_opportunities(
    status: Optional[str] = Query(None, description="Filter by status"),
    detector: ArbitrageDetector = Depends(get_arbitrage_detector)
):
    """Get current arbitrage opportunities."""
    try:
        opportunities = detector.get_all_opportunities()
        
        if status:
            opportunities = [opp for opp in opportunities if opp.status.value == status]
        
        responses = []
        for opportunity in opportunities:
            response = ArbitrageOpportunityResponse(
                id=str(opportunity.id),
                event_name="Event Name",  # Would get from event
                market_type=opportunity.market_type,
                total_stake=opportunity.total_stake,
                guaranteed_profit=opportunity.guaranteed_profit,
                profit_margin=opportunity.profit_margin,
                roi=opportunity.roi,
                status=opportunity.status.value,
                detected_at=opportunity.detected_at,
                expires_at=opportunity.expires_at
            )
            responses.append(response)
        
        return responses
        
    except Exception as e:
        logger.error(f"Failed to get opportunities: {e}")
        raise HTTPException(status_code=500, detail="Failed to get opportunities")


@router.get("/opportunities/{opportunity_id}", response_model=ArbitrageOpportunityResponse)
async def get_opportunity(
    opportunity_id: str,
    detector: ArbitrageDetector = Depends(get_arbitrage_detector)
):
    """Get specific arbitrage opportunity."""
    try:
        opportunity = detector.get_opportunity(opportunity_id)
        
        if not opportunity:
            raise HTTPException(status_code=404, detail="Opportunity not found")
        
        response = ArbitrageOpportunityResponse(
            id=str(opportunity.id),
            event_name="Event Name",  # Would get from event
            market_type=opportunity.market_type,
            total_stake=opportunity.total_stake,
            guaranteed_profit=opportunity.guaranteed_profit,
            profit_margin=opportunity.profit_margin,
            roi=opportunity.roi,
            status=opportunity.status.value,
            detected_at=opportunity.detected_at,
            expires_at=opportunity.expires_at
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get opportunity {opportunity_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get opportunity")


@router.post("/opportunities/{opportunity_id}/execute")
async def execute_opportunity(
    opportunity_id: str,
    background_tasks: BackgroundTasks,
    detector: ArbitrageDetector = Depends(get_arbitrage_detector),
    calculator: StakeCalculator = Depends(get_stake_calculator),
    placer: BetPlacer = Depends(get_bet_placer)
):
    """Execute an arbitrage opportunity."""
    try:
        opportunity = detector.get_opportunity(opportunity_id)
        
        if not opportunity:
            raise HTTPException(status_code=404, detail="Opportunity not found")
        
        if opportunity.status != ArbitrageStatus.DETECTED:
            raise HTTPException(status_code=400, detail="Opportunity not in detected status")
        
        # Get account balances
        connector_manager = get_connector_manager()
        balances = await connector_manager.get_account_balances()
        
        # Calculate stakes
        stakes = calculator.calculate_optimal_stakes(opportunity, balances)
        
        if not stakes:
            raise HTTPException(status_code=400, detail="Cannot calculate valid stakes")
        
        # Place bets in background
        background_tasks.add_task(
            placer.place_arbitrage_bets,
            opportunity,
            stakes
        )
        
        return {"message": "Opportunity execution started", "opportunity_id": opportunity_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to execute opportunity {opportunity_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to execute opportunity")


# Betting endpoints
@router.get("/bets", response_model=List[BetResponse])
async def get_bets(
    status: Optional[str] = Query(None, description="Filter by status"),
    bookmaker_id: Optional[str] = Query(None, description="Filter by bookmaker")
):
    """Get betting history."""
    try:
        # This would query the database for actual bets
        # For now, return empty list
        return []
        
    except Exception as e:
        logger.error(f"Failed to get bets: {e}")
        raise HTTPException(status_code=500, detail="Failed to get bets")


@router.get("/bets/{bet_id}", response_model=BetResponse)
async def get_bet(bet_id: str):
    """Get specific bet details."""
    try:
        # This would query the database for the specific bet
        raise HTTPException(status_code=404, detail="Bet not found")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get bet {bet_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get bet")


# Account endpoints
@router.get("/accounts/balances", response_model=List[AccountBalanceResponse])
async def get_account_balances():
    """Get account balances from all bookmakers."""
    try:
        connector_manager = get_connector_manager()
        balances = await connector_manager.get_account_balances()
        
        responses = []
        for bookmaker_id, balance in balances.items():
            if balance:
                response = AccountBalanceResponse(
                    bookmaker_id=bookmaker_id,
                    available_balance=balance.available_balance,
                    total_balance=balance.total_balance,
                    currency=balance.currency,
                    last_updated=balance.last_updated
                )
                responses.append(response)
        
        return responses
        
    except Exception as e:
        logger.error(f"Failed to get account balances: {e}")
        raise HTTPException(status_code=500, detail="Failed to get account balances")


# Metrics endpoints
@router.get("/metrics", response_model=MetricsResponse)
async def get_metrics():
    """Get system metrics."""
    try:
        # This would calculate actual metrics from the database
        return MetricsResponse(
            total_opportunities=0,
            active_opportunities=0,
            total_bets_placed=0,
            successful_bets=0,
            total_profit=Decimal("0"),
            success_rate=0.0
        )
        
    except Exception as e:
        logger.error(f"Failed to get metrics: {e}")
        raise HTTPException(status_code=500, detail="Failed to get metrics")


# Configuration endpoints
@router.get("/config/risk")
async def get_risk_config():
    """Get current risk configuration."""
    try:
        from ..config.risk import load_risk_config
        config = load_risk_config()
        return config.dict()
        
    except Exception as e:
        logger.error(f"Failed to get risk config: {e}")
        raise HTTPException(status_code=500, detail="Failed to get risk config")


@router.post("/config/risk")
async def update_risk_config(config_data: Dict[str, Any]):
    """Update risk configuration."""
    try:
        from ..config.risk import get_risk_config_manager
        manager = get_risk_config_manager()
        manager.update_config(**config_data)
        
        return {"message": "Risk configuration updated successfully"}
        
    except Exception as e:
        logger.error(f"Failed to update risk config: {e}")
        raise HTTPException(status_code=500, detail="Failed to update risk config")


# Control endpoints
@router.post("/control/start")
async def start_agent():
    """Start the arbitrage agent."""
    try:
        # This would start the background monitoring tasks
        return {"message": "Arbitrage agent started"}
        
    except Exception as e:
        logger.error(f"Failed to start agent: {e}")
        raise HTTPException(status_code=500, detail="Failed to start agent")


@router.post("/control/stop")
async def stop_agent():
    """Stop the arbitrage agent."""
    try:
        # This would stop the background monitoring tasks
        return {"message": "Arbitrage agent stopped"}
        
    except Exception as e:
        logger.error(f"Failed to stop agent: {e}")
        raise HTTPException(status_code=500, detail="Failed to stop agent")


@router.post("/control/refresh-odds")
async def refresh_odds(
    background_tasks: BackgroundTasks,
    aggregator: OddsAggregator = Depends(get_odds_aggregator)
):
    """Manually refresh odds from all bookmakers."""
    try:
        # This would trigger a manual odds refresh
        background_tasks.add_task(aggregator.get_live_odds)
        return {"message": "Odds refresh started"}
        
    except Exception as e:
        logger.error(f"Failed to refresh odds: {e}")
        raise HTTPException(status_code=500, detail="Failed to refresh odds")
