"""Metrics collection and monitoring."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Any
from collections import defaultdict, deque

from prometheus_client import Counter, Histogram, Gauge, start_http_server
from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class MetricsCollector:
    """Collects and exposes system metrics."""
    
    def __init__(self):
        """Initialize metrics collector."""
        self.settings = get_settings()
        
        # Prometheus metrics
        self._init_prometheus_metrics()
        
        # Internal metrics storage
        self._metrics_history = defaultdict(lambda: deque(maxlen=1000))
        self._start_time = datetime.utcnow()
        
        # Start Prometheus server
        if self.settings.prometheus_port:
            start_http_server(self.settings.prometheus_port)
            logger.info(f"Prometheus metrics server started on port {self.settings.prometheus_port}")
    
    def _init_prometheus_metrics(self):
        """Initialize Prometheus metrics."""
        # Counters
        self.opportunities_detected = Counter(
            'arbitrage_opportunities_detected_total',
            'Total number of arbitrage opportunities detected'
        )
        
        self.opportunities_executed = Counter(
            'arbitrage_opportunities_executed_total',
            'Total number of arbitrage opportunities executed'
        )
        
        self.bets_placed = Counter(
            'arbitrage_bets_placed_total',
            'Total number of bets placed',
            ['bookmaker_id', 'status']
        )
        
        self.api_requests = Counter(
            'arbitrage_api_requests_total',
            'Total number of API requests',
            ['method', 'endpoint', 'status_code']
        )
        
        # Histograms
        self.opportunity_detection_time = Histogram(
            'arbitrage_opportunity_detection_seconds',
            'Time taken to detect arbitrage opportunities',
            buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
        )
        
        self.bet_placement_time = Histogram(
            'arbitrage_bet_placement_seconds',
            'Time taken to place bets',
            ['bookmaker_id'],
            buckets=[0.5, 1.0, 2.0, 5.0, 10.0, 30.0]
        )
        
        self.api_response_time = Histogram(
            'arbitrage_api_response_seconds',
            'API response time',
            ['method', 'endpoint'],
            buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
        )
        
        # Gauges
        self.active_opportunities = Gauge(
            'arbitrage_active_opportunities',
            'Number of active arbitrage opportunities'
        )
        
        self.total_profit = Gauge(
            'arbitrage_total_profit',
            'Total profit from arbitrage betting'
        )
        
        self.account_balances = Gauge(
            'arbitrage_account_balance',
            'Account balance by bookmaker',
            ['bookmaker_id', 'currency']
        )
        
        self.system_uptime = Gauge(
            'arbitrage_system_uptime_seconds',
            'System uptime in seconds'
        )
    
    def record_opportunity_detected(self, opportunity_id: str, profit_margin: float):
        """Record arbitrage opportunity detection."""
        self.opportunities_detected.inc()
        self._record_metric('opportunities_detected', {
            'opportunity_id': opportunity_id,
            'profit_margin': profit_margin,
            'timestamp': datetime.utcnow()
        })
    
    def record_opportunity_executed(self, opportunity_id: str, success: bool):
        """Record arbitrage opportunity execution."""
        self.opportunities_executed.inc()
        self._record_metric('opportunities_executed', {
            'opportunity_id': opportunity_id,
            'success': success,
            'timestamp': datetime.utcnow()
        })
    
    def record_bet_placed(self, bookmaker_id: str, bet_id: str, stake: Decimal, success: bool):
        """Record bet placement."""
        status = 'success' if success else 'failed'
        self.bets_placed.labels(bookmaker_id=bookmaker_id, status=status).inc()
        
        self._record_metric('bets_placed', {
            'bookmaker_id': bookmaker_id,
            'bet_id': bet_id,
            'stake': float(stake),
            'success': success,
            'timestamp': datetime.utcnow()
        })
    
    def record_api_request(self, method: str, endpoint: str, status_code: int, response_time: float):
        """Record API request."""
        self.api_requests.labels(
            method=method,
            endpoint=endpoint,
            status_code=status_code
        ).inc()
        
        self.api_response_time.labels(
            method=method,
            endpoint=endpoint
        ).observe(response_time)
    
    def record_opportunity_detection_time(self, detection_time: float):
        """Record opportunity detection time."""
        self.opportunity_detection_time.observe(detection_time)
    
    def record_bet_placement_time(self, bookmaker_id: str, placement_time: float):
        """Record bet placement time."""
        self.bet_placement_time.labels(bookmaker_id=bookmaker_id).observe(placement_time)
    
    def update_active_opportunities(self, count: int):
        """Update active opportunities count."""
        self.active_opportunities.set(count)
    
    def update_total_profit(self, profit: Decimal):
        """Update total profit."""
        self.total_profit.set(float(profit))
    
    def update_account_balance(self, bookmaker_id: str, currency: str, balance: Decimal):
        """Update account balance."""
        self.account_balances.labels(
            bookmaker_id=bookmaker_id,
            currency=currency
        ).set(float(balance))
    
    def update_system_uptime(self):
        """Update system uptime."""
        uptime = (datetime.utcnow() - self._start_time).total_seconds()
        self.system_uptime.set(uptime)
    
    def _record_metric(self, metric_name: str, data: Dict[str, Any]):
        """Record metric data."""
        self._metrics_history[metric_name].append(data)
    
    def get_metric_history(self, metric_name: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get metric history."""
        history = list(self._metrics_history[metric_name])
        if limit:
            return history[-limit:]
        return history
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """Get metrics summary."""
        now = datetime.utcnow()
        last_hour = now - timedelta(hours=1)
        last_24h = now - timedelta(hours=24)
        
        # Count opportunities in last hour
        opportunities_last_hour = sum(
            1 for data in self._metrics_history['opportunities_detected']
            if data['timestamp'] > last_hour
        )
        
        # Count opportunities in last 24 hours
        opportunities_last_24h = sum(
            1 for data in self._metrics_history['opportunities_detected']
            if data['timestamp'] > last_24h
        )
        
        # Count successful bets in last hour
        successful_bets_last_hour = sum(
            1 for data in self._metrics_history['bets_placed']
            if data['timestamp'] > last_hour and data['success']
        )
        
        # Calculate total profit
        total_profit = sum(
            data.get('profit', 0) for data in self._metrics_history['opportunities_executed']
            if data.get('success', False)
        )
        
        return {
            'opportunities_last_hour': opportunities_last_hour,
            'opportunities_last_24h': opportunities_last_24h,
            'successful_bets_last_hour': successful_bets_last_hour,
            'total_profit': total_profit,
            'system_uptime_seconds': (now - self._start_time).total_seconds(),
            'metrics_collected': len(self._metrics_history),
            'timestamp': now
        }
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics."""
        # Calculate average detection time
        detection_times = [
            data.get('detection_time', 0) 
            for data in self._metrics_history['opportunities_detected']
            if 'detection_time' in data
        ]
        avg_detection_time = sum(detection_times) / len(detection_times) if detection_times else 0
        
        # Calculate average placement time by bookmaker
        placement_times = defaultdict(list)
        for data in self._metrics_history['bets_placed']:
            if 'placement_time' in data:
                placement_times[data['bookmaker_id']].append(data['placement_time'])
        
        avg_placement_times = {
            bookmaker: sum(times) / len(times) if times else 0
            for bookmaker, times in placement_times.items()
        }
        
        return {
            'average_detection_time_seconds': avg_detection_time,
            'average_placement_times_by_bookmaker': avg_placement_times,
            'total_opportunities_detected': len(self._metrics_history['opportunities_detected']),
            'total_opportunities_executed': len(self._metrics_history['opportunities_executed']),
            'total_bets_placed': len(self._metrics_history['bets_placed']),
            'timestamp': datetime.utcnow()
        }
    
    def get_error_metrics(self) -> Dict[str, Any]:
        """Get error metrics."""
        now = datetime.utcnow()
        last_hour = now - timedelta(hours=1)
        
        # Count failed bets in last hour
        failed_bets_last_hour = sum(
            1 for data in self._metrics_history['bets_placed']
            if data['timestamp'] > last_hour and not data['success']
        )
        
        # Count failed opportunities in last hour
        failed_opportunities_last_hour = sum(
            1 for data in self._metrics_history['opportunities_executed']
            if data['timestamp'] > last_hour and not data.get('success', True)
        )
        
        # Count API errors in last hour
        api_errors_last_hour = sum(
            1 for data in self._metrics_history.get('api_requests', [])
            if data['timestamp'] > last_hour and data.get('status_code', 200) >= 400
        )
        
        return {
            'failed_bets_last_hour': failed_bets_last_hour,
            'failed_opportunities_last_hour': failed_opportunities_last_hour,
            'api_errors_last_hour': api_errors_last_hour,
            'error_rate_last_hour': (
                (failed_bets_last_hour + failed_opportunities_last_hour) / 
                max(1, len(self._metrics_history['bets_placed']) + len(self._metrics_history['opportunities_executed']))
            ) * 100,
            'timestamp': now
        }
    
    def clear_old_metrics(self, older_than_hours: int = 24):
        """Clear metrics older than specified hours."""
        cutoff_time = datetime.utcnow() - timedelta(hours=older_than_hours)
        
        for metric_name, history in self._metrics_history.items():
            # Keep only recent metrics
            recent_metrics = [
                data for data in history
                if data.get('timestamp', datetime.utcnow()) > cutoff_time
            ]
            self._metrics_history[metric_name] = deque(recent_metrics, maxlen=1000)
        
        logger.info(f"Cleared metrics older than {older_than_hours} hours")
    
    def export_metrics(self) -> Dict[str, Any]:
        """Export all metrics for external systems."""
        return {
            'summary': self.get_metrics_summary(),
            'performance': self.get_performance_metrics(),
            'errors': self.get_error_metrics(),
            'prometheus_endpoint': f"http://localhost:{self.settings.prometheus_port}/metrics" if self.settings.prometheus_port else None
        }
