# 02 — Project Structure

## 📂 Folder Layout Lengkap

```
hydra-trading/
│
├── README.md                       # Project overview
├── PROGRESS.md                     # Implementation progress tracker
├── pyproject.toml                  # Poetry / setuptools
├── requirements.txt                # Python deps
├── .env.example                    # Env template
├── .gitignore
├── docker-compose.yml              # Postgres + Redis + App + Frontend
├── Dockerfile.backend
├── Dockerfile.frontend
├── alembic.ini                     # Migrations config
├── config.yaml                     # Runtime config
│
├── alembic/                        # DB migrations
│   ├── env.py
│   └── versions/
│
├── hydra/                          # 🐍 Backend Python package
│   ├── __init__.py
│   ├── config.py                   # Pydantic Settings loader
│   ├── diagnostic.py               # Startup health check
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── orchestrator.py         # Main trading cycle orchestrator
│   │   ├── scheduler.py            # APScheduler setup
│   │   └── events.py               # Event bus (pub/sub)
│   │
│   ├── data/
│   │   ├── __init__.py
│   │   ├── bybit_client.py         # pybit wrapper (REST + WS)
│   │   ├── news_client.py          # CryptoPanic + RSS
│   │   ├── macro_client.py         # yfinance + FRED
│   │   ├── onchain_client.py       # Coinglass
│   │   ├── storage.py              # SQLAlchemy session manager
│   │   └── models.py               # SQLAlchemy ORM models
│   │
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── openrouter.py           # OpenRouter HTTP client
│   │   ├── router.py               # Model routing logic
│   │   ├── fallback.py             # Free model rotation chain
│   │   ├── prompt_loader.py        # Jinja2 template loader
│   │   ├── parsers.py              # JSON parsing + validation
│   │   └── token_counter.py        # Cost estimation
│   │
│   ├── swarm/                      # MiroFish-style sentiment
│   │   ├── __init__.py
│   │   ├── personas.py             # Persona definitions
│   │   ├── personas.json           # 30 personas data
│   │   ├── simulator.py            # Run swarm reactions
│   │   └── aggregator.py           # Compute mood metrics
│   │
│   ├── analysts/                   # Layer 3 specialists
│   │   ├── __init__.py
│   │   ├── base.py                 # BaseAnalyst abstract
│   │   ├── technical.py            # TA indicators
│   │   ├── quant.py                # Statistical analysis
│   │   ├── sentiment.py            # News + swarm aggregation
│   │   └── macro.py                # Macro correlation
│   │
│   ├── debate/                     # Layer 4 decision
│   │   ├── __init__.py
│   │   ├── researcher_bull.py
│   │   ├── researcher_bear.py
│   │   ├── moderator.py            # Run debate rounds
│   │   ├── risk_manager.py
│   │   ├── trader_decision.py
│   │   └── transcript.py           # Debate state machine
│   │
│   ├── execution/                  # Layer 5
│   │   ├── __init__.py
│   │   ├── position_sizer.py       # Kelly/fractional
│   │   ├── safety_rules.py         # Hard limits gate
│   │   ├── paper_executor.py       # Demo/testnet wrapper
│   │   ├── live_executor.py        # Real trading (disabled by default)
│   │   └── portfolio.py            # Position tracking
│   │
│   ├── stats/                      # Pure math, no LLM
│   │   ├── __init__.py
│   │   ├── indicators.py           # TA-Lib wrappers (RSI, MACD, EMA)
│   │   ├── volatility.py           # GARCH(1,1), ATR
│   │   ├── correlation.py          # Rolling Pearson, Spearman
│   │   ├── kelly.py                # Kelly criterion
│   │   └── regime.py               # Hurst, regime detection
│   │
│   ├── memory/
│   │   ├── __init__.py
│   │   ├── short_term.py           # Redis interface
│   │   ├── mid_term.py             # Recent trades, debates
│   │   └── long_term.py            # Aggregated metrics
│   │
│   ├── audit/
│   │   ├── __init__.py
│   │   ├── logger.py               # Save full transcripts
│   │   ├── post_mortem.py          # Trade outcome analysis
│   │   └── reporter.py             # Generate performance reports
│   │
│   ├── api/                        # FastAPI app
│   │   ├── __init__.py
│   │   ├── main.py                 # App entry point
│   │   ├── deps.py                 # Dependencies
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── dashboard.py        # GET dashboard data
│   │   │   ├── positions.py        # Active positions
│   │   │   ├── debates.py          # Debate transcripts
│   │   │   ├── analytics.py        # Performance metrics
│   │   │   ├── system.py           # Health, control
│   │   │   └── websocket.py        # Real-time updates
│   │   └── schemas.py              # Pydantic response models
│   │
│   └── utils/
│       ├── __init__.py
│       ├── logging_setup.py
│       ├── retry.py                # tenacity wrappers
│       ├── time_utils.py
│       └── crypto_utils.py         # API signing helpers
│
├── prompts/                        # Jinja2 templates
│   ├── swarm/
│   │   └── persona_reaction.j2
│   ├── analysts/
│   │   ├── technical.j2
│   │   ├── quant.j2
│   │   ├── sentiment.j2
│   │   └── macro.j2
│   ├── debate/
│   │   ├── bull_round1.j2
│   │   ├── bull_rebuttal.j2
│   │   ├── bear_round1.j2
│   │   ├── bear_rebuttal.j2
│   │   ├── risk_manager.j2
│   │   └── trader_decision.j2
│   └── shared/
│       ├── system_persona.j2
│       └── output_format.j2
│
├── backtest/
│   ├── __init__.py
│   ├── engine.py                   # vectorbt wrapper
│   ├── replay.py                   # Replay debate on historical
│   └── report.py                   # Backtest reporting
│
├── tests/
│   ├── conftest.py
│   ├── test_indicators.py
│   ├── test_kelly.py
│   ├── test_safety_rules.py
│   ├── test_orchestrator.py
│   └── fixtures/
│
├── scripts/
│   ├── seed_personas.py            # Generate persona data
│   ├── backfill_data.py            # Historical data backfill
│   ├── manual_cycle.py             # Trigger cycle manually
│   └── reset_paper_account.py
│
└── frontend/                       # ⚛️ React app
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.ts
    ├── tsconfig.json
    ├── index.html
    │
    ├── public/
    │   └── fonts/                  # JetBrains Mono, Orbitron
    │
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── index.css               # Tailwind + custom cyberpunk
        │
        ├── lib/
        │   ├── api.ts              # axios client
        │   ├── ws.ts               # WebSocket client
        │   ├── utils.ts
        │   └── format.ts           # Number, date formatters
        │
        ├── components/
        │   ├── ui/                 # Atomic components
        │   │   ├── Button.tsx
        │   │   ├── Card.tsx
        │   │   ├── Badge.tsx
        │   │   ├── Glow.tsx
        │   │   ├── ScanLine.tsx
        │   │   ├── HexBackground.tsx
        │   │   ├── DataGrid.tsx
        │   │   └── NeonText.tsx
        │   │
        │   ├── layout/
        │   │   ├── Sidebar.tsx
        │   │   ├── Header.tsx
        │   │   └── PageContainer.tsx
        │   │
        │   ├── trading/
        │   │   ├── PriceChart.tsx          # TradingView lightweight
        │   │   ├── PositionCard.tsx
        │   │   ├── OrderBook.tsx
        │   │   └── PnLIndicator.tsx
        │   │
        │   ├── agents/
        │   │   ├── AgentCard.tsx
        │   │   ├── AgentStatus.tsx
        │   │   ├── DebateTranscript.tsx
        │   │   ├── SwarmVisualizer.tsx     # 30 dots animated
        │   │   └── ConfidenceMeter.tsx
        │   │
        │   └── viz/
        │       ├── Heatmap.tsx
        │       ├── Sparkline.tsx
        │       └── RadarChart.tsx
        │
        ├── pages/
        │   ├── Dashboard.tsx               # Main overview
        │   ├── LiveDebate.tsx              # Real-time debate viewer
        │   ├── Swarm.tsx                   # Persona swarm visualizer
        │   ├── Positions.tsx
        │   ├── History.tsx                 # Past trades + analysis
        │   ├── Analytics.tsx               # Performance metrics
        │   ├── Settings.tsx
        │   └── SystemControl.tsx           # Start/stop, manual trigger
        │
        ├── hooks/
        │   ├── useWebSocket.ts
        │   ├── useDebate.ts
        │   ├── usePositions.ts
        │   └── useMarketData.ts
        │
        ├── store/                  # Zustand
        │   ├── tradingStore.ts
        │   ├── debateStore.ts
        │   └── systemStore.ts
        │
        └── styles/
            ├── tokens.css          # CSS variables
            └── animations.css      # Keyframes
```

---

## 📦 Dependencies (Python)

`requirements.txt`:

```
# Core
fastapi==0.115.0
uvicorn[standard]==0.32.0
pydantic==2.9.0
pydantic-settings==2.5.0
python-dotenv==1.0.1

# Async
asyncio==3.4.3
httpx==0.27.0
aiofiles==24.1.0

# Database
sqlalchemy[asyncio]==2.0.35
asyncpg==0.30.0
alembic==1.13.3
redis[hiredis]==5.1.0

# Trading
pybit==5.7.0
ccxt==4.4.0

# Data
yfinance==0.2.45
pandas==2.2.3
numpy==1.26.4
ta-lib==0.4.32  # Requires C lib install
arch==7.0.0     # GARCH
scipy==1.14.1

# Backtest
vectorbt==0.26.2

# LLM
openai==1.51.0  # Compatible client for OpenRouter
tiktoken==0.8.0

# Templating
jinja2==3.1.4

# Scheduling
apscheduler==3.10.4

# Utils
tenacity==9.0.0
loguru==0.7.2
rich==13.9.0

# Testing
pytest==8.3.0
pytest-asyncio==0.24.0
httpx==0.27.0
```

---

## 📦 Dependencies (Frontend)

`frontend/package.json`:

```json
{
  "name": "hydra-frontend",
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-router-dom": "^6.27.0",
    "zustand": "^5.0.0",
    "axios": "^1.7.7",
    "framer-motion": "^11.11.0",
    "lightweight-charts": "^4.2.0",
    "lucide-react": "^0.451.0",
    "recharts": "^2.13.0",
    "clsx": "^2.1.1",
    "tailwind-merge": "^2.5.0",
    "date-fns": "^4.1.0"
  },
  "devDependencies": {
    "@types/react": "^18.3.0",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.0",
    "typescript": "^5.6.0",
    "tailwindcss": "^3.4.0",
    "autoprefixer": "^10.4.0",
    "postcss": "^8.4.0",
    "vite": "^5.4.0"
  }
}
```

---

## 🐳 Docker Compose

`docker-compose.yml`:

```yaml
version: '3.9'

services:
  postgres:
    image: timescale/timescaledb:latest-pg16
    container_name: hydra-postgres
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-hydra}
      POSTGRES_USER: ${POSTGRES_USER:-hydra}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-changeme}
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    container_name: hydra-redis
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

  backend:
    build:
      context: .
      dockerfile: Dockerfile.backend
    container_name: hydra-backend
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
    ports:
      - "8000:8000"
    volumes:
      - ./hydra:/app/hydra
      - ./prompts:/app/prompts
      - ./config.yaml:/app/config.yaml
    command: uvicorn hydra.api.main:app --host 0.0.0.0 --port 8000 --reload

  worker:
    build:
      context: .
      dockerfile: Dockerfile.backend
    container_name: hydra-worker
    env_file: .env
    depends_on:
      - postgres
      - redis
    volumes:
      - ./hydra:/app/hydra
      - ./prompts:/app/prompts
      - ./config.yaml:/app/config.yaml
    command: python -m hydra.core.scheduler

  frontend:
    build:
      context: ./frontend
      dockerfile: ../Dockerfile.frontend
    container_name: hydra-frontend
    ports:
      - "3000:3000"
    volumes:
      - ./frontend/src:/app/src
    environment:
      VITE_API_URL: http://localhost:8000

volumes:
  postgres_data:
  redis_data:
```
