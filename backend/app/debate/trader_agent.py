import json
import re
from dataclasses import dataclass

from app.analysts.base import AnalystOutput
from app.debate.moderator import DebateResult
from app.debate.risk_manager import RiskAssessment
from app.llm.router import LLMRouter
from app.prompts.debate_prompts import TRADER_DECISION_SYSTEM

MIN_CONFIDENCE_TO_TRADE = 0.65


@dataclass
class TradingDecision:
    action: str
    confidence: float
    entry_price: float | None
    stop_loss_pct: float
    take_profit_pct: float
    position_size_pct: float
    reasoning: str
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


_HOLD_DECISION = TradingDecision(
    action="HOLD",
    confidence=0.0,
    entry_price=None,
    stop_loss_pct=0.0,
    take_profit_pct=0.0,
    position_size_pct=0.0,
    reasoning="Risk assessment did not approve trading.",
    raw_response="",
)


class TraderDecisionAgent:
    def __init__(self, router: LLMRouter) -> None:
        self._router = router

    async def decide(
        self,
        debate_result: DebateResult,
        risk_assessment: RiskAssessment,
        analyst_outputs: list[AnalystOutput],
        current_price: float,
    ) -> TradingDecision:
        if not risk_assessment.approved:
            return _HOLD_DECISION

        user_content = self._build_prompt(
            debate_result, risk_assessment, analyst_outputs, current_price
        )
        messages = [
            {"role": "system", "content": TRADER_DECISION_SYSTEM},
            {"role": "user", "content": user_content},
        ]

        raw = await self._router.route("trader", messages)
        parsed = _parse_json_response(raw)

        action = str(parsed.get("action", "HOLD")).upper()
        confidence = float(parsed.get("confidence", 0.0))

        # Low-confidence override: never trade on weak conviction
        if confidence < MIN_CONFIDENCE_TO_TRADE:
            action = "HOLD"

        raw_size = float(parsed.get("position_size_pct", 0.0))
        position_size_pct = min(raw_size, risk_assessment.max_position_size_pct)

        return TradingDecision(
            action=action,
            confidence=confidence,
            entry_price=parsed.get("entry_price"),
            stop_loss_pct=float(parsed.get("stop_loss_pct", 0.02)),
            take_profit_pct=float(parsed.get("take_profit_pct", 0.04)),
            position_size_pct=position_size_pct,
            reasoning=parsed.get("reasoning", ""),
            raw_response=raw,
        )

    def _build_prompt(
        self,
        debate_result: DebateResult,
        risk_assessment: RiskAssessment,
        analyst_outputs: list[AnalystOutput],
        current_price: float,
    ) -> str:
        analyst_lines = ["Analyst Team Summary:"]
        for ao in analyst_outputs:
            analyst_lines.append(
                f"  [{ao.analyst_type.upper()}] bias={ao.bias}, confidence={ao.confidence:.2f}"
            )

        warnings_str = (
            "\n".join(f"  ⚠ {w}" for w in risk_assessment.warnings)
            if risk_assessment.warnings
            else "  None"
        )

        lines = analyst_lines + [
            "",
            "Debate Outcome:",
            f"  Dominant side     : {debate_result.dominant_side}",
            f"  Convergence score : {debate_result.convergence_score:.2f}",
            f"  Avg bull conf     : {debate_result.avg_bull_confidence:.2f}",
            f"  Avg bear conf     : {debate_result.avg_bear_confidence:.2f}",
            f"  Rounds completed  : {debate_result.rounds_completed}",
            "",
            "Risk Assessment:",
            f"  Risk level        : {risk_assessment.risk_level}",
            f"  Max position size : {risk_assessment.max_position_size_pct:.2%}",
            "  Warnings:",
            warnings_str,
            "",
            f"Current price: {current_price}",
            "",
            "Make the final trading decision. Set entry_price to null to use market order.",
            'Respond ONLY with valid JSON:\n'
            '{"action": "LONG|SHORT|HOLD", "confidence": <float>, "entry_price": <float|null>, '
            '"stop_loss_pct": <float>, "take_profit_pct": <float>, '
            '"position_size_pct": <float>, "reasoning": "..."}',
        ]

        return "\n".join(lines)
