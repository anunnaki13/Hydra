from typing import Any

from app.analysts.base import AnalystOutput, BaseAnalyst
from app.llm.router import LLMRouter
from app.prompts.analyst_prompts import MACRO_SYSTEM


def _interpret_macro(indicator: str, value: float, change_1d: float, change_1w: float) -> str:
    if indicator == "DXY":
        direction = "strengthening" if change_1d > 0 else "weakening"
        implication = "bearish for risk assets" if change_1d > 0 else "supportive for risk assets"
        return f"DXY {direction} ({change_1d:+.2f}% 1d, {change_1w:+.2f}% 1w) — {implication}"

    if indicator == "VIX":
        regime = "risk-off (elevated fear)" if value > 25 else "risk-on (complacency)" if value < 15 else "moderate risk appetite"
        return f"VIX at {value:.2f} — {regime}"

    if indicator == "SPX":
        direction = "rallying" if change_1d > 0 else "selling off"
        implication = "positive for crypto risk appetite" if change_1d > 0 else "negative for crypto risk appetite"
        return f"SPX {direction} ({change_1d:+.2f}% 1d) — {implication}"

    if indicator == "GOLD":
        signal = "safe-haven demand rising" if change_1d > 0 else "safe-haven demand falling"
        return f"GOLD {change_1d:+.2f}% 1d — {signal}"

    if indicator == "BTC_DOMINANCE":
        trend = "rising (alt weakness, BTC resilience)" if change_1d > 0 else "falling (capital rotating to alts)"
        return f"BTC Dominance {value:.2f}% — {trend}"

    return f"{indicator}: {value:.4f} ({change_1d:+.2f}% 1d, {change_1w:+.2f}% 1w)"


class MacroAnalyst(BaseAnalyst):
    def __init__(self, router: LLMRouter) -> None:
        super().__init__(router)

    async def analyze(self, context: dict[str, Any]) -> AnalystOutput:
        symbol: str = context["symbol"]
        macro_data: dict[str, Any] = context.get("macro_data", {})

        macro_ctx = self._build_macro_context(macro_data)

        user_content = self._build_user_message(symbol, macro_ctx)

        messages = [
            {"role": "system", "content": MACRO_SYSTEM},
            {"role": "user", "content": user_content},
        ]

        raw_response = await self.router.route("analyst", messages)
        parsed = self._parse_json_response(raw_response)

        return AnalystOutput(
            analyst_type="macro",
            bias=parsed.get("bias", "neutral"),
            confidence=float(parsed.get("confidence", 0.5)),
            key_points=parsed.get("key_points", []),
            data_summary=macro_ctx,
            raw_response=raw_response,
        )

    def _build_macro_context(self, macro_data: dict[str, Any]) -> dict[str, Any]:
        processed: dict[str, Any] = {}
        for indicator, data in macro_data.items():
            value = float(data.get("value", 0.0))
            change_1d = float(data.get("change_1d_pct", 0.0))
            change_1w = float(data.get("change_1w_pct", 0.0))
            processed[indicator] = {
                "value": value,
                "change_1d_pct": change_1d,
                "change_1w_pct": change_1w,
                "interpretation": _interpret_macro(indicator, value, change_1d, change_1w),
            }
        return processed

    def _build_user_message(self, symbol: str, macro_ctx: dict[str, Any]) -> str:
        lines: list[str] = [f"Analyze the macro environment for {symbol}.\n"]
        lines.append("Macro Indicators:")

        preferred_order = ["DXY", "VIX", "SPX", "GOLD", "BTC_DOMINANCE"]
        ordered_keys = [k for k in preferred_order if k in macro_ctx] + [
            k for k in macro_ctx if k not in preferred_order
        ]

        for key in ordered_keys:
            data = macro_ctx[key]
            lines.append(
                f"  {key:20s}: value={data['value']:.4f}, "
                f"1d={data['change_1d_pct']:+.2f}%, "
                f"1w={data['change_1w_pct']:+.2f}%"
            )
            lines.append(f"    → {data['interpretation']}")

        return "\n".join(lines)
