import json
import re
from dataclasses import dataclass

from app.debate.moderator import DebateResult
from app.llm.router import LLMRouter
from app.prompts.debate_prompts import RISK_MANAGER_SYSTEM

HARD_LIMITS: dict = {
    "max_open_positions": 3,
    "max_daily_loss_pct": -5.0,
    "extreme_funding_rate": 0.05,
    "extreme_vix": 40.0,
    "min_debate_confidence": 0.55,
    "neutral_debate_veto": True,
}


@dataclass
class RiskAssessment:
    approved: bool
    veto_reason: str | None
    risk_level: str
    max_position_size_pct: float
    warnings: list[str]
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


def _check_hard_limits(
    debate_result: DebateResult,
    market_context: dict,
) -> tuple[bool, str | None]:
    if market_context.get("open_positions_count", 0) >= HARD_LIMITS["max_open_positions"]:
        return False, (
            f"Max open positions reached ({HARD_LIMITS['max_open_positions']})"
        )

    daily_pnl = market_context.get("daily_pnl_pct", 0.0)
    if daily_pnl < HARD_LIMITS["max_daily_loss_pct"]:
        return False, f"Daily loss limit breached: {daily_pnl:.2f}%"

    funding_rate = market_context.get("funding_rate", 0.0)
    if abs(funding_rate) > HARD_LIMITS["extreme_funding_rate"]:
        return False, f"Extreme funding rate: {funding_rate:.4f}%"

    vix = market_context.get("vix", 0.0)
    if vix > HARD_LIMITS["extreme_vix"]:
        return False, f"VIX too high: {vix:.2f}"

    if HARD_LIMITS["neutral_debate_veto"] and debate_result.dominant_side == "neutral":
        return False, "Debate ended with no clear dominant side"

    dominant_confidence = (
        debate_result.avg_bull_confidence
        if debate_result.dominant_side == "bull"
        else debate_result.avg_bear_confidence
    )
    if dominant_confidence < HARD_LIMITS["min_debate_confidence"]:
        return False, (
            f"Dominant side confidence too low: {dominant_confidence:.2f} "
            f"(min {HARD_LIMITS['min_debate_confidence']})"
        )

    return True, None


class RiskManager:
    def __init__(self, router: LLMRouter) -> None:
        self._router = router

    async def assess(
        self,
        debate_result: DebateResult,
        market_context: dict,
    ) -> RiskAssessment:
        passed, veto_reason = _check_hard_limits(debate_result, market_context)

        if not passed:
            return RiskAssessment(
                approved=False,
                veto_reason=veto_reason,
                risk_level="extreme",
                max_position_size_pct=0.0,
                warnings=[veto_reason] if veto_reason else [],
                raw_response="",
            )

        user_content = self._build_prompt(debate_result, market_context)
        messages = [
            {"role": "system", "content": RISK_MANAGER_SYSTEM},
            {"role": "user", "content": user_content},
        ]

        raw = await self._router.route("risk", messages)
        parsed = _parse_json_response(raw)

        return RiskAssessment(
            approved=bool(parsed.get("approved", False)),
            veto_reason=None if parsed.get("approved", False) else parsed.get("reasoning", "LLM veto"),
            risk_level=parsed.get("risk_level", "high"),
            max_position_size_pct=float(parsed.get("max_position_size_pct", 0.02)),
            warnings=parsed.get("warnings", []),
            raw_response=raw,
        )

    def _build_prompt(self, debate_result: DebateResult, market_context: dict) -> str:
        bull_args = debate_result.bull_arguments[-1].arguments if debate_result.bull_arguments else []
        bear_args = debate_result.bear_arguments[-1].arguments if debate_result.bear_arguments else []

        lines = [
            "Assess the risk of entering a trade given the following context.\n",
            f"Dominant side      : {debate_result.dominant_side}",
            f"Convergence score  : {debate_result.convergence_score:.2f} (0=total disagreement, 1=full agreement)",
            f"Avg bull confidence: {debate_result.avg_bull_confidence:.2f}",
            f"Avg bear confidence: {debate_result.avg_bear_confidence:.2f}",
            f"Rounds completed   : {debate_result.rounds_completed}",
            "",
            "Bull's final arguments:",
        ]
        for arg in bull_args:
            lines.append(f"  - {arg}")
        lines.append("Bear's final arguments:")
        for arg in bear_args:
            lines.append(f"  - {arg}")

        lines += [
            "",
            "Market Context:",
            f"  Funding rate      : {market_context.get('funding_rate', 0.0):+.6f}%",
            f"  VIX               : {market_context.get('vix', 0.0):.2f}",
            f"  Portfolio equity  : ${market_context.get('portfolio_equity', 0.0):,.2f}",
            f"  Open positions    : {market_context.get('open_positions_count', 0)}",
            f"  Daily PnL         : {market_context.get('daily_pnl_pct', 0.0):+.2f}%",
            "",
            'Respond ONLY with valid JSON:\n'
            '{"approved": <bool>, "risk_level": "low|medium|high|extreme", '
            '"max_position_size_pct": <float>, "warnings": [...], "reasoning": "..."}',
        ]

        return "\n".join(lines)
