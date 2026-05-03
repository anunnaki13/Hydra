import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI

from app.db.session import AsyncSessionLocal
from app.execution.position_monitor import PositionMonitor
from app.llm.router import LLMRouter
from app.orchestrator import CycleOrchestrator

logger = structlog.get_logger(__name__)


async def run_trading_cycle() -> None:
    from app.config import get_settings

    settings = get_settings()
    symbol = settings.trading_symbol

    logger.info("scheduler.cycle_start", symbol=symbol)
    router = LLMRouter()
    try:
        async with AsyncSessionLocal() as session:
            orchestrator = CycleOrchestrator(router, session)
            decision = await orchestrator.run_cycle(symbol=symbol)
        logger.info(
            "scheduler.cycle_done",
            action=decision.action,
            confidence=decision.confidence,
        )
    except Exception as exc:
        logger.error("scheduler.cycle_failed", error=str(exc))
    finally:
        await router.aclose()


async def monitor_positions() -> None:
    monitor = PositionMonitor()
    try:
        async with AsyncSessionLocal() as session:
            closed = await monitor.check_positions(session)
            if closed:
                logger.info("scheduler.positions_closed", count=len(closed))

            await monitor.update_position_pnl(session)
    except Exception as exc:
        logger.error("scheduler.monitor_failed", error=str(exc))
    finally:
        await monitor.aclose()


def create_scheduler(app: FastAPI) -> AsyncIOScheduler:  # noqa: ARG001
    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        run_trading_cycle,
        "cron",
        hour="0,4,8,12,16,20",
        minute=0,
        id="trading_cycle",
        replace_existing=True,
    )

    scheduler.add_job(
        monitor_positions,
        "interval",
        minutes=1,
        id="position_monitor",
        replace_existing=True,
    )

    return scheduler
