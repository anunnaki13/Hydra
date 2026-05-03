# 03 — Database Schema (PostgreSQL + TimescaleDB)

## 🗄️ Overview

HYDRA pakai PostgreSQL dengan extension **TimescaleDB** untuk:
- Time-series data (OHLCV, indicators)
- Audit logs (debate transcripts)
- Performance metrics (continuous aggregates)

---

## 🏗️ Initial Setup SQL

```sql
-- Enable extensions
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;  -- For text search
```

---

## 📊 Tables

### 1. `market_data` (hypertable)

Raw OHLCV dari Bybit, di-store per timeframe.

```sql
CREATE TABLE market_data (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    timeframe VARCHAR(5) NOT NULL,  -- 1m, 5m, 15m, 1h, 4h, 1d
    open NUMERIC(20, 8) NOT NULL,
    high NUMERIC(20, 8) NOT NULL,
    low NUMERIC(20, 8) NOT NULL,
    close NUMERIC(20, 8) NOT NULL,
    volume NUMERIC(30, 8) NOT NULL,
    turnover NUMERIC(30, 8),
    PRIMARY KEY (time, symbol, timeframe)
);

SELECT create_hypertable('market_data', 'time', chunk_time_interval => INTERVAL '7 days');
CREATE INDEX idx_market_data_symbol_tf ON market_data (symbol, timeframe, time DESC);
```

### 2. `derivatives_data` (hypertable)

Funding rate, open interest, liquidations.

```sql
CREATE TABLE derivatives_data (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    funding_rate NUMERIC(10, 8),
    open_interest NUMERIC(30, 8),
    long_short_ratio NUMERIC(10, 4),
    liquidations_long_24h NUMERIC(30, 8),
    liquidations_short_24h NUMERIC(30, 8),
    PRIMARY KEY (time, symbol)
);

SELECT create_hypertable('derivatives_data', 'time', chunk_time_interval => INTERVAL '7 days');
```

### 3. `news_items`

```sql
CREATE TABLE news_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    published_at TIMESTAMPTZ NOT NULL,
    fetched_at TIMESTAMPTZ DEFAULT NOW(),
    source VARCHAR(50) NOT NULL,           -- cryptopanic, coindesk, etc
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT,
    sentiment_score NUMERIC(4, 3),         -- -1 to 1, computed
    relevance_score NUMERIC(4, 3),         -- 0 to 1
    related_symbols TEXT[],                -- ARRAY['BTC', 'ETH']
    metadata JSONB
);

CREATE INDEX idx_news_published ON news_items (published_at DESC);
CREATE INDEX idx_news_symbols ON news_items USING GIN (related_symbols);
CREATE INDEX idx_news_title_trgm ON news_items USING GIN (title gin_trgm_ops);
```

### 4. `macro_data` (hypertable)

```sql
CREATE TABLE macro_data (
    time TIMESTAMPTZ NOT NULL,
    indicator VARCHAR(20) NOT NULL,        -- DXY, SPX, GOLD, US10Y, FED_RATE
    value NUMERIC(20, 8) NOT NULL,
    metadata JSONB,
    PRIMARY KEY (time, indicator)
);

SELECT create_hypertable('macro_data', 'time', chunk_time_interval => INTERVAL '30 days');
```

### 5. `trading_cycles`

Setiap eksekusi cycle (4 jam) di-track.

```sql
CREATE TABLE trading_cycles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL,           -- running, completed, failed
    symbol VARCHAR(20) NOT NULL,
    
    -- Phase timing
    data_refresh_ms INTEGER,
    swarm_ms INTEGER,
    analysts_ms INTEGER,
    debate_ms INTEGER,
    risk_ms INTEGER,
    decision_ms INTEGER,
    
    -- Outputs
    swarm_summary JSONB,
    analyst_outputs JSONB,                 -- {technical: {...}, quant: {...}, ...}
    debate_transcript JSONB,               -- Full conversation
    risk_assessment JSONB,
    final_decision JSONB,
    
    -- Execution
    executed BOOLEAN DEFAULT FALSE,
    skip_reason TEXT,
    
    -- Cost tracking
    total_tokens INTEGER,
    estimated_cost_usd NUMERIC(10, 6),
    model_calls_count INTEGER,
    
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_cycles_status ON trading_cycles (status, started_at DESC);
CREATE INDEX idx_cycles_symbol ON trading_cycles (symbol, started_at DESC);
```

### 6. `swarm_reactions`

Detail per persona reaction (untuk analisis).

```sql
CREATE TABLE swarm_reactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    cycle_id UUID NOT NULL REFERENCES trading_cycles(id) ON DELETE CASCADE,
    persona_id VARCHAR(50) NOT NULL,
    persona_name VARCHAR(100),
    persona_type VARCHAR(50),              -- whale, retail, day_trader, etc
    
    action VARCHAR(20),                    -- long, short, neutral
    conviction NUMERIC(4, 3),              -- 0 to 1
    reasoning TEXT,
    
    input_news_ids UUID[],
    raw_response JSONB,
    
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_swarm_cycle ON swarm_reactions (cycle_id);
```

### 7. `agent_outputs`

Output detail per agent (analyst & debate).

```sql
CREATE TABLE agent_outputs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    cycle_id UUID NOT NULL REFERENCES trading_cycles(id) ON DELETE CASCADE,
    agent_role VARCHAR(50) NOT NULL,       -- technical_analyst, bull_researcher, etc
    round_number INTEGER DEFAULT 1,
    
    model_used VARCHAR(100),
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost_usd NUMERIC(10, 6),
    latency_ms INTEGER,
    
    prompt_text TEXT,                      -- For debugging (can be large)
    raw_response TEXT,
    parsed_output JSONB,
    
    error TEXT,                            -- If failed
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agent_outputs_cycle ON agent_outputs (cycle_id, agent_role);
```

### 8. `positions`

```sql
CREATE TABLE positions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    cycle_id UUID REFERENCES trading_cycles(id),
    
    symbol VARCHAR(20) NOT NULL,
    side VARCHAR(10) NOT NULL,             -- long, short
    entry_price NUMERIC(20, 8) NOT NULL,
    quantity NUMERIC(20, 8) NOT NULL,
    leverage INTEGER NOT NULL,
    
    stop_loss NUMERIC(20, 8),
    take_profit_1 NUMERIC(20, 8),
    take_profit_2 NUMERIC(20, 8),
    take_profit_3 NUMERIC(20, 8),
    
    status VARCHAR(20) NOT NULL,           -- open, closed, liquidated
    opened_at TIMESTAMPTZ DEFAULT NOW(),
    closed_at TIMESTAMPTZ,
    close_price NUMERIC(20, 8),
    close_reason VARCHAR(50),              -- tp_hit, sl_hit, manual, time
    
    realized_pnl NUMERIC(20, 8),
    fees NUMERIC(20, 8) DEFAULT 0,
    
    bybit_order_id VARCHAR(100),
    bybit_position_id VARCHAR(100),
    
    metadata JSONB
);

CREATE INDEX idx_positions_status ON positions (status, opened_at DESC);
CREATE INDEX idx_positions_symbol ON positions (symbol, opened_at DESC);
```

### 9. `trade_outcomes`

Post-mortem tiap closed position.

```sql
CREATE TABLE trade_outcomes (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    position_id UUID NOT NULL REFERENCES positions(id),
    cycle_id UUID NOT NULL REFERENCES trading_cycles(id),
    
    pnl_usd NUMERIC(20, 8) NOT NULL,
    pnl_pct NUMERIC(10, 4) NOT NULL,
    duration_minutes INTEGER NOT NULL,
    max_drawdown_pct NUMERIC(10, 4),
    max_profit_pct NUMERIC(10, 4),
    
    decision_was_correct BOOLEAN,          -- Direction correct?
    
    -- For learning: which agents were right?
    bull_was_right BOOLEAN,
    bear_was_right BOOLEAN,
    technical_signal_quality NUMERIC(4, 3),
    sentiment_signal_quality NUMERIC(4, 3),
    macro_signal_quality NUMERIC(4, 3),
    
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

### 10. `system_logs`

```sql
CREATE TABLE system_logs (
    id BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMPTZ DEFAULT NOW(),
    level VARCHAR(10) NOT NULL,
    component VARCHAR(50) NOT NULL,
    message TEXT NOT NULL,
    metadata JSONB
);

CREATE INDEX idx_logs_time ON system_logs (timestamp DESC);
CREATE INDEX idx_logs_component ON system_logs (component, timestamp DESC);

-- Auto-rotate: only keep 30 days
SELECT add_retention_policy('system_logs', INTERVAL '30 days');
```

### 11. `agent_performance` (continuous aggregate)

Track win rate per agent over time.

```sql
CREATE TABLE agent_performance_daily (
    date DATE NOT NULL,
    agent_role VARCHAR(50) NOT NULL,
    total_decisions INTEGER NOT NULL,
    correct_decisions INTEGER NOT NULL,
    win_rate NUMERIC(6, 4),
    avg_confidence NUMERIC(6, 4),
    avg_pnl_when_followed NUMERIC(20, 8),
    PRIMARY KEY (date, agent_role)
);
```

---

## 🔄 Continuous Aggregates (TimescaleDB)

### Hourly OHLCV from 1m data

```sql
CREATE MATERIALIZED VIEW market_data_1h
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS bucket,
    symbol,
    first(open, time) AS open,
    max(high) AS high,
    min(low) AS low,
    last(close, time) AS close,
    sum(volume) AS volume
FROM market_data
WHERE timeframe = '1m'
GROUP BY bucket, symbol;

SELECT add_continuous_aggregate_policy('market_data_1h',
    start_offset => INTERVAL '7 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');
```

---

## 🗑️ Retention Policies

```sql
-- Keep raw 1m data only 30 days
SELECT add_retention_policy('market_data',
    INTERVAL '30 days',
    if_not_exists => true);

-- Keep derivatives 90 days
SELECT add_retention_policy('derivatives_data',
    INTERVAL '90 days',
    if_not_exists => true);

-- Trading cycles & positions: keep forever (small data)
```

---

## 📈 Common Query Patterns

### Latest price + indicators

```sql
SELECT 
    time,
    close,
    -- Could compute on the fly or pre-compute
    AVG(close) OVER (ORDER BY time ROWS 13 PRECEDING) AS sma_14,
    AVG(close) OVER (ORDER BY time ROWS 49 PRECEDING) AS sma_50
FROM market_data
WHERE symbol = 'BTCUSDT' AND timeframe = '1h'
ORDER BY time DESC
LIMIT 200;
```

### Recent debate with full context

```sql
SELECT 
    tc.started_at,
    tc.symbol,
    tc.final_decision,
    tc.executed,
    p.realized_pnl,
    p.status
FROM trading_cycles tc
LEFT JOIN positions p ON p.cycle_id = tc.id
WHERE tc.started_at > NOW() - INTERVAL '7 days'
ORDER BY tc.started_at DESC;
```

### Agent performance leaderboard

```sql
SELECT 
    agent_role,
    SUM(total_decisions) AS total,
    AVG(win_rate) AS avg_win_rate,
    SUM(avg_pnl_when_followed * total_decisions) / SUM(total_decisions) AS attribution_pnl
FROM agent_performance_daily
WHERE date > NOW() - INTERVAL '30 days'
GROUP BY agent_role
ORDER BY avg_win_rate DESC;
```

---

## 🔧 SQLAlchemy Models (Python)

`hydra/data/models.py` skeleton:

```python
from sqlalchemy import Column, String, Integer, Numeric, Boolean, DateTime, Text, ForeignKey, ARRAY, BigInteger
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime
import uuid

Base = declarative_base()


class TradingCycle(Base):
    __tablename__ = "trading_cycles"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    started_at = Column(DateTime(timezone=True), nullable=False)
    completed_at = Column(DateTime(timezone=True))
    status = Column(String(20), nullable=False)
    symbol = Column(String(20), nullable=False)
    
    swarm_summary = Column(JSONB)
    analyst_outputs = Column(JSONB)
    debate_transcript = Column(JSONB)
    risk_assessment = Column(JSONB)
    final_decision = Column(JSONB)
    
    executed = Column(Boolean, default=False)
    total_tokens = Column(Integer)
    estimated_cost_usd = Column(Numeric(10, 6))
    
    positions = relationship("Position", back_populates="cycle")
    agent_outputs = relationship("AgentOutput", back_populates="cycle")


class Position(Base):
    __tablename__ = "positions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cycle_id = Column(UUID(as_uuid=True), ForeignKey("trading_cycles.id"))
    symbol = Column(String(20), nullable=False)
    side = Column(String(10), nullable=False)
    entry_price = Column(Numeric(20, 8), nullable=False)
    quantity = Column(Numeric(20, 8), nullable=False)
    leverage = Column(Integer, nullable=False)
    
    stop_loss = Column(Numeric(20, 8))
    take_profit_1 = Column(Numeric(20, 8))
    take_profit_2 = Column(Numeric(20, 8))
    take_profit_3 = Column(Numeric(20, 8))
    
    status = Column(String(20), nullable=False)
    opened_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    closed_at = Column(DateTime(timezone=True))
    realized_pnl = Column(Numeric(20, 8))
    
    cycle = relationship("TradingCycle", back_populates="positions")


# ... lainnya mengikuti pola yang sama
```
