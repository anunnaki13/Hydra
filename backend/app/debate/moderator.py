import asyncio
from dataclasses import dataclass

from app.analysts.base import AnalystOutput
from app.debate.researcher import BearResearcher, BullResearcher, DebateArgument
from app.llm.router import LLMRouter


@dataclass
class DebateResult:
    rounds_completed: int
    bull_arguments: list[DebateArgument]
    bear_arguments: list[DebateArgument]
    convergence_score: float
    dominant_side: str
    avg_bull_confidence: float
    avg_bear_confidence: float


def _average_confidence(args: list[DebateArgument]) -> float:
    if not args:
        return 0.0
    return sum(a.confidence for a in args) / len(args)


def _compute_convergence(avg_bull: float, avg_bear: float) -> float:
    diff = abs(avg_bull - avg_bear)
    # diff < 0.2 → high convergence (score 0.8+); diff approaches 1.0 → score near 0.0
    return round(max(0.0, 1.0 - diff * 4), 4)


def _determine_dominant_side(avg_bull: float, avg_bear: float) -> str:
    if abs(avg_bull - avg_bear) < 0.1:
        return "neutral"
    return "bull" if avg_bull > avg_bear else "bear"


class DebateModerator:
    def __init__(self, router: LLMRouter) -> None:
        self._bull = BullResearcher(router)
        self._bear = BearResearcher(router)

    async def run_debate(
        self,
        analyst_outputs: list[AnalystOutput],
        max_rounds: int = 3,
    ) -> DebateResult:
        bull_args: list[DebateArgument] = []
        bear_args: list[DebateArgument] = []

        bull_r1, bear_r1 = await asyncio.gather(
            self._bull.argue(analyst_outputs, previous_bear_arg=None, round_num=1),
            self._bear.argue(analyst_outputs, previous_bull_arg=None, round_num=1),
        )
        bull_args.append(bull_r1)
        bear_args.append(bear_r1)

        if max_rounds >= 2:
            bull_r2, bear_r2 = await asyncio.gather(
                self._bull.argue(analyst_outputs, previous_bear_arg=bear_r1, round_num=2),
                self._bear.argue(analyst_outputs, previous_bull_arg=bull_r1, round_num=2),
            )
            bull_args.append(bull_r2)
            bear_args.append(bear_r2)

            avg_bull = _average_confidence(bull_args)
            avg_bear = _average_confidence(bear_args)
            convergence = _compute_convergence(avg_bull, avg_bear)

            if max_rounds >= 3 and convergence < 0.3:
                bull_r3, bear_r3 = await asyncio.gather(
                    self._bull.argue(analyst_outputs, previous_bear_arg=bear_r2, round_num=3),
                    self._bear.argue(analyst_outputs, previous_bull_arg=bull_r2, round_num=3),
                )
                bull_args.append(bull_r3)
                bear_args.append(bear_r3)

        avg_bull = _average_confidence(bull_args)
        avg_bear = _average_confidence(bear_args)
        convergence = _compute_convergence(avg_bull, avg_bear)
        dominant = _determine_dominant_side(avg_bull, avg_bear)

        return DebateResult(
            rounds_completed=len(bull_args),
            bull_arguments=bull_args,
            bear_arguments=bear_args,
            convergence_score=convergence,
            dominant_side=dominant,
            avg_bull_confidence=round(avg_bull, 4),
            avg_bear_confidence=round(avg_bear, 4),
        )
