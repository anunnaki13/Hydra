from dataclasses import dataclass, field

from app.swarm.swarm_analyzer import PersonaVote


@dataclass
class SwarmSummary:
    total_votes: int
    bullish_count: int
    bearish_count: int
    neutral_count: int
    bullish_pct: float
    bearish_pct: float
    neutral_pct: float
    avg_conviction: float
    dominant_sentiment: str
    conviction_weighted_score: float    # -1.0 to 1.0
    top_bullish_reasons: list[str] = field(default_factory=list)
    top_bearish_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_votes": self.total_votes,
            "bullish_count": self.bullish_count,
            "bearish_count": self.bearish_count,
            "neutral_count": self.neutral_count,
            "bullish_pct": round(self.bullish_pct, 4),
            "bearish_pct": round(self.bearish_pct, 4),
            "neutral_pct": round(self.neutral_pct, 4),
            "avg_conviction": round(self.avg_conviction, 4),
            "dominant_sentiment": self.dominant_sentiment,
            "conviction_weighted_score": round(self.conviction_weighted_score, 4),
            "top_bullish_reasons": self.top_bullish_reasons,
            "top_bearish_reasons": self.top_bearish_reasons,
        }


def aggregate_votes(votes: list[PersonaVote]) -> SwarmSummary:
    if not votes:
        return SwarmSummary(
            total_votes=0,
            bullish_count=0,
            bearish_count=0,
            neutral_count=0,
            bullish_pct=0.0,
            bearish_pct=0.0,
            neutral_pct=0.0,
            avg_conviction=0.0,
            dominant_sentiment="neutral",
            conviction_weighted_score=0.0,
        )

    total = len(votes)
    bullish = [v for v in votes if v.vote == "bullish"]
    bearish = [v for v in votes if v.vote == "bearish"]
    neutral = [v for v in votes if v.vote == "neutral"]

    bullish_count = len(bullish)
    bearish_count = len(bearish)
    neutral_count = len(neutral)

    avg_conviction = sum(v.conviction for v in votes) / total

    # Raw weighted score: bull convictions add positive, bear subtract
    raw_score = sum(v.conviction for v in bullish) - sum(v.conviction for v in bearish)

    # Normalize: divide by total conviction sum to keep in [-1, 1]
    total_conviction = sum(v.conviction for v in votes)
    if total_conviction > 0:
        conviction_weighted_score = raw_score / total_conviction
    else:
        conviction_weighted_score = 0.0

    conviction_weighted_score = max(-1.0, min(1.0, conviction_weighted_score))

    # Dominant sentiment by conviction-weighted score, with count as tiebreak
    if conviction_weighted_score > 0.1:
        dominant = "bullish"
    elif conviction_weighted_score < -0.1:
        dominant = "bearish"
    else:
        dominant = "neutral"

    # Pick top 3 reasons from highest-conviction voters in each camp
    top_bullish = [
        v.reasoning
        for v in sorted(bullish, key=lambda x: x.conviction, reverse=True)[:3]
        if v.reasoning
    ]
    top_bearish = [
        v.reasoning
        for v in sorted(bearish, key=lambda x: x.conviction, reverse=True)[:3]
        if v.reasoning
    ]

    return SwarmSummary(
        total_votes=total,
        bullish_count=bullish_count,
        bearish_count=bearish_count,
        neutral_count=neutral_count,
        bullish_pct=bullish_count / total,
        bearish_pct=bearish_count / total,
        neutral_pct=neutral_count / total,
        avg_conviction=avg_conviction,
        dominant_sentiment=dominant,
        conviction_weighted_score=conviction_weighted_score,
        top_bullish_reasons=top_bullish,
        top_bearish_reasons=top_bearish,
    )
