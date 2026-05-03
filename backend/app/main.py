from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncGenerator

import structlog
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import get_settings
from app.db.models import TradingCycle
from app.db.session import AsyncSessionLocal, engine
from app.llm.router import LLMRouter
from app.orchestrator import CycleOrchestrator
from app.utils.redis_client import close_redis, get_redis

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()

    logger.info("startup.begin", symbol=settings.trading_symbol, paper_trading=settings.paper_trading)

    # Verify DB connectivity on startup so misconfigs surface immediately
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: None)
    logger.info("startup.db_connected")

    # Verify Redis connectivity
    redis = await get_redis()
    await redis.ping()
    logger.info("startup.redis_connected")

    yield

    logger.info("shutdown.begin")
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

    return app


app = create_app()
