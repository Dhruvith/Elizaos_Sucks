"""Alert management system."""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from enum import Enum

from ..config.risk import load_risk_config
from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class AlertLevel(str, Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertType(str, Enum):
    """Types of alerts."""
    BALANCE_LOW = "balance_low"
    EXPOSURE_HIGH = "exposure_high"
    BET_FAILED = "bet_failed"
    ODDS_ANOMALY = "odds_anomaly"
    CONNECTOR_DOWN = "connector_down"
    ARBITRAGE_DETECTED = "arbitrage_detected"
    SYSTEM_ERROR = "system_error"


class Alert:
    """Alert representation."""
    
    def __init__(
        self,
        alert_type: AlertType,
        level: AlertLevel,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ):
        self.id = f"{alert_type}_{datetime.utcnow().timestamp()}"
        self.alert_type = alert_type
        self.level = level
        self.message = message
        self.details = details or {}
        self.timestamp = datetime.utcnow()
        self.acknowledged = False
        self.resolved = False
    
    def acknowledge(self):
        """Acknowledge the alert."""
        self.acknowledged = True
    
    def resolve(self):
        """Mark alert as resolved."""
        self.resolved = True


class AlertManager:
    """Manages system alerts and notifications."""
    
    def __init__(self):
        """Initialize alert manager."""
        self.risk_config = load_risk_config()
        self.settings = get_settings()
        self.alerts: Dict[str, Alert] = {}
        self.alert_history: List[Alert] = []
        self._alert_thresholds = self._initialize_thresholds()
    
    def _initialize_thresholds(self) -> Dict[str, Any]:
        """Initialize alert thresholds."""
        return {
            "balance_low_threshold": 0.1,  # 10% of account balance
            "exposure_high_threshold": 0.8,  # 80% of max exposure
            "odds_deviation_threshold": 0.2,  # 20% deviation
            "connector_timeout": 30,  # 30 seconds
            "max_failed_bets_per_hour": 10,
            "max_errors_per_hour": 50
        }
    
    def create_alert(
        self,
        alert_type: AlertType,
        level: AlertLevel,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ) -> Alert:
        """Create a new alert."""
        alert = Alert(alert_type, level, message, details)
        self.alerts[alert.id] = alert
        self.alert_history.append(alert)
        
        # Log alert
        logger.log(
            self._get_log_level(level),
            f"Alert {alert_type.value}: {message}"
        )
        
        # Send notification if configured
        self._send_notification(alert)
        
        return alert
    
    def _get_log_level(self, alert_level: AlertLevel) -> int:
        """Get Python logging level from alert level."""
        level_mapping = {
            AlertLevel.INFO: logging.INFO,
            AlertLevel.WARNING: logging.WARNING,
            AlertLevel.ERROR: logging.ERROR,
            AlertLevel.CRITICAL: logging.CRITICAL
        }
        return level_mapping.get(alert_level, logging.INFO)
    
    def _send_notification(self, alert: Alert):
        """Send alert notification."""
        # This would integrate with notification services like:
        # - Email (SMTP)
        # - Slack webhooks
        # - Discord webhooks
        # - SMS (Twilio)
        # - Push notifications
        
        # For now, just log the notification
        logger.info(f"Notification sent for alert {alert.id}: {alert.message}")
    
    def check_balance_alerts(self, balances: Dict[str, Any]):
        """Check for balance-related alerts."""
        for bookmaker_id, balance in balances.items():
            if not balance:
                continue
            
            # Check if balance is low
            if balance.available_balance < balance.total_balance * self._alert_thresholds["balance_low_threshold"]:
                self.create_alert(
                    AlertType.BALANCE_LOW,
                    AlertLevel.WARNING,
                    f"Low balance on {bookmaker_id}: {balance.available_balance} {balance.currency}",
                    {
                        "bookmaker_id": bookmaker_id,
                        "available_balance": float(balance.available_balance),
                        "total_balance": float(balance.total_balance),
                        "currency": balance.currency
                    }
                )
    
    def check_exposure_alerts(self, current_exposure: float, max_exposure: float):
        """Check for exposure-related alerts."""
        if current_exposure > max_exposure * self._alert_thresholds["exposure_high_threshold"]:
            self.create_alert(
                AlertType.EXPOSURE_HIGH,
                AlertLevel.WARNING,
                f"High exposure: {current_exposure}/{max_exposure}",
                {
                    "current_exposure": current_exposure,
                    "max_exposure": max_exposure,
                    "exposure_percentage": (current_exposure / max_exposure) * 100
                }
            )
    
    def check_bet_failure_alerts(self, bookmaker_id: str, bet_id: str, error_message: str):
        """Check for bet failure alerts."""
        self.create_alert(
            AlertType.BET_FAILED,
            AlertLevel.ERROR,
            f"Bet failed on {bookmaker_id}: {error_message}",
            {
                "bookmaker_id": bookmaker_id,
                "bet_id": bet_id,
                "error_message": error_message
            }
        )
    
    def check_odds_anomaly_alerts(self, deviations: Dict[str, float]):
        """Check for odds anomaly alerts."""
        max_deviation = max(deviations.values()) if deviations else 0
        
        if max_deviation > self._alert_thresholds["odds_deviation_threshold"]:
            self.create_alert(
                AlertType.ODDS_ANOMALY,
                AlertLevel.WARNING,
                f"Odds anomaly detected: {max_deviation:.2%} deviation",
                {
                    "max_deviation": max_deviation,
                    "deviations": deviations
                }
            )
    
    def check_connector_alerts(self, connector_status: Dict[str, bool]):
        """Check for connector-related alerts."""
        for bookmaker_id, is_healthy in connector_status.items():
            if not is_healthy:
                self.create_alert(
                    AlertType.CONNECTOR_DOWN,
                    AlertLevel.ERROR,
                    f"Connector down: {bookmaker_id}",
                    {
                        "bookmaker_id": bookmaker_id,
                        "status": "down"
                    }
                )
    
    def check_arbitrage_alerts(self, opportunity_count: int, profit_margin: float):
        """Check for arbitrage-related alerts."""
        if opportunity_count > 0:
            self.create_alert(
                AlertType.ARBITRAGE_DETECTED,
                AlertLevel.INFO,
                f"Arbitrage opportunity detected: {profit_margin:.2%} profit margin",
                {
                    "opportunity_count": opportunity_count,
                    "profit_margin": profit_margin
                }
            )
    
    def check_system_error_alerts(self, error_count: int, time_window_hours: int = 1):
        """Check for system error alerts."""
        if error_count > self._alert_thresholds["max_errors_per_hour"]:
            self.create_alert(
                AlertType.SYSTEM_ERROR,
                AlertLevel.CRITICAL,
                f"High error rate: {error_count} errors in {time_window_hours} hour(s)",
                {
                    "error_count": error_count,
                    "time_window_hours": time_window_hours
                }
            )
    
    def acknowledge_alert(self, alert_id: str) -> bool:
        """Acknowledge an alert."""
        if alert_id in self.alerts:
            self.alerts[alert_id].acknowledge()
            return True
        return False
    
    def resolve_alert(self, alert_id: str) -> bool:
        """Resolve an alert."""
        if alert_id in self.alerts:
            self.alerts[alert_id].resolve()
            return True
        return False
    
    def get_active_alerts(self) -> List[Alert]:
        """Get all active (unresolved) alerts."""
        return [alert for alert in self.alerts.values() if not alert.resolved]
    
    def get_alerts_by_level(self, level: AlertLevel) -> List[Alert]:
        """Get alerts by severity level."""
        return [alert for alert in self.alerts.values() if alert.level == level]
    
    def get_alerts_by_type(self, alert_type: AlertType) -> List[Alert]:
        """Get alerts by type."""
        return [alert for alert in self.alerts.values() if alert.alert_type == alert_type]
    
    def get_alert_summary(self) -> Dict[str, Any]:
        """Get alert summary."""
        active_alerts = self.get_active_alerts()
        
        summary = {
            "total_alerts": len(self.alerts),
            "active_alerts": len(active_alerts),
            "resolved_alerts": len([a for a in self.alerts.values() if a.resolved]),
            "alerts_by_level": {
                level.value: len(self.get_alerts_by_level(level))
                for level in AlertLevel
            },
            "alerts_by_type": {
                alert_type.value: len(self.get_alerts_by_type(alert_type))
                for alert_type in AlertType
            },
            "recent_alerts": [
                {
                    "id": alert.id,
                    "type": alert.alert_type.value,
                    "level": alert.level.value,
                    "message": alert.message,
                    "timestamp": alert.timestamp.isoformat(),
                    "acknowledged": alert.acknowledged,
                    "resolved": alert.resolved
                }
                for alert in sorted(active_alerts, key=lambda x: x.timestamp, reverse=True)[:10]
            ]
        }
        
        return summary
    
    def cleanup_old_alerts(self, older_than_days: int = 7):
        """Clean up old resolved alerts."""
        cutoff_time = datetime.utcnow() - timedelta(days=older_than_days)
        
        # Remove old resolved alerts from active alerts
        old_alert_ids = [
            alert_id for alert_id, alert in self.alerts.items()
            if alert.resolved and alert.timestamp < cutoff_time
        ]
        
        for alert_id in old_alert_ids:
            del self.alerts[alert_id]
        
        # Clean up alert history
        self.alert_history = [
            alert for alert in self.alert_history
            if not (alert.resolved and alert.timestamp < cutoff_time)
        ]
        
        if old_alert_ids:
            logger.info(f"Cleaned up {len(old_alert_ids)} old alerts")
    
    def get_alert_statistics(self) -> Dict[str, Any]:
        """Get alert statistics."""
        now = datetime.utcnow()
        last_24h = now - timedelta(hours=24)
        last_7d = now - timedelta(days=7)
        
        # Count alerts in time periods
        alerts_24h = [a for a in self.alert_history if a.timestamp > last_24h]
        alerts_7d = [a for a in self.alert_history if a.timestamp > last_7d]
        
        return {
            "alerts_last_24h": len(alerts_24h),
            "alerts_last_7d": len(alerts_7d),
            "critical_alerts_24h": len([a for a in alerts_24h if a.level == AlertLevel.CRITICAL]),
            "error_alerts_24h": len([a for a in alerts_24h if a.level == AlertLevel.ERROR]),
            "warning_alerts_24h": len([a for a in alerts_24h if a.level == AlertLevel.WARNING]),
            "most_common_type": self._get_most_common_alert_type(alerts_24h),
            "average_alerts_per_day": len(alerts_7d) / 7,
            "timestamp": now
        }
    
    def _get_most_common_alert_type(self, alerts: List[Alert]) -> Optional[str]:
        """Get most common alert type from list."""
        if not alerts:
            return None
        
        type_counts = {}
        for alert in alerts:
            type_counts[alert.alert_type.value] = type_counts.get(alert.alert_type.value, 0) + 1
        
        return max(type_counts, key=type_counts.get)
