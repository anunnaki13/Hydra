import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncGenerator

import structlog
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Position, TradingCycle
from app.db.session import AsyncSessionLocal, engine
from app.execution.paper_executor import PaperExecutor
from app.llm.router import LLMRouter
from app.orchestrator import CycleOrchestrator
from app.scheduler import create_scheduler
from app.utils.redis_client import close_redis, get, get_redis

logger = structlog.get_logger(__name__)

_SWARM_CACHE_KEY = "hydra:swarm:latest"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()

    logger.info("startup.begin", symbol=settings.trading_symbol, paper_trading=settings.paper_trading)

    async with engine.begin() as conn:
        await conn.run_sync(lambda c: None)
    logger.info("startup.db_connected")

    redis = await get_redis()
    await redis.ping()
    logger.info("startup.redis_connected")

    scheduler = create_scheduler(app)
    scheduler.start()
    logger.info("startup.scheduler_started")

    yield

    logger.info("shutdown.begin")
    scheduler.shutdown(wait=False)
    await engine.dispose()
    await close_redis()
    logger.info("shutdown.complete")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="HYDRA Trading System",
        description="AI-powered crypto trading system",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", tags=["system"])
    async def health_check() -> dict:
        return {
            "status": "ok",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "symbol": settings.trading_symbol,
            "paper_trading": settings.paper_trading,
        }

    @app.get("/api/v1/analysts/run", tags=["analysts"], status_code=202)
    async def run_analysts() -> dict:
        return {"message": "analysts running"}

    @app.post("/api/v1/cycle/run", tags=["cycle"], status_code=200)
    async def run_cycle(symbol: str = settings.trading_symbol) -> dict[str, Any]:
        router = LLMRouter()
        try:
            async with AsyncSessionLocal() as session:
                orchestrator = CycleOrchestrator(router, session)
                decision = await orchestrator.run_cycle(symbol=symbol)
        finally:
            await router.aclose()

        return {
            "action": decision.action,
            "confidence": decision.confidence,
            "entry_price": decision.entry_price,
            "stop_loss_pct": decision.stop_loss_pct,
            "take_profit_pct": decision.take_profit_pct,
            "position_size_pct": decision.position_size_pct,
            "reasoning": decision.reasoning,
        }

    @app.get("/api/v1/cycle/latest", tags=["cycle"])
    async def get_latest_cycle() -> dict[str, Any]:
        async with AsyncSessionLocal() as session:
            stmt = (
                select(TradingCycle)
                .order_by(TradingCycle.created_at.desc())
                .limit(1)
            )
            result = await session.execute(stmt)
            cycle = result.scalar_one_or_none()

        if cycle is None:
            raise HTTPException(status_code=404, detail="No completed cycles found")

        return {
            "id": str(cycle.id),
            "symbol": cycle.symbol,
            "started_at": cycle.started_at.isoformat(),
            "completed_at": cycle.completed_at.isoformat() if cycle.completed_at else None,
            "final_action": cycle.final_action,
            "confidence": cycle.confidence,
            "status": cycle.status,
            "metadata": cycle.metadata_,
        }

    @app.get("/api/v1/swarm/latest", tags=["swarm"])
    async def get_latest_swarm() -> dict[str, Any]:
        # Pull from the most recent cycle's metadata; Redis cache is a fast path
        cached = await get(_SWARM_CACHE_KEY)
        if cached:
            try:
                return json.loads(cached)
            except json.JSONDecodeError:
                pass

        async with AsyncSessionLocal() as session:
            stmt = (
                select(TradingCycle)
                .where(TradingCycle.status == "completed")
                .order_by(TradingCycle.created_at.desc())
                .limit(1)
            )
            result = await session.execute(stmt)
            cycle = result.scalar_one_or_none()

        if cycle is None:
            raise HTTPException(status_code=404, detail="No completed cycles found")

        meta = cycle.metadata_ or {}
        swarm = meta.get("swarm")
        if not swarm:
            raise HTTPException(status_code=404, detail="No swarm data in latest cycle")

        return {"cycle_id": str(cycle.id), "completed_at": cycle.completed_at.isoformat(), **swarm}

    @app.get("/api/v1/positions", tags=["positions"])
    async def get_positions() -> list[dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            stmt = select(Position).where(Position.status == "open").order_by(Position.opened_at.desc())
            result = await session.execute(stmt)
            positions = list(result.scalars().all())

        return [
            {
                "id": str(p.id),
                "cycle_id": str(p.cycle_id),
                "symbol": p.symbol,
                "side": p.side,
                "entry_price": float(p.entry_price) if p.entry_price is not None else None,
                "size": float(p.size) if p.size is not None else None,
                "stop_loss": float(p.stop_loss) if p.stop_loss is not None else None,
                "take_profit": float(p.take_profit) if p.take_profit is not None else None,
                "status": p.status,
                "opened_at": p.opened_at.isoformat(),
                "pnl": float(p.pnl) if p.pnl is not None else None,
            }
            for p in positions
        ]

    @app.get("/api/v1/portfolio", tags=["portfolio"])
    async def get_portfolio() -> dict[str, Any]:
        executor = PaperExecutor()
        try:
            state = await executor.get_portfolio_state()
        finally:
            await executor.aclose()

        return {
            "equity": state.equity,
            "available_balance": state.available_balance,
            "open_positions_count": state.open_positions_count,
            "daily_pnl_pct": state.daily_pnl_pct,
            "win_rate": state.win_rate,
            "total_trades": state.total_trades,
        }

    return app


app = create_app()
