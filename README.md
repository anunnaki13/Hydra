# HYDRA Trading System — Blueprint untuk Claude Code

> **Untuk Claude Code di VPS:** Ini adalah blueprint lengkap untuk membangun sistem trading multi-agent dengan debate mechanism. Baca file ini dulu, lalu lanjut ke `docs/` sesuai urutan.

---

## 🎯 Apa yang akan dibangun

**HYDRA** (Hybrid Debate-Research Agent) — sistem otomasi trading Bybit yang menggabungkan:

1. **MiroFish-style sentiment swarm** — 20-50 simulated trader personas bereaksi terhadap berita untuk dapatkan "market mood"
2. **TradingAgents-style debate** — Bull vs Bear researcher debat 2-3 ronde
3. **Risk Manager** — challenge skenario worst case
4. **Trader Decision Agent** — synthesize seluruh debate → final call

Semua agent powered by **OpenRouter** dengan strategi free-tier-first untuk budget < $5/hari.

---

## 📋 Spesifikasi Teknis Final

| Aspek | Pilihan | Catatan |
|---|---|---|
| **Trading Frequency** | 4 jam cycle (6 cycle/hari) | Intraday strategy |
| **Database** | PostgreSQL + TimescaleDB | Time-series untuk OHLCV + audit log |
| **Exchange** | Bybit (DEMO/Testnet dulu) | API key sudah tersedia |
| **LLM Provider** | OpenRouter (multi-model) | Free models priority |
| **Backend** | FastAPI + Python 3.11+ | Async-first |
| **Frontend** | React + Tailwind + Framer Motion | Cyberpunk/TRON aesthetic |
| **Cache/Queue** | Redis | Rate limiting, task queue |
| **Deploy** | Docker Compose | VPS-ready |

---

## 📁 Struktur Dokumentasi

Baca file `.md` ini dengan urutan:

1. **`docs/01-ARCHITECTURE.md`** — Arsitektur sistem, data flow, layer breakdown
2. **`docs/02-PROJECT-STRUCTURE.md`** — Folder & file structure lengkap
3. **`docs/03-DATABASE-SCHEMA.md`** — PostgreSQL + TimescaleDB schema
4. **`docs/04-LLM-ROUTING.md`** — OpenRouter strategy, model fallback chain
5. **`docs/05-AGENT-PROMPTS.md`** — Template prompt untuk setiap agent
6. **`docs/06-DATA-PIPELINE.md`** — Bybit, news, macro data ingestion
7. **`docs/07-DEBATE-MECHANISM.md`** — Logic debate, synthesis decision
8. **`docs/08-EXECUTION-LAYER.md`** — Position sizing, paper trading, safety rules
9. **`docs/09-DESIGN-SYSTEM.md`** — Cyberpunk UI design tokens & components
10. **`docs/10-FRONTEND-PAGES.md`** — Halaman dashboard, routing, state management
11. **`docs/11-ROADMAP.md`** — Implementation roadmap minggu 1-4
12. **`docs/12-DEPLOYMENT.md`** — Docker compose, VPS setup, env vars

---

## ⚡ Quick Start untuk Claude Code

```bash
# 1. Clone struktur project (file akan dibuat sesuai docs/02)
mkdir -p hydra-trading && cd hydra-trading

# 2. Setup Python environment
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. Setup database
docker compose up -d postgres redis

# 4. Run migrations
alembic upgrade head

# 5. Test connections
python -m hydra.diagnostic

# 6. Start dev server (backend + frontend)
docker compose up
```

---

## 🔑 Required Environment Variables

```bash
# Bybit (DEMO)
BYBIT_API_KEY=xxx
BYBIT_API_SECRET=xxx
BYBIT_TESTNET=true

# OpenRouter
OPENROUTER_API_KEY=xxx
OPENROUTER_REFERER=https://hydra.local
OPENROUTER_TITLE=HYDRA Trading

# Database
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=hydra
POSTGRES_USER=hydra
POSTGRES_PASSWORD=changeme

# Redis
REDIS_URL=redis://localhost:6379/0

# News APIs (optional but recommended)
CRYPTOPANIC_API_KEY=xxx
FRED_API_KEY=xxx

# App config
APP_ENV=development
LOG_LEVEL=INFO
TRADING_CYCLE_HOURS=4
PAPER_TRADING=true
```

---

## 🎨 Filosofi Design

- **Cyberpunk minimal** — bukan norak, tetap professional
- **Dark first** — interface utama dark mode, ada accent neon (cyan/magenta) tapi sparingly
- **Information dense** — banyak data terlihat sekaligus, tapi well-organized
- **Real-time feel** — animation halus untuk indicate liveness
- **Glassmorphism subtle** — di card panels, bukan over-the-top

Detail di `docs/09-DESIGN-SYSTEM.md`.

---

## ⚠️ Important Notes for Claude Code

1. **Jangan generate dummy data** — semua agent harus pakai data real dari Bybit/news API
2. **Paper trading wajib dulu** — jangan aktifkan real trading sebelum 2 minggu paper trading sukses
3. **Audit log critical** — setiap debate harus tersimpan lengkap untuk post-mortem
4. **Free model rotation** — implement fallback chain, jangan hardcode 1 model
5. **Async everywhere** — FastAPI + asyncio, bukan blocking calls
6. **Type hints lengkap** — Pydantic models untuk semua I/O
7. **Test sebelum deploy** — minimal pytest untuk core logic (debate orchestrator, position sizer)

---

## 🚦 Status Checklist

Track progress dengan file `PROGRESS.md` di root project setelah setup:

- [ ] Phase 1: Foundation (data layer, LLM router)
- [ ] Phase 2: Analyst team (4 specialists)
- [ ] Phase 3: Debate mechanism + decision
- [ ] Phase 4: MiroFish swarm + paper trading
- [ ] Phase 5: Frontend dashboard
- [ ] Phase 6: Backtesting & validation
- [ ] Phase 7: Production deployment
