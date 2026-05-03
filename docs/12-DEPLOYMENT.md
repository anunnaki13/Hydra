# 12 — Deployment & Operations

## 🎯 Target Environment

VPS Linux (Ubuntu 22.04+ recommended), 4GB RAM minimum, 8GB recommended.

```
┌──────────────────────────────────────┐
│         VPS (Ubuntu 22.04)           │
│                                      │
│  ┌──────────┐    ┌──────────────┐    │
│  │  Nginx   │◄───┤  HTTPS:443   │    │
│  │  (proxy) │    │  Let's Encrypt│   │
│  └─────┬────┘    └──────────────┘    │
│        │                             │
│  ┌─────▼─────────────────────────┐   │
│  │  Docker Compose stack         │   │
│  │  ┌────────┐  ┌────────────┐   │   │
│  │  │ Backend│  │ Frontend   │   │   │
│  │  │ (api)  │  │ (static)   │   │   │
│  │  └────────┘  └────────────┘   │   │
│  │  ┌────────┐  ┌────────────┐   │   │
│  │  │ Worker │  │ Postgres + │   │   │
│  │  │(sched) │  │ TimescaleDB│   │   │
│  │  └────────┘  └────────────┘   │   │
│  │  ┌────────┐                   │   │
│  │  │ Redis  │                   │   │
│  │  └────────┘                   │   │
│  └───────────────────────────────┘   │
└──────────────────────────────────────┘
```

---

## 🔧 Initial VPS Setup

### Step 1: Server hardening

```bash
# Login as root, create non-root user
adduser hydra
usermod -aG sudo hydra
su - hydra

# SSH key setup (do this from local machine)
ssh-copy-id hydra@your-vps-ip

# Disable password auth
sudo nano /etc/ssh/sshd_config
# Set: PasswordAuthentication no
# Set: PermitRootLogin no
sudo systemctl restart ssh

# Firewall
sudo ufw allow OpenSSH
sudo ufw allow 80
sudo ufw allow 443
sudo ufw enable

# Fail2ban
sudo apt update && sudo apt install -y fail2ban
sudo systemctl enable fail2ban
```

### Step 2: Install Docker

```bash
# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker hydra

# Install Docker Compose plugin
sudo apt install -y docker-compose-plugin

# Verify
docker --version
docker compose version
```

### Step 3: Install Nginx + Certbot

```bash
sudo apt install -y nginx certbot python3-certbot-nginx
```

### Step 4: Clone project

```bash
cd ~
git clone <your-repo> hydra-trading
cd hydra-trading
```

---

## 🐳 Production Docker Compose

`docker-compose.prod.yml`:

```yaml
version: '3.9'

services:
  postgres:
    image: timescale/timescaledb:latest-pg16
    container_name: hydra-postgres
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./backups:/backups
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER"]
      interval: 10s
      timeout: 5s
      retries: 5
    # Don't expose to host in production - only internal
    # ports:
    #   - "5432:5432"
    networks:
      - hydra-net

  redis:
    image: redis:7-alpine
    container_name: hydra-redis
    restart: unless-stopped
    command: redis-server --appendonly yes --requirepass ${REDIS_PASSWORD}
    volumes:
      - redis_data:/data
    networks:
      - hydra-net

  backend:
    build:
      context: .
      dockerfile: Dockerfile.backend
    container_name: hydra-backend
    restart: unless-stopped
    env_file: .env.prod
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
    volumes:
      - ./hydra:/app/hydra:ro
      - ./prompts:/app/prompts:ro
      - ./config.yaml:/app/config.yaml:ro
      - ./logs:/app/logs
    command: uvicorn hydra.api.main:app --host 0.0.0.0 --port 8000 --workers 2
    networks:
      - hydra-net
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  worker:
    build:
      context: .
      dockerfile: Dockerfile.backend
    container_name: hydra-worker
    restart: unless-stopped
    env_file: .env.prod
    depends_on:
      - postgres
      - redis
    volumes:
      - ./hydra:/app/hydra:ro
      - ./prompts:/app/prompts:ro
      - ./config.yaml:/app/config.yaml:ro
      - ./logs:/app/logs
    command: python -m hydra.core.scheduler
    networks:
      - hydra-net

  monitor:
    build:
      context: .
      dockerfile: Dockerfile.backend
    container_name: hydra-monitor
    restart: unless-stopped
    env_file: .env.prod
    depends_on:
      - postgres
      - redis
    volumes:
      - ./hydra:/app/hydra:ro
      - ./logs:/app/logs
    command: python -m hydra.execution.monitor
    networks:
      - hydra-net

  frontend:
    build:
      context: ./frontend
      dockerfile: ../Dockerfile.frontend.prod
    container_name: hydra-frontend
    restart: unless-stopped
    networks:
      - hydra-net

volumes:
  postgres_data:
  redis_data:

networks:
  hydra-net:
    driver: bridge
```

---

## 📄 Dockerfiles

`Dockerfile.backend`:

```dockerfile
FROM python:3.11-slim

# Install system deps untuk TA-Lib
RUN apt-get update && apt-get install -y \
    build-essential \
    wget \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install TA-Lib C library
RUN wget http://prdownloads.sourceforge.net/ta-lib/ta-lib-0.4.0-src.tar.gz && \
    tar -xzf ta-lib-0.4.0-src.tar.gz && \
    cd ta-lib && \
    ./configure --prefix=/usr && \
    make && \
    make install && \
    cd .. && \
    rm -rf ta-lib ta-lib-0.4.0-src.tar.gz

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY hydra ./hydra
COPY prompts ./prompts
COPY config.yaml ./

EXPOSE 8000

CMD ["uvicorn", "hydra.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`Dockerfile.frontend.prod`:

```dockerfile
# Build stage
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# Serve stage
FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx-frontend.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

---

## 🔐 Production Environment Variables

`.env.prod`:

```bash
# ===== App =====
APP_ENV=production
LOG_LEVEL=INFO
TRADING_CYCLE_HOURS=4

# ===== Trading Mode =====
PAPER_TRADING=true
LIVE_TRADING_ENABLED=false  # Keep false until 30 days paper success

# ===== Bybit (Demo) =====
BYBIT_API_KEY=xxx
BYBIT_API_SECRET=xxx
BYBIT_TESTNET=false
BYBIT_DEMO=true

# ===== OpenRouter =====
OPENROUTER_API_KEY=xxx
OPENROUTER_REFERER=https://hydra.yourdomain.com
OPENROUTER_TITLE=HYDRA Trading

# ===== Database =====
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=hydra
POSTGRES_USER=hydra
POSTGRES_PASSWORD=<generate-strong-password>

# ===== Redis =====
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=<generate-strong-password>
REDIS_URL=redis://default:${REDIS_PASSWORD}@redis:6379/0

# ===== News APIs =====
CRYPTOPANIC_API_KEY=xxx
FRED_API_KEY=xxx

# ===== Telegram Alerts =====
TELEGRAM_BOT_TOKEN=xxx
TELEGRAM_CHAT_ID=xxx

# ===== Budget =====
DAILY_BUDGET_USD=5.00
ALERT_BUDGET_THRESHOLD_USD=4.00
```

⚠️ **Generate password:**
```bash
openssl rand -base64 32
```

---

## 🌐 Nginx Configuration

`/etc/nginx/sites-available/hydra`:

```nginx
upstream backend {
    server 127.0.0.1:8000;
}

upstream frontend {
    server 127.0.0.1:3000;
}

server {
    listen 80;
    server_name hydra.yourdomain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name hydra.yourdomain.com;

    # SSL config (will be filled by certbot)
    ssl_certificate /etc/letsencrypt/live/hydra.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/hydra.yourdomain.com/privkey.pem;
    
    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "no-referrer-when-downgrade" always;
    add_header Strict-Transport-Security "max-age=31536000" always;
    
    client_max_body_size 10M;

    # Frontend (React SPA)
    location / {
        proxy_pass http://frontend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Backend API
    location /api/ {
        proxy_pass http://backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    # WebSocket
    location /ws/ {
        proxy_pass http://backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 86400s;
    }
}
```

Enable and SSL:

```bash
sudo ln -s /etc/nginx/sites-available/hydra /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx

# SSL via Let's Encrypt
sudo certbot --nginx -d hydra.yourdomain.com
```

---

## 🚀 Deploy Commands

```bash
# First time deploy
cd ~/hydra-trading

# Setup environment
cp .env.example .env.prod
nano .env.prod  # Fill in values

# Build & start
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d

# Run migrations
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head

# Seed personas
docker compose -f docker-compose.prod.yml exec backend python scripts/seed_personas.py

# Check logs
docker compose -f docker-compose.prod.yml logs -f backend
```

---

## 🔄 Update Workflow

```bash
# Pull latest code
git pull origin main

# Rebuild affected services
docker compose -f docker-compose.prod.yml build backend worker frontend

# Run new migrations (if any)
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head

# Rolling restart
docker compose -f docker-compose.prod.yml up -d --no-deps --build backend worker frontend
```

---

## 💾 Backup Strategy

### Daily Postgres backup

`scripts/backup-postgres.sh`:

```bash
#!/bin/bash
BACKUP_DIR="/home/hydra/hydra-trading/backups"
DATE=$(date +%Y%m%d-%H%M%S)
BACKUP_FILE="$BACKUP_DIR/hydra-$DATE.sql.gz"

mkdir -p "$BACKUP_DIR"

docker compose -f /home/hydra/hydra-trading/docker-compose.prod.yml \
    exec -T postgres pg_dump -U hydra hydra | gzip > "$BACKUP_FILE"

# Keep only last 14 backups
find "$BACKUP_DIR" -name "hydra-*.sql.gz" -type f -mtime +14 -delete

echo "Backup completed: $BACKUP_FILE"
```

Cron:

```bash
chmod +x scripts/backup-postgres.sh
crontab -e
# Add:
0 2 * * * /home/hydra/hydra-trading/scripts/backup-postgres.sh >> /var/log/hydra-backup.log 2>&1
```

### Optional: rsync backup ke external storage

```bash
# rsync ke external server / S3
rsync -avz --delete /home/hydra/hydra-trading/backups/ user@backup-server:/backups/hydra/
```

---

## 📊 Monitoring & Alerts

### Health check endpoint

`hydra/api/routes/system.py`:

```python
from fastapi import APIRouter, HTTPException
from hydra.data.storage import check_db_health
from hydra.memory.short_term import check_redis_health
from hydra.data.bybit_client import BybitClient
import httpx

router = APIRouter(prefix="/api/system")


@router.get("/health")
async def health():
    checks = {}
    
    # Database
    try:
        await check_db_health()
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e}"
    
    # Redis
    try:
        await check_redis_health()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {e}"
    
    # Bybit
    try:
        bybit = BybitClient()
        await bybit.get_wallet_balance()
        checks["bybit"] = "ok"
    except Exception as e:
        checks["bybit"] = f"error: {e}"
    
    # OpenRouter
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get("https://openrouter.ai/api/v1/models", timeout=5)
            checks["openrouter"] = "ok" if r.status_code == 200 else "error"
    except Exception as e:
        checks["openrouter"] = f"error: {e}"
    
    all_ok = all(v == "ok" for v in checks.values())
    if not all_ok:
        raise HTTPException(status_code=503, detail=checks)
    
    return {"status": "ok", "checks": checks}
```

### Telegram bot for alerts

`hydra/utils/telegram.py`:

```python
import os
import httpx
from loguru import logger


async def send_telegram(message: str, parse_mode: str = "Markdown"):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    
    if not token or not chat_id:
        logger.warning("Telegram not configured")
        return
    
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    async with httpx.AsyncClient() as client:
        try:
            await client.post(url, json={
                "chat_id": chat_id,
                "text": message,
                "parse_mode": parse_mode,
            }, timeout=10)
        except Exception as e:
            logger.error(f"Telegram send failed: {e}")
```

Use untuk:

```python
# After trade execution
await send_telegram(f"🟢 *TRADE OPENED*\n"
                    f"Symbol: `{symbol}`\n"
                    f"Side: `{side}`\n"
                    f"Entry: `${entry}`\n"
                    f"Confidence: `{confidence:.2f}`")

# After trade close
await send_telegram(f"🏁 *TRADE CLOSED*\n"
                    f"Symbol: `{symbol}`\n"
                    f"PnL: `{pnl_pct:+.2f}%`\n"
                    f"Duration: `{duration_min}m`")

# Daily summary (cron at 23:59)
await send_telegram(f"📊 *DAILY SUMMARY*\n"
                    f"Trades: `{count}`\n"
                    f"PnL: `${pnl:+.2f}` (`{pnl_pct:+.2f}%`)\n"
                    f"Win rate: `{win_rate*100:.1f}%`\n"
                    f"LLM cost: `${llm_cost:.2f}`")
```

### Uptime monitoring

Setup di [uptimerobot.com](https://uptimerobot.com) — monitor:
- `https://hydra.yourdomain.com/api/system/health` setiap 5 menit
- Alert via email/Telegram saat down

---

## 🚨 Emergency Procedures

### Stop all trading immediately

```bash
# Set flag in Redis
docker compose -f docker-compose.prod.yml exec redis \
    redis-cli -a "$REDIS_PASSWORD" SET system:trading_enabled 0

# Or stop worker entirely
docker compose -f docker-compose.prod.yml stop worker
```

### Close all open positions

```bash
docker compose -f docker-compose.prod.yml exec backend \
    python -m scripts.emergency_close_all
```

### Restart everything

```bash
docker compose -f docker-compose.prod.yml restart
```

### View logs

```bash
# All services
docker compose -f docker-compose.prod.yml logs -f

# Specific service, last 100 lines
docker compose -f docker-compose.prod.yml logs --tail=100 worker

# Filter for errors
docker compose -f docker-compose.prod.yml logs backend | grep ERROR
```

---

## 📈 Operational Checklist (Daily)

- [ ] Check Telegram daily summary
- [ ] Verify open positions look reasonable
- [ ] Check LLM cost (`/api/analytics/cost-today`)
- [ ] Verify backup completed (check `backups/` folder)
- [ ] Spot check 1-2 recent debate transcripts (sanity)

## 📊 Operational Checklist (Weekly)

- [ ] Review weekly performance metrics
- [ ] Check disk space usage
- [ ] Update postgres / redis if security patches available
- [ ] Review error logs untuk pattern
- [ ] Verify SSL cert masih valid (auto-renews via certbot)

## 🔒 Security Checklist (Monthly)

- [ ] Rotate API keys (OpenRouter, CryptoPanic)
- [ ] Review fail2ban logs
- [ ] Update VPS packages: `sudo apt update && sudo apt upgrade`
- [ ] Backup `.env.prod` to encrypted offsite location
- [ ] Test restore from backup (separate environment)

---

## 🎓 Final Notes

1. **Paper trading minimum 30 hari** sebelum considering live trading
2. **Live trading start dengan capital kecil** ($100-500), increase gradually
3. **Always have emergency stop accessible** dari mobile
4. **Monitor budget daily** — set hard cap di OpenRouter dashboard juga
5. **Backup `.env.prod` securely** — kehilangan ini = kehilangan akses
6. **Document every config change** di git commits
