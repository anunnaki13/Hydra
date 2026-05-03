import asyncio
import time
from datetime import datetime, timezone
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysts.base import AnalystOutput
from app.analysts.macro import MacroAnalyst
from app.analysts.quant import QuantAnalyst
from app.analysts.sentiment import SentimentAnalyst
from app.analysts.technical import TechnicalAnalyst
from app.data.bybit_client import BybitClient
from app.data.macro_client import MacroClient
from app.data.news_client import NewsClient
from app.data.storage import (
    save_news_items,
    upsert_funding_rate,
    upsert_macro_indicator,
    upsert_ohlcv,
)
from app.db.models import AuditLog, TradingCycle
from app.debate.moderator import DebateModerator, DebateResult
from app.debate.risk_manager import RiskManager
from app.debate.trader_agent import TradingDecision, TraderDecisionAgent
from app.llm.router import LLMRouter
from app.stats.indicators import calc_macd, calc_rsi
from app.swarm.aggregator import SwarmSummary, aggregate_votes
from app.swarm.swarm_analyzer import SwarmAnalyzer

logger = structlog.get_logger(__name__)


class CycleOrchestrator:
    def __init__(self, router: LLMRouter, session: AsyncSession) -> None:
        self._router = router
        self._session = session
        self._bybit = BybitClient()
        self._news = NewsClient()
        self._macro = MacroClient()

    async def run_cycle(self, symbol: str = "BTCUSDT") -> TradingDecision:
        cycle_start = time.perf_counter()
        started_at = datetime.now(timezone.utc)
        step_timings: dict[str, float] = {}
        swarm_summary: SwarmSummary | None = None

        try:
            # Step 1: Data refresh + swarm (run in parallel)
            t0 = time.perf_counter()
            raw_data, swarm_summary = await asyncio.gather(
                self._fetch_and_store_data(symbol),
                self._run_swarm_pre(symbol),
            )
            step_timings["data_refresh_ms"] = round((time.perf_counter() - t0) * 1000)
            logger.info(
                "cycle.step1_done",
                symbol=symbol,
                ms=step_timings["data_refresh_ms"],
                swarm_dominant=swarm_summary.dominant_sentiment if swarm_summary else "unknown",
            )

            # Step 2: Run all analysts in parallel (with swarm context for sentiment)
            t0 = time.perf_counter()
            analyst_outputs = await self._run_analysts(symbol, raw_data, swarm_summary)
            step_timings["analysts_ms"] = round((time.perf_counter() - t0) * 1000)
            logger.info("cycle.step2_done", analysts=len(analyst_outputs), ms=step_timings["analysts_ms"])

            # Step 3: Debate
            t0 = time.perf_counter()
            moderator = DebateModerator(self._router)
            debate_result = await moderator.run_debate(analyst_outputs)
            step_timings["debate_ms"] = round((time.perf_counter() - t0) * 1000)
            logger.info(
                "cycle.step3_done",
                dominant=debate_result.dominant_side,
                convergence=debate_result.convergence_score,
                ms=step_timings["debate_ms"],
            )

            # Step 4: Risk assessment
            t0 = time.perf_counter()
            market_context = self._build_market_context(raw_data)
            risk_mgr = RiskManager(self._router)
            risk_assessment = await risk_mgr.assess(debate_result, market_context)
            step_timings["risk_ms"] = round((time.perf_counter() - t0) * 1000)
            logger.info(
                "cycle.step4_done",
                approved=risk_assessment.approved,
                risk_level=risk_assessment.risk_level,
                ms=step_timings["risk_ms"],
            )

            # Step 5: Trading decision
            t0 = time.perf_counter()
            current_price = float(raw_data.get("current_price", 0.0))
            trader = TraderDecisionAgent(self._router)
            decision = await trader.decide(debate_result, risk_assessment, analyst_outputs, current_price)
            step_timings["decision_ms"] = round((time.perf_counter() - t0) * 1000)
            logger.info(
                "cycle.step5_done",
                action=decision.action,
                confidence=decision.confidence,
                ms=step_timings["decision_ms"],
            )

        except Exception as exc:
            logger.error("cycle.failed", error=str(exc))
            await self._save_error_audit(symbol, str(exc), started_at)
            raise

        finally:
            try:
                await self._bybit.aclose()
                await self._news.aclose()
                await self._macro.aclose()
            except Exception:
                pass

        # Step 6: Persist cycle + audit logs
        total_ms = round((time.perf_counter() - cycle_start) * 1000)
        await self._save_cycle(
            symbol=symbol,
            started_at=started_at,
            decision=decision,
            debate_result=debate_result,
            analyst_outputs=analyst_outputs,
            swarm_summary=swarm_summary,
            step_timings=step_timings,
            total_ms=total_ms,
        )

        logger.info("cycle.complete", action=decision.action, total_ms=total_ms)
        return decision

    async def _fetch_and_store_data(self, symbol: str) -> dict[str, Any]:
        (candles_1h, candles_4h, candles_1d), funding_data, news_items, macro_snapshot, ticker = (
            await asyncio.gather(
                self._fetch_ohlcv_all(symbol),
                self._bybit.get_funding_rate(symbol),
                self._news.get_recent_news(hours=4),
                self._macro.get_macro_snapshot(),
                self._bybit.get_ticker(symbol),
            )
        )

        await upsert_ohlcv(self._session, symbol, "1h", candles_1h)
        await upsert_ohlcv(self._session, symbol, "4h", candles_4h)
        await upsert_ohlcv(self._session, symbol, "1d", candles_1d)
        await upsert_funding_rate(self._session, symbol, funding_data)
        await save_news_items(self._session, news_items)
        for indicator, data in macro_snapshot.items():
            await upsert_macro_indicator(self._session, indicator, data)
        await self._session.commit()

        return {
            "symbol": symbol,
            "candles_1h": candles_1h,
            "candles_4h": candles_4h,
            "candles_1d": candles_1d,
            "funding_rate": funding_data.get("funding_rate", 0.0),
            "news_items": news_items,
            "macro_data": macro_snapshot,
            "current_price": ticker.get("last_price", 0.0),
        }

    async def _fetch_ohlcv_all(
        self, symbol: str
    ) -> tuple[list[dict], list[dict], list[dict]]:
        return await asyncio.gather(
            self._bybit.get_ohlcv(symbol, "1h", limit=200),
            self._bybit.get_ohlcv(symbol, "4h", limit=200),
            self._bybit.get_ohlcv(symbol, "1d", limit=200),
        )

    async def _run_swarm_pre(self, symbol: str) -> SwarmSummary | None:
        # Build a lightweight market context from public ticker for the swarm.
        # The full candle data isn't available yet, so we use a quick ticker call.
        try:
            ticker = await self._bybit.get_ticker(symbol)
            candles_1h = await self._bybit.get_ohlcv(symbol, "1h", limit=50)
            closes = [c["close"] for c in candles_1h]
            macd_data = calc_macd(closes)
            macd_signal = "bullish" if macd_data["histogram"] > 0 else "bearish"
            rsi = calc_rsi(closes)
            price_change = ticker.get("price_change_pct", 0.0)
            trend = "up" if price_change > 1.0 else ("down" if price_change < -1.0 else "sideways")

            market_context = {
                "symbol": symbol,
                "current_price": ticker.get("last_price", 0.0),
                "price_change_24h_pct": price_change,
                "rsi_1h": rsi,
                "macd_signal": macd_signal,
                "funding_rate": 0.0,
                "top_news": [],
                "trend": trend,
            }

            analyzer = SwarmAnalyzer(self._router)
            votes = await analyzer.analyze(market_context)
            return aggregate_votes(votes)
        except Exception as exc:
            logger.warning("cycle.swarm_pre_failed", error=str(exc))
            return None

    async def _run_analysts(
        self,
        symbol: str,
        raw_data: dict[str, Any],
        swarm_summary: SwarmSummary | None = None,
    ) -> list[AnalystOutput]:
        swarm_dict = swarm_summary.to_dict() if swarm_summary else {}

        context = {
            "symbol": symbol,
            "candles_1h": raw_data["candles_1h"],
            "candles_4h": raw_data["candles_4h"],
            "candles_1d": raw_data["candles_1d"],
            "funding_rate": raw_data["funding_rate"],
            "news_items": raw_data["news_items"],
            "macro_data": raw_data["macro_data"],
            "swarm_summary": swarm_dict,
        }

        technical = TechnicalAnalyst(self._router)
        quant = QuantAnalyst(self._router)
        sentiment = SentimentAnalyst(self._router)
        macro = MacroAnalyst(self._router)

        results = await asyncio.gather(
            technical.analyze(context),
            quant.analyze(context),
            sentiment.analyze(context),
            macro.analyze(context),
        )
        return list(results)

    def _build_market_context(self, raw_data: dict[str, Any]) -> dict[str, Any]:
        macro = raw_data.get("macro_data", {})
        vix_entry = macro.get("VIX", {})
        vix = float(vix_entry.get("value", 0.0)) if vix_entry else 0.0

        return {
            "funding_rate": raw_data.get("funding_rate", 0.0),
            "vix": vix,
            "portfolio_equity": 10_000.0,
            "open_positions_count": 0,
            "daily_pnl_pct": 0.0,
        }

    async def _save_cycle(
        self,
        symbol: str,
        started_at: datetime,
        decision: TradingDecision,
        debate_result: DebateResult,
        analyst_outputs: list[AnalystOutput],
        swarm_summary: SwarmSummary | None,
        step_timings: dict[str, float],
        total_ms: int,
    ) -> None:
        swarm_meta = swarm_summary.to_dict() if swarm_summary else {}
        cycle = TradingCycle(
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
            symbol=symbol,
            final_action=decision.action,
            confidence=decision.confidence,
            status="completed",
            metadata_={
                "step_timings_ms": step_timings,
                "total_ms": total_ms,
                "debate_dominant": debate_result.dominant_side,
                "debate_convergence": debate_result.convergence_score,
                "debate_rounds": debate_result.rounds_completed,
                "decision_reasoning": decision.reasoning,
                "stop_loss_pct": decision.stop_loss_pct,
                "take_profit_pct": decision.take_profit_pct,
                "position_size_pct": decision.position_size_pct,
                "swarm": swarm_meta,
            },
        )
        self._session.add(cycle)
        await self._session.flush()

        agent_logs = []

        if swarm_summary:
            agent_logs.append(
                AuditLog(
                    cycle_id=cycle.id,
                    agent_name="swarm.analyzer",
                    action="analyze",
                    input_data={"symbol": symbol},
                    output_data=swarm_meta,
                    duration_ms=step_timings.get("data_refresh_ms"),
                )
            )

        for ao in analyst_outputs:
            agent_logs.append(
                AuditLog(
                    cycle_id=cycle.id,
                    agent_name=f"analyst.{ao.analyst_type}",
                    action="analyze",
                    input_data={"symbol": symbol},
                    output_data={
                        "bias": ao.bias,
                        "confidence": ao.confidence,
                        "key_points": ao.key_points,
                    },
                )
            )

        agent_logs.append(
            AuditLog(
                cycle_id=cycle.id,
                agent_name="debate.moderator",
                action="run_debate",
                input_data={"analyst_count": len(analyst_outputs)},
                output_data={
                    "rounds": debate_result.rounds_completed,
                    "dominant": debate_result.dominant_side,
                    "convergence": debate_result.convergence_score,
                    "avg_bull_conf": debate_result.avg_bull_confidence,
                    "avg_bear_conf": debate_result.avg_bear_confidence,
                },
                duration_ms=step_timings.get("debate_ms"),
            )
        )

        agent_logs.append(
            AuditLog(
                cycle_id=cycle.id,
                agent_name="trader.decision",
                action="decide",
                input_data={
                    "dominant_side": debate_result.dominant_side,
                    "convergence": debate_result.convergence_score,
                },
                output_data={
                    "action": decision.action,
                    "confidence": decision.confidence,
                    "position_size_pct": decision.position_size_pct,
                    "reasoning": decision.reasoning,
                },
                duration_ms=step_timings.get("decision_ms"),
            )
        )

        for log in agent_logs:
            self._session.add(log)

        await self._session.commit()

    async def _save_error_audit(
        self, symbol: str, error: str, started_at: datetime
    ) -> None:
        try:
            cycle = TradingCycle(
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                symbol=symbol,
                final_action="ERROR",
                confidence=0.0,
                status="failed",
                metadata_={"error": error},
            )
            self._session.add(cycle)
            await self._session.commit()
        except Exception:
            pass
