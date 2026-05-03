from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Position
from app.execution.paper_executor import PaperExecutor

logger = structlog.get_logger(__name__)


class PositionMonitor:
    def __init__(self) -> None:
        self._executor = PaperExecutor()

    async def check_positions(self, session: AsyncSession) -> list[dict]:
        stmt = select(Position).where(Position.status == "open")
        result = await session.execute(stmt)
        open_positions = list(result.scalars().all())

        if not open_positions:
            return []

        try:
            live_data = await self._executor._get_auth(
                "/v5/position/list",
                {"category": "linear", "settleCoin": "USDT"},
            )
            live_positions = {
                p["symbol"]: p for p in live_data["result"]["list"]
            }
        except Exception as exc:
            logger.warning("position_monitor.fetch_failed", error=str(exc))
            return []

        closed: list[dict] = []
        now = datetime.now(timezone.utc)

        for pos in open_positions:
            symbol = pos.symbol
            live = live_positions.get(symbol)

            # If position no longer exists on exchange or size is zero, it was closed
            if live is None or float(live.get("size", 0)) == 0:
                # Determine close reason from exit price vs entry
                close_reason = "sl_tp_or_liquidation"
                realized_pnl = 0.0
                if live:
                    realized_pnl = float(live.get("cumRealisedPnl", 0.0))
                    # Infer whether SL or TP was hit based on PnL sign vs side
                    if realized_pnl > 0:
                        close_reason = "take_profit"
                    elif realized_pnl < 0:
                        close_reason = "stop_loss"

                pos.status = "closed"
                pos.closed_at = now
                pos.pnl = realized_pnl
                pos.close_reason = close_reason
                session.add(pos)

                closed.append(
                    {
                        "position_id": str(pos.id),
                        "symbol": symbol,
                        "side": pos.side,
                        "close_reason": close_reason,
                        "pnl": realized_pnl,
                        "closed_at": now.isoformat(),
                    }
                )
                logger.info(
                    "position_monitor.closed",
                    symbol=symbol,
                    close_reason=close_reason,
                    pnl=realized_pnl,
                )

        if closed:
            await session.commit()

        return closed

    async def update_position_pnl(self, session: AsyncSession) -> None:
        stmt = select(Position).where(Position.status == "open")
        result = await session.execute(stmt)
        open_positions = list(result.scalars().all())

        if not open_positions:
            return

        try:
            live_data = await self._executor._get_auth(
                "/v5/position/list",
                {"category": "linear", "settleCoin": "USDT"},
            )
            live_map = {p["symbol"]: p for p in live_data["result"]["list"]}
        except Exception as exc:
            logger.warning("position_monitor.pnl_fetch_failed", error=str(exc))
            return

        for pos in open_positions:
            live = live_map.get(pos.symbol)
            if live:
                unrealized = float(live.get("unrealisedPnl", 0.0))
                pos.pnl = unrealized
                session.add(pos)

        await session.commit()

    async def aclose(self) -> None:
        await self._executor.aclose()
