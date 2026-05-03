import asyncio
import json
import re
from dataclasses import dataclass

import structlog

from app.llm.router import LLMRouter
from app.swarm.personas import PERSONAS

logger = structlog.get_logger(__name__)

_BATCH_SIZE = 5


@dataclass
class PersonaVote:
    persona_id: str
    persona_name: str
    vote: str           # "bullish" | "bearish" | "neutral"
    conviction: float   # 0.0 - 1.0
    reasoning: str


def _build_batch_prompt(personas: list[dict], market_context: dict) -> str:
    persona_block = "\n".join(
        f"{i + 1}. ID={p['id']} | Name={p['name']} | Archetype={p['archetype']} "
        f"| Risk={p['risk_tolerance']} | Timeframe={p['timeframe']} "
        f"| Default lean={p['bias_tendency']} | Description: {p['description']}"
        for i, p in enumerate(personas)
    )

    ctx = market_context
    macd_signal = ctx.get("macd_signal", "unknown")
    trend = ctx.get("trend", "sideways")
    top_news = ctx.get("top_news", [])
    news_str = "; ".join(top_news) if top_news else "No major news"

    return (
        f"You are simulating {len(personas)} different crypto traders reacting to current market conditions.\n\n"
        f"Market snapshot:\n"
        f"  Symbol          : {ctx.get('symbol', 'BTCUSDT')}\n"
        f"  Current price   : ${ctx.get('current_price', 0):,.2f}\n"
        f"  24h change      : {ctx.get('price_change_24h_pct', 0):+.2f}%\n"
        f"  RSI (1h)        : {ctx.get('rsi_1h', 50):.1f}\n"
        f"  MACD signal     : {macd_signal}\n"
        f"  Funding rate    : {ctx.get('funding_rate', 0):+.6f}%\n"
        f"  Trend           : {trend}\n"
        f"  Top news        : {news_str}\n\n"
        f"Traders to simulate:\n{persona_block}\n\n"
        f"For each trader, produce their market opinion given their personality and the data above.\n"
        f"Return ONLY a JSON array with exactly {len(personas)} objects. No extra text.\n"
        f"Schema per object: "
        f'{{ "persona_id": str, "vote": "bullish"|"bearish"|"neutral", '
        f'"conviction": float 0.0-1.0, "reasoning": "1-2 sentence max" }}'
    )


def _parse_batch_response(raw: str, personas: list[dict]) -> list[PersonaVote]:
    cleaned = re.sub(r"```(?:json)?\s*([\s\S]*?)```", r"\1", raw).strip()

    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\[[\s\S]*\]", raw)
        if match:
            try:
                items = json.loads(match.group())
            except json.JSONDecodeError:
                items = []
        else:
            items = []

    # Build a quick lookup so we can match by persona_id even if the LLM reorders
    persona_map = {p["id"]: p for p in personas}
    votes: list[PersonaVote] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        pid = str(item.get("persona_id", ""))
        persona = persona_map.get(pid)
        if persona is None:
            # Try to match by list position if id is missing
            idx = len(votes)
            if idx < len(personas):
                persona = personas[idx]
                pid = persona["id"]
            else:
                continue

        raw_vote = str(item.get("vote", "neutral")).lower()
        vote = raw_vote if raw_vote in ("bullish", "bearish", "neutral") else "neutral"

        try:
            conviction = float(item.get("conviction", 0.5))
            conviction = max(0.0, min(1.0, conviction))
        except (TypeError, ValueError):
            conviction = 0.5

        votes.append(
            PersonaVote(
                persona_id=pid,
                persona_name=persona["name"],
                vote=vote,
                conviction=conviction,
                reasoning=str(item.get("reasoning", ""))[:300],
            )
        )

    # If LLM returned fewer items than expected, fill with neutral defaults
    parsed_ids = {v.persona_id for v in votes}
    for p in personas:
        if p["id"] not in parsed_ids:
            votes.append(
                PersonaVote(
                    persona_id=p["id"],
                    persona_name=p["name"],
                    vote="neutral",
                    conviction=0.3,
                    reasoning="No response from LLM batch — defaulted to neutral.",
                )
            )

    return votes


class SwarmAnalyzer:
    def __init__(self, router: LLMRouter) -> None:
        self._router = router

    async def analyze(
        self,
        market_context: dict,
        batch_size: int = _BATCH_SIZE,
    ) -> list[PersonaVote]:
        batches = [
            PERSONAS[i : i + batch_size]
            for i in range(0, len(PERSONAS), batch_size)
        ]

        tasks = [self._run_batch(batch, market_context) for batch in batches]
        # All batches fire in parallel — 30 personas = 6 LLM calls concurrently
        batch_results = await asyncio.gather(*tasks, return_exceptions=True)

        all_votes: list[PersonaVote] = []
        for i, result in enumerate(batch_results):
            if isinstance(result, Exception):
                logger.warning(
                    "swarm.batch_failed",
                    batch_index=i,
                    error=str(result),
                )
                # Fallback: neutral votes for this batch
                for p in batches[i]:
                    all_votes.append(
                        PersonaVote(
                            persona_id=p["id"],
                            persona_name=p["name"],
                            vote="neutral",
                            conviction=0.3,
                            reasoning="Batch LLM call failed — defaulted to neutral.",
                        )
                    )
            else:
                all_votes.extend(result)

        logger.info("swarm.complete", total_votes=len(all_votes))
        return all_votes

    async def _run_batch(
        self, personas: list[dict], market_context: dict
    ) -> list[PersonaVote]:
        prompt = _build_batch_prompt(personas, market_context)
        messages = [{"role": "user", "content": prompt}]
        raw = await self._router.route("swarm", messages)
        votes = _parse_batch_response(raw, personas)
        logger.debug(
            "swarm.batch_done",
            batch_size=len(personas),
            votes_parsed=len(votes),
        )
        return votes
