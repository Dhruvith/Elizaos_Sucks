# Arbitrage Betting Agent

A production-grade, fully automated arbitrage betting agent that identifies and executes profitable betting opportunities across multiple bookmakers in real-time.

## Features

- **Real-time Odds Aggregation**: Connects to multiple bookmaker APIs and scrapers
- **Arbitrage Detection**: Advanced algorithms to identify profitable opportunities
- **Automated Bet Placement**: Secure, transactional bet placement with retry logic
- **Risk Management**: Comprehensive controls including balance checks, limits, and exposure caps
- **Monitoring & Alerting**: Real-time dashboard and alert system
- **Security**: Encrypted credentials and audit logging
- **High Performance**: Sub-500ms latency from odds update to bet placement

## Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Bookmaker A   │    │   Bookmaker B   │    │   Bookmaker N   │
│      API        │    │      API        │    │      API        │
└─────────┬───────┘    └─────────┬───────┘    └─────────┬───────┘
          │                      │                      │
          └──────────────────────┼──────────────────────┘
                                 │
                    ┌─────────────▼─────────────┐
                    │    Odds Aggregator        │
                    │  (Normalization & Store)  │
                    └─────────────┬─────────────┘
                                 │
                    ┌─────────────▼─────────────┐
                    │   Arbitrage Detector      │
                    │   (Real-time Analysis)    │
                    └─────────────┬─────────────┘
                                 │
                    ┌─────────────▼─────────────┐
                    │   Stake Calculator        │
                    │  (Optimal Allocation)     │
                    └─────────────┬─────────────┘
                                 │
                    ┌─────────────▼─────────────┐
                    │   Bet Placement Engine    │
                    │  (Transactional Execution)│
                    └───────────────────────────┘
```

## Quick Start

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure Bookmakers**:
   ```bash
   cp config/bookmakers.example.yaml config/bookmakers.yaml
   # Edit with your API credentials
   ```

3. **Set Environment Variables**:
   ```bash
   cp .env.example .env
   # Configure database, Redis, and other settings
   ```

4. **Run Database Migrations**:
   ```bash
   alembic upgrade head
   ```

5. **Start the Agent**:
   ```bash
   python -m arbitrage_agent.main
   ```

## Configuration

### Bookmaker Configuration

Each bookmaker is configured in `config/bookmakers.yaml`:

```yaml
bookmakers:
  bookmaker_a:
    name: "Bookmaker A"
    api_url: "https://api.bookmakera.com"
    api_key: "${BOOKMAKER_A_API_KEY}"
    rate_limit: 100  # requests per minute
    min_bet: 1.0
    max_bet: 10000.0
    commission: 0.05  # 5% commission
    
  bookmaker_b:
    name: "Bookmaker B"
    api_url: "https://api.bookmakerb.com"
    api_key: "${BOOKMAKER_B_API_KEY}"
    rate_limit: 50
    min_bet: 2.0
    max_bet: 5000.0
    commission: 0.03
```

### Risk Management

Configure risk parameters in `config/risk.yaml`:

```yaml
risk_management:
  max_total_exposure: 10000.0
  max_bet_per_bookmaker: 1000.0
  min_profit_margin: 0.02  # 2% minimum profit
  max_odds_deviation: 0.1  # 10% max deviation
  account_balance_buffer: 0.1  # 10% buffer
```

## API Endpoints

- `GET /health` - Health check
- `GET /odds` - Current odds feed
- `GET /opportunities` - Active arbitrage opportunities
- `GET /bets` - Betting history
- `GET /metrics` - Performance metrics
- `POST /config/update` - Update configuration

## Monitoring

The agent provides comprehensive monitoring through:

- **Prometheus Metrics**: Performance and business metrics
- **Structured Logging**: JSON logs with correlation IDs
- **Health Checks**: System and component health status
- **Alerting**: Failed bets, rate limits, anomalies

## Security

- All API credentials are encrypted using AES-256
- Audit logging for all betting activities
- Rate limiting and IP rotation
- Secure configuration management

## Testing

Run the test suite:

```bash
pytest tests/ -v
```

Run with coverage:

```bash
pytest tests/ --cov=arbitrage_agent --cov-report=html
```

## License

MIT License - see LICENSE file for details.

## Disclaimer

This software is for educational and research purposes only. Please ensure compliance with local gambling laws and regulations before use.
