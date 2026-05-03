# 11 — Implementation Roadmap

> **Untuk Claude Code di VPS:** Ikuti urutan ini. Selesaikan satu phase sebelum lanjut. Update `PROGRESS.md` di root setelah tiap milestone.

---

## 📅 Overview Timeline

| Phase | Durasi | Goal |
|---|---|---|
| 1. Foundation | 3-4 hari | Data layer + LLM router siap |
| 2. Analyst Team | 2-3 hari | 4 analyst agent + statistik |
| 3. Debate Mechanism | 3-4 hari | Bull/Bear/Risk/Trader chain |
| 4. Swarm + Paper Trading | 3-4 hari | MiroFish-style + Bybit demo trading |
| 5. Frontend Dashboard | 4-5 hari | UI cyberpunk lengkap |
| 6. Backtest & Validation | 2-3 hari | Replay historical, validate edge |
| 7. Production Deploy | 1-2 hari | Docker, monitoring, backup |

**Total: ~3-4 minggu** untuk MVP fully working.

---

## 🚀 PHASE 1: Foundation (Week 1, Day 1-4)

### Goal
Data flow end-to-end (Bybit → DB), LLM router with free model rotation working.

### Tasks

**Day 1 — Project setup**
- [ ] Initialize repo, create folder structure dari `02-PROJECT-STRUCTURE.md`
- [ ] Setup `pyproject.toml` / `requirements.txt`
- [ ] Setup `.env.example` dan `config.yaml`
- [ ] Setup Pydantic Settings loader (`hydra/config.py`)
- [ ] Setup logging dengan loguru (`hydra/utils/logging_setup.py`)
- [ ] Setup Docker Compose: postgres + redis + backend stub

**Day 2 — Database**
- [ ] Buat `alembic/` migration dengan schema dari `03-DATABASE-SCHEMA.md`
- [ ] Setup SQLAlchemy async session manager (`hydra/data/storage.py`)
- [ ] Buat ORM models (`hydra/data/models.py`)
- [ ] Test: insert dummy data, query back
- [ ] Setup TimescaleDB hypertables + retention policies

**Day 3 — Bybit + News + Macro client**
- [ ] Implement `BybitClient` (`hydra/data/bybit_client.py`) dengan:
  - [ ] `get_kline()` untuk multiple timeframes
  - [ ] `get_ticker()`, `get_funding_rate()`, `get_open_interest()`
  - [ ] `get_wallet_balance()`, `get_positions()`
  - [ ] `place_order()`, `close_position()` (jangan execute dulu, just test connection)
- [ ] Implement `NewsClient` dengan CryptoPanic + RSS fallback
- [ ] Implement `MacroClient` dengan yfinance + FRED
- [ ] Test: fetch real BTCUSDT 4h data, save ke DB

**Day 4 — LLM Router**
- [ ] Implement `OpenRouterClient` (`hydra/llm/openrouter.py`)
- [ ] Implement `LLMRouter` dengan fallback chain (`hydra/llm/router.py`)
- [ ] Setup Redis-based rate limit tracking
- [ ] Implement Jinja2 prompt loader (`hydra/llm/prompt_loader.py`)
- [ ] Implement JSON parser dengan validation (`hydra/llm/parsers.py`)
- [ ] Test: panggil 5 free models in rotation, verify all work
- [ ] Test: trigger fallback (force first model fail), verify chain works

### Phase 1 Acceptance Criteria
✅ `python -m hydra.diagnostic` runs cleanly  
✅ Bybit demo connection success  
✅ Postgres + Redis healthy  
✅ Free model call works dengan fallback  
✅ Data tersimpan di TimescaleDB  

---

## 📊 PHASE 2: Analyst Team (Week 1-2, Day 5-7)

### Goal
4 analyst agents producing structured JSON output dari real data.

### Tasks

**Day 5 — Statistics module**
- [ ] Implement `hydra/stats/indicators.py` (TA-Lib wrappers)
  - [ ] RSI, MACD, EMA, Bollinger Bands, ATR
- [ ] Implement `hydra/stats/volatility.py`
  - [ ] GARCH(1,1) fitting dengan `arch` library
  - [ ] Realized volatility
- [ ] Implement `hydra/stats/correlation.py`
  - [ ] Rolling Pearson dengan macro indicators
- [ ] Implement `hydra/stats/regime.py`
  - [ ] Hurst exponent
  - [ ] Z-score detection
- [ ] Test: compute all stats untuk BTCUSDT historical data, sanity check values

**Day 6 — Technical & Quant analysts**
- [ ] Buat `BaseAnalyst` abstract class (`hydra/analysts/base.py`)
- [ ] Implement `TechnicalAnalyst` (`hydra/analysts/technical.py`)
  - [ ] Format prompt dari template + indicators
  - [ ] Call LLM dengan structured output
  - [ ] Parse + validate JSON
- [ ] Implement `QuantAnalyst` (`hydra/analysts/quant.py`)
- [ ] Buat prompt templates `prompts/analysts/technical.j2`, `quant.j2`
- [ ] Test: jalankan dengan real data, verify output JSON valid

**Day 7 — Sentiment & Macro analysts**
- [ ] Implement `SentimentAnalyst` (`hydra/analysts/sentiment.py`)
- [ ] Implement `MacroAnalyst` (`hydra/analysts/macro.py`)
- [ ] Buat prompt templates `sentiment.j2`, `macro.j2`
- [ ] Test: jalankan keempat analyst paralel via `asyncio.gather()`
- [ ] Save outputs ke `agent_outputs` table
- [ ] Verify total time < 60 detik

### Phase 2 Acceptance Criteria
✅ 4 analyst run paralel < 60s  
✅ Setiap output valid JSON dengan schema benar  
✅ Cost per cycle < $0.01 (semua free models)  
✅ Audit log tersimpan lengkap  

---

## 🎭 PHASE 3: Debate Mechanism (Week 2, Day 8-11)

### Goal
Bull/Bear debate → Risk Manager → Trader Decision chain working end-to-end.

### Tasks

**Day 8 — Researcher agents**
- [ ] Implement `BullResearcher` agent
- [ ] Implement `BearResearcher` agent
- [ ] Buat prompt templates: `bull_round1.j2`, `bull_rebuttal.j2`, `bear_round1.j2`, `bear_rebuttal.j2`
- [ ] Test: berikan analyst output, verify Bull dan Bear punya argumen distinct

**Day 9 — Debate moderator**
- [ ] Implement `DebateModerator` (`hydra/debate/moderator.py`)
- [ ] Implement state machine untuk multi-round
- [ ] Implement convergence detection
- [ ] Test: full 2-round debate, verify rebuttals reference round 1 args

**Day 10 — Risk Manager**
- [ ] Implement `RiskManager` (`hydra/debate/risk_manager.py`)
- [ ] Implement hard limit enforcement (override LLM jika excess)
- [ ] Buat prompt template `risk_manager.j2`
- [ ] Test: scenario aggressive bull → verify risk manager caps size

**Day 11 — Trader Decision + Orchestrator**
- [ ] Implement `TraderDecisionAgent` (`hydra/debate/trader_decision.py`)
- [ ] Implement safety overrides (force HOLD jika veto)
- [ ] Buat prompt template `trader_decision.j2`
- [ ] Implement `CycleOrchestrator` (`hydra/core/orchestrator.py`)
- [ ] Setup APScheduler untuk trigger setiap 4 jam
- [ ] Test: full cycle end-to-end (data → swarm placeholder → analysts → debate → decision)
- [ ] Verify decision logged ke DB

### Phase 3 Acceptance Criteria
✅ Full cycle completes < 8 menit  
✅ Audit log tersimpan dengan full transcript  
✅ Cost per cycle < $0.05 (premium hanya untuk Trader Decision)  
✅ Safety overrides work (test dengan mock veto)  

---

## 🌊 PHASE 4: Swarm + Paper Trading (Week 2-3, Day 12-15)

### Goal
MiroFish-style swarm sentiment + paper trading di Bybit demo.

### Tasks

**Day 12 — Swarm personas**
- [ ] Buat `swarm/personas.json` dengan 30 persona
  - [ ] Distribusi: 30% retail, 30% pro, 20% whale, 10% macro, 10% MM
- [ ] Implement `SwarmSimulator` (`hydra/swarm/simulator.py`)
- [ ] Implement aggregator (`hydra/swarm/aggregator.py`)
  - [ ] panic_index, greed_index, action distribution
- [ ] Buat prompt template `prompts/swarm/persona_reaction.j2`
- [ ] Test: run swarm 30 personas paralel, total < 90 detik (free models)

**Day 13 — Integrate swarm ke Sentiment Analyst**
- [ ] Update `SentimentAnalyst` untuk consume swarm output
- [ ] Test: full cycle dengan swarm aktif
- [ ] Verify swarm reactions tersimpan ke `swarm_reactions` table

**Day 14 — Paper Executor**
- [ ] Implement `PaperExecutor` (`hydra/execution/paper_executor.py`)
- [ ] Implement `PositionSizer` (`hydra/execution/position_sizer.py`)
- [ ] Implement safety rules deterministik (`hydra/execution/safety_rules.py`)
- [ ] Implement portfolio tracker (`hydra/execution/portfolio.py`)
- [ ] Test: place dummy order di Bybit demo, verify ketranscan

**Day 15 — Position monitor**
- [ ] Implement `PositionMonitor` background task
- [ ] Implement TradeOutcome calculation saat position closed
- [ ] Implement post-mortem analysis (which agent was right?)
- [ ] Test: paper trade penuh — debat sampai eksekusi sampai close

### Phase 4 Acceptance Criteria
✅ 30 personas react < 90s, distribusi mood masuk akal  
✅ Paper trade executed di Bybit demo successfully  
✅ Position monitor detect SL/TP hits  
✅ Trade outcome saved dengan attribution per agent  
✅ End-to-end: 1 full cycle dari trigger sampai position open di Bybit  

---

## 🎨 PHASE 5: Frontend Dashboard (Week 3, Day 16-20)

### Goal
Cyberpunk UI lengkap untuk monitor sistem real-time.

### Tasks

**Day 16 — Setup + Design system**
- [ ] Initialize Vite React TypeScript project
- [ ] Setup Tailwind dengan config dari `09-DESIGN-SYSTEM.md`
- [ ] Setup CSS tokens dan animations
- [ ] Buat core UI components: `Card`, `LiveIndicator`, `NeonText`, `DataGrid`, `HexBackground`
- [ ] Setup Sidebar + Header layout

**Day 17 — Dashboard + Positions pages**
- [ ] Implement `Dashboard.tsx` dengan headline metrics
- [ ] Implement `PriceChart` component dengan lightweight-charts
- [ ] Implement `PositionCard` component
- [ ] Implement `Positions.tsx`
- [ ] Setup REST API endpoints di FastAPI (`/api/positions`, `/api/portfolio`)
- [ ] Test: data tersinkron real

**Day 18 — Live Debate page**
- [ ] Setup WebSocket endpoint `/ws/debate` di FastAPI
- [ ] Implement `useWebSocket` hook
- [ ] Implement `LiveDebate.tsx` dengan two-column bull vs bear
- [ ] Implement `ConfidenceMeter` component
- [ ] Test: trigger manual cycle, lihat debate live di UI

**Day 19 — Swarm visualizer**
- [ ] Implement `Swarm.tsx` dengan 30 dots animated
- [ ] Tooltip per persona dengan reasoning
- [ ] Color-coded by action (long/short/neutral)
- [ ] Glow intensity berdasarkan conviction
- [ ] Test: visual smooth dengan 30 reactions

**Day 20 — Analytics + History + System Control**
- [ ] Implement `Analytics.tsx` dengan recharts
  - [ ] Win rate radar chart per agent
  - [ ] Cumulative PnL line chart
  - [ ] PnL distribution histogram
- [ ] Implement `History.tsx` dengan filterable table
- [ ] Implement `SystemControl.tsx` dengan start/stop, manual trigger, emergency close
- [ ] Test: end-to-end UX flow

### Phase 5 Acceptance Criteria
✅ Dashboard menampilkan data real time  
✅ Live Debate menampilkan transcripts saat cycle running  
✅ Swarm visualizer keren tapi tidak laggy  
✅ Manual cycle trigger dari UI works  
✅ Mobile responsive (at least readable di tablet)  

---

## 📈 PHASE 6: Backtest & Validation (Week 4, Day 21-23)

### Goal
Validate sistem punya statistical edge sebelum trading lebih agresif.

### Tasks

**Day 21 — Backtest engine**
- [ ] Implement historical data backfill script (`scripts/backfill_data.py`)
- [ ] Backfill 6 bulan data BTCUSDT, ETHUSDT
- [ ] Implement replay mechanism (`backtest/replay.py`)
  - [ ] Run cycle dengan historical timestamp
  - [ ] Mock execution, calculate hypothetical PnL
- [ ] Implement reporting (`backtest/report.py`)

**Day 22 — Run backtest**
- [ ] Run 6 bulan backtest BTCUSDT (kira-kira 270 cycles)
- [ ] Compute metrics:
  - [ ] Total return %
  - [ ] Sharpe ratio
  - [ ] Max drawdown
  - [ ] Win rate
  - [ ] Avg win / avg loss
  - [ ] Profit factor
- [ ] Compare dengan buy-and-hold baseline

**Day 23 — Tune & validate**
- [ ] Identify weak setups dari backtest
- [ ] Tune confidence threshold, position sizing
- [ ] Re-run backtest, verify improvement
- [ ] Document expected performance untuk user

### Phase 6 Acceptance Criteria
✅ Backtest selesai 6 bulan data  
✅ Sharpe ratio > 1.0 (otherwise tune)  
✅ Max drawdown < 20%  
✅ Profit factor > 1.5  
✅ Beat buy-and-hold (atau setara dengan less drawdown)  

⚠️ **CRITICAL:** Jika backtest underperform, JANGAN deploy live. Iterate prompts dan strategy dulu.

---

## 🚀 PHASE 7: Production Deployment (Week 4, Day 24-25)

### Goal
Sistem live 24/7 di VPS, monitored, backed up.

### Tasks

**Day 24 — Production setup**
- [ ] Detail di `12-DEPLOYMENT.md`
- [ ] Setup production Docker compose
- [ ] Setup Nginx reverse proxy + SSL (Let's Encrypt)
- [ ] Setup systemd services
- [ ] Setup automated backups (postgres dump nightly ke S3/local)
- [ ] Setup log rotation

**Day 25 — Monitoring + alerts**
- [ ] Setup health check endpoints
- [ ] Setup uptime monitoring (UptimeRobot)
- [ ] Setup Telegram bot untuk alert:
  - [ ] Trade executed
  - [ ] Trade closed (W/L)
  - [ ] Daily PnL summary
  - [ ] Critical errors
  - [ ] Daily budget warning
- [ ] Run paper trading 1 minggu monitor closely

### Phase 7 Acceptance Criteria
✅ Sistem 24/7 di VPS  
✅ Auto-restart jika crash  
✅ Database backup harian  
✅ Telegram alerts functional  
✅ Paper trading 7 hari tanpa intervensi manual  

---

## 🎯 Post-MVP Improvements (Optional)

After 2 minggu paper trading sukses:

### Iteration 1: Multi-symbol
- Add ETHUSDT, SOLUSDT
- Cross-symbol correlation features

### Iteration 2: Advanced strategies
- Mean reversion vs momentum classifier
- Regime-specific prompt adjustments
- Trailing stop logic

### Iteration 3: Live trading consideration
- Paper trading > 30 hari profitable
- Sharpe > 1.5 sustained
- Start dengan capital kecil ($100-500)
- Gradually increase

### Iteration 4: ML enhancement
- Train classifier on historical debate features → trade outcome
- Predict cycle PnL before execution
- Use as confidence multiplier

---

## 📋 Daily Standup Checklist

For each working day, before pushing code:

- [ ] All new code has type hints
- [ ] All new functions have docstrings
- [ ] Pytest passing
- [ ] Manual smoke test (1 cycle end-to-end)
- [ ] No hardcoded API keys
- [ ] PROGRESS.md updated
- [ ] Commit message descriptive
