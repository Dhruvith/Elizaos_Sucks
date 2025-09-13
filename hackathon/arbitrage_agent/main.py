"""Main application entry point."""

import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config.settings import get_settings
from .database.connection import init_database, close_database
from .connectors.manager import get_connector_manager
from .engines.odds_aggregator import OddsAggregator
from .engines.arbitrage_detector import ArbitrageDetector
from .engines.stake_calculator import StakeCalculator
from .engines.bet_placer import BetPlacer
from .api.routes import router as api_router
from .monitoring.health import HealthChecker
from .monitoring.metrics import MetricsCollector

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("arbitrage_agent.log")
    ]
)

logger = logging.getLogger(__name__)

# Global instances
odds_aggregator: Optional[OddsAggregator] = None
arbitrage_detector: Optional[ArbitrageDetector] = None
stake_calculator: Optional[StakeCalculator] = None
bet_placer: Optional[BetPlacer] = None
health_checker: Optional[HealthChecker] = None
metrics_collector: Optional[MetricsCollector] = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    # Startup
    logger.info("Starting Arbitrage Agent...")
    
    try:
        # Initialize database
        await init_database()
        logger.info("Database initialized")
        
        # Initialize connectors
        connector_manager = get_connector_manager()
        await connector_manager.initialize()
        logger.info("Connectors initialized")
        
        # Initialize engines
        global odds_aggregator, arbitrage_detector, stake_calculator, bet_placer
        global health_checker, metrics_collector
        
        odds_aggregator = OddsAggregator()
        arbitrage_detector = ArbitrageDetector()
        stake_calculator = StakeCalculator()
        bet_placer = BetPlacer()
        health_checker = HealthChecker()
        metrics_collector = MetricsCollector()
        
        logger.info("Engines initialized")
        
        # Start background tasks
        asyncio.create_task(monitor_arbitrage_opportunities())
        asyncio.create_task(cleanup_expired_data())
        
        logger.info("Arbitrage Agent started successfully")
        
        yield
        
    except Exception as e:
        logger.error(f"Failed to start application: {e}")
        raise
    finally:
        # Shutdown
        logger.info("Shutting down Arbitrage Agent...")
        
        try:
            # Close connectors
            connector_manager = get_connector_manager()
            await connector_manager.close_all()
            
            # Close database
            await close_database()
            
            logger.info("Arbitrage Agent shut down successfully")
            
        except Exception as e:
            logger.error(f"Error during shutdown: {e}")


# Create FastAPI app
app = FastAPI(
    title="Arbitrage Betting Agent",
    description="Production-grade automated arbitrage betting system",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Arbitrage Betting Agent",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    if not health_checker:
        raise HTTPException(status_code=503, detail="Health checker not initialized")
    
    health_status = await health_checker.check_overall_health()
    
    if health_status["healthy"]:
        return JSONResponse(content=health_status, status_code=200)
    else:
        return JSONResponse(content=health_status, status_code=503)


async def monitor_arbitrage_opportunities():
    """Background task to monitor for arbitrage opportunities."""
    logger.info("Starting arbitrage monitoring...")
    
    while True:
        try:
            if not odds_aggregator or not arbitrage_detector:
                await asyncio.sleep(10)
                continue
            
            # Get live odds
            odds_by_bookmaker = await odds_aggregator.get_live_odds()
            
            if odds_by_bookmaker:
                # Group odds by event and market
                grouped_odds = odds_aggregator.group_odds_by_event_market(odds_by_bookmaker)
                
                # Detect arbitrage opportunities
                opportunities = arbitrage_detector.detect_arbitrage_opportunities(grouped_odds)
                
                # Process opportunities
                for opportunity in opportunities:
                    await process_arbitrage_opportunity(opportunity)
            
            # Clean up expired opportunities
            arbitrage_detector.cleanup_expired_opportunities()
            
            # Wait before next check
            settings = get_settings()
            await asyncio.sleep(settings.arb_detection_interval)
            
        except Exception as e:
            logger.error(f"Error in arbitrage monitoring: {e}")
            await asyncio.sleep(10)


async def process_arbitrage_opportunity(opportunity):
    """Process a detected arbitrage opportunity."""
    try:
        logger.info(f"Processing arbitrage opportunity: {opportunity.id}")
        
        if not stake_calculator or not bet_placer:
            return
        
        # Get account balances
        connector_manager = get_connector_manager()
        balances = await connector_manager.get_account_balances()
        
        # Calculate optimal stakes
        stakes = stake_calculator.calculate_optimal_stakes(opportunity, balances)
        
        if not stakes:
            logger.warning(f"No valid stakes calculated for opportunity {opportunity.id}")
            return
        
        # Place bets
        success, bets, failed = await bet_placer.place_arbitrage_bets(opportunity, stakes)
        
        if success:
            logger.info(f"Successfully placed all bets for opportunity {opportunity.id}")
        else:
            logger.warning(f"Failed to place some bets for opportunity {opportunity.id}")
            
            # Handle partial fill
            if bets:
                await bet_placer.handle_partial_fill(opportunity, bets)
        
    except Exception as e:
        logger.error(f"Error processing arbitrage opportunity {opportunity.id}: {e}")


async def cleanup_expired_data():
    """Background task to clean up expired data."""
    logger.info("Starting cleanup task...")
    
    while True:
        try:
            # Clean up expired opportunities
            if arbitrage_detector:
                arbitrage_detector.cleanup_expired_opportunities()
            
            # Clean up expired placements
            if bet_placer:
                bet_placer.cleanup_expired_placements()
            
            # Wait before next cleanup
            await asyncio.sleep(300)  # 5 minutes
            
        except Exception as e:
            logger.error(f"Error in cleanup task: {e}")
            await asyncio.sleep(60)


def signal_handler(signum, frame):
    """Handle shutdown signals."""
    logger.info(f"Received signal {signum}, shutting down...")
    sys.exit(0)


# Register signal handlers
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


def main():
    """Main entry point."""
    settings = get_settings()
    
    uvicorn.run(
        "arbitrage_agent.main:app",
        host=settings.api_host,
        port=settings.api_port,
        workers=settings.api_workers,
        log_level=settings.log_level.lower(),
        reload=settings.debug
    )


if __name__ == "__main__":
    main()
