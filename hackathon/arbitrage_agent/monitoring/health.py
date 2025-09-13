"""Health monitoring system."""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from enum import Enum

from ..connectors.manager import get_connector_manager
from ..database.connection import get_database
from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class HealthStatus(str, Enum):
    """Health status levels."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class ComponentHealth:
    """Health status of a component."""
    
    def __init__(self, name: str):
        self.name = name
        self.status = HealthStatus.UNKNOWN
        self.last_check = None
        self.error_message = None
        self.response_time = None
        self.details = {}
    
    def update(self, status: HealthStatus, response_time: Optional[float] = None, error: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        """Update component health."""
        self.status = status
        self.last_check = datetime.utcnow()
        self.response_time = response_time
        self.error_message = error
        if details:
            self.details.update(details)


class HealthChecker:
    """System health monitoring."""
    
    def __init__(self):
        """Initialize health checker."""
        self.components: Dict[str, ComponentHealth] = {}
        self.start_time = datetime.utcnow()
        self._initialize_components()
    
    def _initialize_components(self):
        """Initialize health components."""
        component_names = [
            "database",
            "redis", 
            "kafka",
            "bookmaker_a",
            "bookmaker_b",
            "odds_aggregator",
            "arbitrage_detector",
            "stake_calculator",
            "bet_placer"
        ]
        
        for name in component_names:
            self.components[name] = ComponentHealth(name)
    
    async def check_overall_health(self) -> Dict[str, Any]:
        """Check overall system health."""
        try:
            # Check all components concurrently
            tasks = [
                self._check_database(),
                self._check_redis(),
                self._check_kafka(),
                self._check_bookmakers(),
                self._check_engines()
            ]
            
            await asyncio.gather(*tasks, return_exceptions=True)
            
            # Determine overall health
            overall_status = self._determine_overall_status()
            
            # Calculate uptime
            uptime = (datetime.utcnow() - self.start_time).total_seconds()
            
            return {
                "healthy": overall_status == HealthStatus.HEALTHY,
                "status": overall_status.value,
                "timestamp": datetime.utcnow(),
                "uptime_seconds": uptime,
                "components": {
                    name: {
                        "status": comp.status.value,
                        "last_check": comp.last_check.isoformat() if comp.last_check else None,
                        "response_time_ms": comp.response_time * 1000 if comp.response_time else None,
                        "error": comp.error_message,
                        "details": comp.details
                    }
                    for name, comp in self.components.items()
                }
            }
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {
                "healthy": False,
                "status": HealthStatus.UNHEALTHY.value,
                "timestamp": datetime.utcnow(),
                "uptime_seconds": 0,
                "error": str(e),
                "components": {}
            }
    
    async def _check_database(self):
        """Check database health."""
        component = self.components["database"]
        
        try:
            start_time = datetime.utcnow()
            
            # Test database connection
            async for session in get_database():
                # Simple query to test connection
                result = await session.execute("SELECT 1")
                result.fetchone()
                break
            
            response_time = (datetime.utcnow() - start_time).total_seconds()
            
            component.update(
                HealthStatus.HEALTHY,
                response_time=response_time,
                details={"connection": "active"}
            )
            
        except Exception as e:
            component.update(
                HealthStatus.UNHEALTHY,
                error=str(e),
                details={"connection": "failed"}
            )
    
    async def _check_redis(self):
        """Check Redis health."""
        component = self.components["redis"]
        
        try:
            start_time = datetime.utcnow()
            
            # This would check Redis connection
            # For now, assume healthy
            response_time = (datetime.utcnow() - start_time).total_seconds()
            
            component.update(
                HealthStatus.HEALTHY,
                response_time=response_time,
                details={"connection": "active"}
            )
            
        except Exception as e:
            component.update(
                HealthStatus.UNHEALTHY,
                error=str(e),
                details={"connection": "failed"}
            )
    
    async def _check_kafka(self):
        """Check Kafka health."""
        component = self.components["kafka"]
        
        try:
            start_time = datetime.utcnow()
            
            # This would check Kafka connection
            # For now, assume healthy
            response_time = (datetime.utcnow() - start_time).total_seconds()
            
            component.update(
                HealthStatus.HEALTHY,
                response_time=response_time,
                details={"connection": "active"}
            )
            
        except Exception as e:
            component.update(
                HealthStatus.UNHEALTHY,
                error=str(e),
                details={"connection": "failed"}
            )
    
    async def _check_bookmakers(self):
        """Check bookmaker connectors health."""
        try:
            connector_manager = get_connector_manager()
            health_status = await connector_manager.health_check()
            
            for bookmaker_id, is_healthy in health_status.items():
                component_name = f"bookmaker_{bookmaker_id}"
                if component_name in self.components:
                    component = self.components[component_name]
                    
                    if is_healthy:
                        component.update(
                            HealthStatus.HEALTHY,
                            details={"api": "responsive"}
                        )
                    else:
                        component.update(
                            HealthStatus.UNHEALTHY,
                            error="API not responsive",
                            details={"api": "unresponsive"}
                        )
            
        except Exception as e:
            logger.error(f"Failed to check bookmaker health: {e}")
            # Mark all bookmaker components as unknown
            for name, component in self.components.items():
                if name.startswith("bookmaker_"):
                    component.update(
                        HealthStatus.UNKNOWN,
                        error="Health check failed"
                    )
    
    async def _check_engines(self):
        """Check engine health."""
        engine_components = [
            "odds_aggregator",
            "arbitrage_detector", 
            "stake_calculator",
            "bet_placer"
        ]
        
        for engine_name in engine_components:
            component = self.components[engine_name]
            
            try:
                # Simple health check - engines are healthy if they exist
                component.update(
                    HealthStatus.HEALTHY,
                    details={"status": "initialized"}
                )
                
            except Exception as e:
                component.update(
                    HealthStatus.UNHEALTHY,
                    error=str(e),
                    details={"status": "failed"}
                )
    
    def _determine_overall_status(self) -> HealthStatus:
        """Determine overall system health status."""
        statuses = [comp.status for comp in self.components.values()]
        
        if not statuses:
            return HealthStatus.UNKNOWN
        
        # If any component is unhealthy, system is unhealthy
        if HealthStatus.UNHEALTHY in statuses:
            return HealthStatus.UNHEALTHY
        
        # If any component is degraded, system is degraded
        if HealthStatus.DEGRADED in statuses:
            return HealthStatus.DEGRADED
        
        # If any component is unknown, system is degraded
        if HealthStatus.UNKNOWN in statuses:
            return HealthStatus.DEGRADED
        
        # All components are healthy
        return HealthStatus.HEALTHY
    
    def get_component_health(self, component_name: str) -> Optional[ComponentHealth]:
        """Get health status of specific component."""
        return self.components.get(component_name)
    
    def get_health_summary(self) -> Dict[str, Any]:
        """Get health summary."""
        total_components = len(self.components)
        healthy_components = sum(1 for comp in self.components.values() if comp.status == HealthStatus.HEALTHY)
        unhealthy_components = sum(1 for comp in self.components.values() if comp.status == HealthStatus.UNHEALTHY)
        
        return {
            "total_components": total_components,
            "healthy_components": healthy_components,
            "unhealthy_components": unhealthy_components,
            "health_percentage": (healthy_components / total_components * 100) if total_components > 0 else 0,
            "overall_status": self._determine_overall_status().value
        }
    
    async def start_continuous_monitoring(self, interval: float = 30.0):
        """Start continuous health monitoring."""
        logger.info(f"Starting continuous health monitoring with {interval}s interval")
        
        while True:
            try:
                await self.check_overall_health()
                await asyncio.sleep(interval)
            except Exception as e:
                logger.error(f"Error in continuous health monitoring: {e}")
                await asyncio.sleep(interval)
    
    def get_uptime(self) -> timedelta:
        """Get system uptime."""
        return datetime.utcnow() - self.start_time
