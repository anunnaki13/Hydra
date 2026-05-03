from typing import Any

from app.analysts.base import AnalystOutput, BaseAnalyst
from app.llm.router import LLMRouter
from app.prompts.analyst_prompts import SENTIMENT_SYSTEM


def _interpret_funding_rate(rate: float) -> str:
    if rate > 0.0001:
        return "bullish_funding"
    if rate < -0.0001:
        return "bearish_funding"
    return "neutral_funding"


def _tally_news_sentiment(news_items: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {"bullish": 0, "bearish": 0, "neutral": 0}
    for item in news_items:
        sentiment = item.get("sentiment", "neutral").lower()
        if sentiment in counts:
            counts[sentiment] += 1
        else:
            counts["neutral"] += 1
    return counts


class SentimentAnalyst(BaseAnalyst):
    def __init__(self, router: LLMRouter) -> None:
        super().__init__(router)

    async def analyze(self, context: dict[str, Any]) -> AnalystOutput:
        symbol: str = context["symbol"]
        news_items: list[dict] = context.get("news_items", [])
        funding_rate: float = float(context.get("funding_rate", 0.0))
        swarm_summary: dict = context.get("swarm_summary", {})

        sentiment_ctx = self._preprocess(news_items, funding_rate, swarm_summary)

        user_content = self._build_user_message(symbol, sentiment_ctx)

        messages = [
            {"role": "system", "content": SENTIMENT_SYSTEM},
            {"role": "user", "content": user_content},
        ]

        raw_response = await self.router.route("analyst", messages)
        parsed = self._parse_json_response(raw_response)

        return AnalystOutput(
            analyst_type="sentiment",
            bias=parsed.get("bias", "neutral"),
            confidence=float(parsed.get("confidence", 0.5)),
            key_points=parsed.get("key_points", []),
            data_summary=sentiment_ctx,
            raw_response=raw_response,
        )

    def _preprocess(
        self,
        news_items: list[dict[str, Any]],
        funding_rate: float,
        swarm_summary: dict[str, Any],
    ) -> dict[str, Any]:
        tally = _tally_news_sentiment(news_items)
        total_news = sum(tally.values())

        top_headlines = [
            {
                "title": item.get("title", ""),
                "source": item.get("source", ""),
                "sentiment": item.get("sentiment", "neutral"),
                "sentiment_score": item.get("sentiment_score", 0.0),
            }
            for item in news_items[:5]
        ]

        return {
            "news_count": total_news,
            "news_tally": tally,
            "top_headlines": top_headlines,
            "funding_rate": funding_rate,
            "funding_interpretation": _interpret_funding_rate(funding_rate),
            "swarm_summary": swarm_summary,
        }

    def _build_user_message(self, symbol: str, ctx: dict[str, Any]) -> str:
        lines: list[str] = [f"Analyze market sentiment for {symbol}.\n"]

        tally = ctx["news_tally"]
        lines.append(f"News Summary ({ctx['news_count']} items in last 4h):")
        lines.append(f"  Bullish: {tally['bullish']} | Bearish: {tally['bearish']} | Neutral: {tally['neutral']}")
        lines.append("")

        if ctx["top_headlines"]:
            lines.append("Top 5 Headlines:")
            for i, h in enumerate(ctx["top_headlines"], 1):
                lines.append(
                    f"  {i}. [{h['source']}] \"{h['title']}\" — sentiment: {h['sentiment']} ({h['sentiment_score']:+.3f})"
                )
            lines.append("")

        lines.append(f"Funding Rate  : {ctx['funding_rate']:+.6f}%")
        lines.append(f"Interpretation: {ctx['funding_interpretation']}")

        if ctx["swarm_summary"]:
            lines.append(f"\nSwarm Summary : {ctx['swarm_summary']}")

        return "\n".join(lines)
