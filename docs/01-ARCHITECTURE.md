# 01 — Architecture

## 🏗️ System Overview

HYDRA mengadopsi arsitektur **layered + event-driven** dengan 5 layer utama:

```
┌─────────────────────────────────────────────────────────┐
│  LAYER 5: EXECUTION                                     │
│  Position Sizer → Bybit Executor → Audit Logger         │
└─────────────────────────────────────────────────────────┘
                          ▲
┌─────────────────────────────────────────────────────────┐
│  LAYER 4: DECISION SYNTHESIS                            │
│  Bull ⇆ Bear (debate) → Risk Manager → Trader Decision  │
└─────────────────────────────────────────────────────────┘
                          ▲
┌─────────────────────────────────────────────────────────┐
│  LAYER 3: ANALYST TEAM (parallel)                       │
│  Technical | Quant | Sentiment | Macro                  │
└─────────────────────────────────────────────────────────┘
                          ▲
┌─────────────────────────────────────────────────────────┐
│  LAYER 2: SENTIMENT SWARM (MiroFish-style)              │
│  20-50 personas react to news → mood aggregation        │
└─────────────────────────────────────────────────────────┘
                          ▲
┌─────────────────────────────────────────────────────────┐
│  LAYER 1: DATA INGESTION                                │
│  Bybit WS/REST | News API | Macro feeds | On-chain      │
└─────────────────────────────────────────────────────────┘
```

---

## 🔄 Trading Cycle Flow (4 jam interval)

Setiap 4 jam, scheduler trigger pipeline berikut:

### Step 1: Data Refresh (~30 detik)
- Pull OHLCV terbaru dari Bybit (1m, 5m, 15m, 1h, 4h timeframes)
- Pull funding rate, open interest, top liquidations 24h
- Pull news headlines 4 jam terakhir dari CryptoPanic
- Pull macro data: DXY, SPX, Gold (yfinance)
- Pull on-chain metrics (Coinglass long/short ratio, exchange flows)
- Simpan semua ke TimescaleDB

### Step 2: Sentiment Swarm Simulation (~2 menit)
- Load 30 trader personas (defined in `swarm/personas.py`)
- Setiap persona dapat input: 5-10 news terbaru + price action 4h
- Setiap persona output: `{action: long|short|neutral, conviction: 0-1, reasoning: str}`
- Aggregate: panic_index, greed_index, conviction_avg, action_distribution
- Pakai free model: `meta-llama/llama-3.3-70b-instruct:free` rotated dengan `qwen-2.5-72b:free`

### Step 3: Analyst Team (parallel, ~1 menit total)
4 analyst jalan parallel via `asyncio.gather()`:

**Technical Analyst:**
- Input: OHLCV 4 timeframes, current price
- Compute: RSI, MACD, Bollinger Bands, EMA cross, S/R levels
- Output JSON: `{trend, momentum, volatility, key_levels, signal_strength}`

**Quant Analyst:**
- Input: 200-period historical data
- Compute: GARCH(1,1) volatility, Z-score vs MA, Hurst exponent, rolling correlation BTC-Alt
- Output JSON: `{vol_regime, mean_reversion_signal, regime_change_prob, statistical_edge}`

**Sentiment Analyst:**
- Input: Swarm output + raw news headlines + funding rate
- Aggregate sentiment scores ke composite metric
- Output JSON: `{sentiment_score: -1 to 1, dominant_narrative, fear_greed, conviction}`

**Macro Analyst:**
- Input: DXY, SPX, Gold, BTC dominance, US10Y
- Compute correlations, identify regime (risk-on/off)
- Output JSON: `{macro_regime, btc_correlation_dxy, risk_appetite, narrative}`

### Step 4: Debate (sequential, ~3 menit)
- **Round 1**: Bull researcher build thesis dari analyst output → Bear researcher counter
- **Round 2**: Bull rebut counter Bear → Bear rebut Bull
- **Round 3** (optional, jika belum konvergen): Final round
- Setiap researcher punya akses ke:
  - Output 4 analyst
  - Swarm sentiment
  - Argumen lawan dari ronde sebelumnya
  - Historical performance (last 20 trades dari memory)

### Step 5: Risk Manager Review (~1 menit)
- Input: Full debate transcript
- Tugas:
  - Identify potential loss scenarios
  - Calculate max acceptable position size
  - Recommend SL/TP levels
  - Veto trade jika risk/reward < 1.5
- Output JSON: `{approved: bool, max_size_pct, sl_price, tp_price, risk_score}`

### Step 6: Trader Decision Agent (~1 menit)
- Input: Debate + risk assessment + portfolio state
- Output final decision JSON:
```json
{
  "action": "LONG|SHORT|HOLD",
  "symbol": "BTCUSDT",
  "size_pct": 0.05,
  "leverage": 3,
  "entry_price": 67500,
  "stop_loss": 66200,
  "take_profit": [69500, 71000, 73000],
  "confidence": 0.72,
  "reasoning_summary": "...",
  "key_risks": ["...", "..."]
}
```

### Step 7: Execution
- **Safety check** (deterministic, NOT LLM):
  - Confidence > 0.65?
  - Position size <= 10% equity?
  - Leverage <= 5x?
  - Total open positions < 3?
  - No conflicting position pada symbol?
- Jika lolos → execute via Bybit testnet/demo API
- Simpan full transcript ke `debate_logs` table

---

## 🧩 Component Interaction Diagram

```
                    ┌──────────────┐
                    │  Scheduler   │
                    │  (APScheduler)│
                    └──────┬───────┘
                           │ trigger every 4h
                           ▼
                    ┌──────────────┐
                    │ Orchestrator │◄────┐
                    └──────┬───────┘     │
                           │             │
              ┌────────────┼────────────┐│
              ▼            ▼            ▼│
        ┌─────────┐ ┌──────────┐ ┌──────────┐
        │ Data    │ │  Swarm   │ │ Analysts │
        │ Refresh │ │Simulation│ │ (4 paral)│
        └────┬────┘ └─────┬────┘ └─────┬────┘
             │            │            │
             ▼            ▼            ▼
        ┌──────────────────────────────┐
        │       TimescaleDB            │
        └──────────────┬───────────────┘
                       │
                       ▼
                ┌──────────────┐
                │   Debate     │
                │ Bull ⇆ Bear  │
                └──────┬───────┘
                       ▼
                ┌──────────────┐
                │ Risk Manager │
                └──────┬───────┘
                       ▼
                ┌──────────────┐
                │   Trader     │
                │   Decision   │
                └──────┬───────┘
                       ▼
                ┌──────────────┐
                │   Safety     │
                │   Gates      │
                └──────┬───────┘
                       ▼
                ┌──────────────┐
                │ Bybit Demo   │ ───► Audit Log
                │  Executor    │
                └──────────────┘
```

---

## 🔌 External Services

| Service | Purpose | Free Tier? | Backup |
|---|---|---|---|
| Bybit API | Trading + market data | ✅ Demo unlimited | - |
| OpenRouter | LLM gateway | ⚠️ Free models w/ rate limit | Direct DeepSeek/Gemini |
| CryptoPanic | News headlines | ✅ 200 req/day | RSS feeds |
| yfinance | Macro (DXY, SPX) | ✅ Unlimited | Stooq |
| FRED API | Fed rates, CPI | ✅ Unlimited | - |
| Coinglass | Long/short, OI | ⚠️ Limited free | Bybit own data |

---

## ⚙️ Configuration Strategy

Semua config di-manage via:
1. **`.env`** — secrets, API keys
2. **`config.yaml`** — model routing, agent params, trading rules
3. **Pydantic Settings** — load + validate

Contoh `config.yaml`:

```yaml
trading:
  cycle_hours: 4
  symbols:
    - BTCUSDT
    - ETHUSDT
  max_positions: 3
  max_leverage: 5
  max_position_pct: 0.10
  min_confidence: 0.65

llm:
  routing:
    swarm: "meta-llama/llama-3.3-70b-instruct:free"
    analyst: "google/gemini-2.5-flash-lite"
    debater: "deepseek/deepseek-chat-v3.1:free"
    risk_manager: "deepseek/deepseek-r1:free"
    trader: "anthropic/claude-haiku-4.5"
  fallback_chain:
    - "deepseek/deepseek-chat-v3.1:free"
    - "qwen/qwen-2.5-72b-instruct:free"
    - "meta-llama/llama-3.3-70b-instruct:free"
  max_retries: 3
  timeout_seconds: 60

debate:
  rounds: 2
  convergence_threshold: 0.8
  max_tokens_per_message: 1500

swarm:
  num_personas: 30
  personas_file: "swarm/personas.json"

risk:
  min_rr_ratio: 1.5
  max_drawdown_pct: 0.15
  cooldown_after_loss_hours: 8
```

---

## 🧠 Memory & Learning

HYDRA punya 3 jenis memory:

1. **Short-term** (Redis, TTL 24h)
   - Recent prices, indicators
   - Active debate context
   - Rate limit counters

2. **Mid-term** (PostgreSQL)
   - Last 100 trades + outcomes
   - Last 50 debate transcripts
   - Performance metrics per agent

3. **Long-term** (PostgreSQL aggregated)
   - Win rate per market regime
   - Best performing prompt versions
   - Agent confidence calibration data

Trader Decision Agent BACA mid-term memory untuk konteks "apa yg saya pelajari minggu ini?" sebelum decide.
