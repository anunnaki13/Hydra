from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.session import engine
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

    return app


app = create_app()
