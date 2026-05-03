from datetime import datetime, timezone, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FundingRate, MacroIndicator, NewsItem, OHLCVData


async def upsert_ohlcv(
    session: AsyncSession,
    symbol: str,
    timeframe: str,
    candles: list[dict[str, Any]],
) -> int:
    if not candles:
        return 0

    rows = [
        {
            "symbol": symbol,
            "timeframe": timeframe,
            "timestamp": c["timestamp"],
            "open": c["open"],
            "high": c["high"],
            "low": c["low"],
            "close": c["close"],
            "volume": c["volume"],
        }
        for c in candles
    ]

    stmt = pg_insert(OHLCVData).values(rows)
    stmt = stmt.on_conflict_do_nothing(
        index_elements=["symbol", "timeframe", "timestamp"]
    )
    result = await session.execute(stmt)
    return result.rowcount


async def upsert_funding_rate(
    session: AsyncSession,
    symbol: str,
    data: dict[str, Any],
) -> None:
    stmt = pg_insert(FundingRate).values(
        symbol=symbol,
        timestamp=data.get("funding_rate_timestamp", datetime.now(timezone.utc)),
        funding_rate=data["funding_rate"],
        next_funding_time=data.get("next_funding_time"),
    )
    # Deduplicate on symbol + timestamp
    stmt = stmt.on_conflict_do_nothing()
    await session.execute(stmt)


async def save_news_items(
    session: AsyncSession,
    items: list[dict[str, Any]],
) -> int:
    if not items:
        return 0

    saved = 0
    for item in items:
        stmt = pg_insert(NewsItem).values(
            source=item.get("source", ""),
            title=item.get("title", ""),
            url=item["url"],
            published_at=item.get("published_at", datetime.now(timezone.utc)),
            sentiment=item.get("sentiment", "neutral"),
            sentiment_score=item.get("sentiment_score", 0.0),
            currencies=item.get("currencies", []),
            raw_content=item.get("raw_content", ""),
        )
        stmt = stmt.on_conflict_do_nothing(index_elements=["url"])
        result = await session.execute(stmt)
        saved += result.rowcount
    return saved


async def upsert_macro_indicator(
    session: AsyncSession,
    indicator: str,
    data: dict[str, Any],
) -> None:
    stmt = pg_insert(MacroIndicator).values(
        indicator=indicator,
        timestamp=data.get("timestamp", datetime.now(timezone.utc)),
        value=data["value"],
        change_1d_pct=data.get("change_1d_pct", 0.0),
        change_1w_pct=data.get("change_1w_pct", 0.0),
    )
    stmt = stmt.on_conflict_do_nothing()
    await session.execute(stmt)


async def get_latest_ohlcv(
    session: AsyncSession,
    symbol: str,
    timeframe: str,
    limit: int = 200,
) -> list[dict[str, Any]]:
    stmt = (
        select(OHLCVData)
        .where(OHLCVData.symbol == symbol, OHLCVData.timeframe == timeframe)
        .order_by(OHLCVData.timestamp.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "timestamp": row.timestamp,
            "open": float(row.open),
            "high": float(row.high),
            "low": float(row.low),
            "close": float(row.close),
            "volume": float(row.volume),
        }
        for row in reversed(rows)
    ]


async def get_recent_news(
    session: AsyncSession,
    hours: int = 4,
) -> list[dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    stmt = (
        select(NewsItem)
        .where(NewsItem.published_at >= cutoff)
        .order_by(NewsItem.published_at.desc())
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "id": str(row.id),
            "source": row.source,
            "title": row.title,
            "url": row.url,
            "published_at": row.published_at,
            "sentiment": row.sentiment,
            "sentiment_score": row.sentiment_score,
            "currencies": row.currencies,
        }
        for row in rows
    ]


async def get_latest_macro(session: AsyncSession) -> dict[str, dict[str, Any]]:
    indicators = ["DXY", "SPX", "GOLD", "VIX", "BTC_DOMINANCE"]
    result_map: dict[str, dict[str, Any]] = {}

    for indicator in indicators:
        stmt = (
            select(MacroIndicator)
            .where(MacroIndicator.indicator == indicator)
            .order_by(MacroIndicator.timestamp.desc())
            .limit(1)
        )
        result = await session.execute(stmt)
        row = result.scalar_one_or_none()
        if row:
            result_map[indicator] = {
                "indicator": row.indicator,
                "timestamp": row.timestamp,
                "value": float(row.value),
                "change_1d_pct": row.change_1d_pct,
                "change_1w_pct": row.change_1w_pct,
            }

    return result_map
