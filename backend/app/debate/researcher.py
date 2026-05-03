import json
import re
from dataclasses import dataclass

from app.analysts.base import AnalystOutput
from app.llm.router import LLMRouter
from app.prompts.debate_prompts import BEAR_RESEARCHER_SYSTEM, BULL_RESEARCHER_SYSTEM


@dataclass
class DebateArgument:
    side: str
    round_number: int
    stance: str
    confidence: float
    arguments: list[str]
    evidence: list[str]
    counter_addressed: list[str]
    raw_response: str


def _parse_json_response(response: str) -> dict:
    cleaned = re.sub(r"```(?:json)?\s*([\s\S]*?)```", r"\1", response).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", response)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    raise ValueError(f"Could not parse JSON from LLM response: {response[:200]!r}")


def _build_analyst_summary(analyst_outputs: list[AnalystOutput]) -> str:
    lines = ["Analyst Team Outputs:"]
    for ao in analyst_outputs:
        lines.append(
            f"  [{ao.analyst_type.upper()}] bias={ao.bias}, confidence={ao.confidence:.2f}"
        )
        for point in ao.key_points:
            lines.append(f"    • {point}")
    return "\n".join(lines)


class BullResearcher:
    def __init__(self, router: LLMRouter) -> None:
        self._router = router

    async def argue(
        self,
        analyst_outputs: list[AnalystOutput],
        previous_bear_arg: DebateArgument | None = None,
        round_num: int = 1,
    ) -> DebateArgument:
        analyst_summary = _build_analyst_summary(analyst_outputs)

        user_lines = [
            f"Round {round_num} — Build the bull case.\n",
            analyst_summary,
        ]

        if previous_bear_arg is not None:
            user_lines.append("\nBear's previous arguments to address:")
            for arg in previous_bear_arg.arguments:
                user_lines.append(f"  - {arg}")

        user_lines.append(
            '\nRespond ONLY with valid JSON:\n'
            '{"stance": "LONG", "confidence": <float>, "arguments": [...], '
            '"evidence": [...], "counter_addressed": [...]}'
        )

        messages = [
            {"role": "system", "content": BULL_RESEARCHER_SYSTEM},
            {"role": "user", "content": "\n".join(user_lines)},
        ]

        raw = await self._router.route("debate", messages)
        parsed = _parse_json_response(raw)

        return DebateArgument(
            side="bull",
            round_number=round_num,
            stance=parsed.get("stance", "LONG"),
            confidence=float(parsed.get("confidence", 0.5)),
            arguments=parsed.get("arguments", []),
            evidence=parsed.get("evidence", []),
            counter_addressed=parsed.get("counter_addressed", []),
            raw_response=raw,
        )


class BearResearcher:
    def __init__(self, router: LLMRouter) -> None:
        self._router = router

    async def argue(
        self,
        analyst_outputs: list[AnalystOutput],
        previous_bull_arg: DebateArgument | None = None,
        round_num: int = 1,
    ) -> DebateArgument:
        analyst_summary = _build_analyst_summary(analyst_outputs)

        user_lines = [
            f"Round {round_num} — Build the bear case.\n",
            analyst_summary,
        ]

        if previous_bull_arg is not None:
            user_lines.append("\nBull's previous arguments to address:")
            for arg in previous_bull_arg.arguments:
                user_lines.append(f"  - {arg}")

        user_lines.append(
            '\nRespond ONLY with valid JSON:\n'
            '{"stance": "SHORT", "confidence": <float>, "arguments": [...], '
            '"evidence": [...], "counter_addressed": [...]}'
        )

        messages = [
            {"role": "system", "content": BEAR_RESEARCHER_SYSTEM},
            {"role": "user", "content": "\n".join(user_lines)},
        ]

        raw = await self._router.route("debate", messages)
        parsed = _parse_json_response(raw)

        return DebateArgument(
            side="bear",
            round_number=round_num,
            stance=parsed.get("stance", "SHORT"),
            confidence=float(parsed.get("confidence", 0.5)),
            arguments=parsed.get("arguments", []),
            evidence=parsed.get("evidence", []),
            counter_addressed=parsed.get("counter_addressed", []),
            raw_response=raw,
        )
