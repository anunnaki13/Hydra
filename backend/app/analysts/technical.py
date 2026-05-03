import json
from typing import Any

from app.analysts.base import AnalystOutput, BaseAnalyst
from app.llm.router import LLMRouter
from app.prompts.analyst_prompts import TECHNICAL_SYSTEM
from app.stats.indicators import prepare_technical_context


class TechnicalAnalyst(BaseAnalyst):
    def __init__(self, router: LLMRouter) -> None:
        super().__init__(router)

    async def analyze(self, context: dict[str, Any]) -> AnalystOutput:
        symbol: str = context["symbol"]
        candles_1h: list[dict] = context.get("candles_1h", [])
        candles_4h: list[dict] = context.get("candles_4h", [])

        tech_ctx = prepare_technical_context(candles_1h, candles_4h)

        user_content = self._build_user_message(symbol, tech_ctx)

        messages = [
            {"role": "system", "content": TECHNICAL_SYSTEM},
            {"role": "user", "content": user_content},
        ]

        raw_response = await self.router.route("analyst", messages)
        parsed = self._parse_json_response(raw_response)

        return AnalystOutput(
            analyst_type="technical",
            bias=parsed.get("bias", "neutral"),
            confidence=float(parsed.get("confidence", 0.5)),
            key_points=parsed.get("key_points", []),
            data_summary=tech_ctx,
            raw_response=raw_response,
        )

    def _build_user_message(self, symbol: str, tech_ctx: dict[str, Any]) -> str:
        lines: list[str] = [f"Analyze technical indicators for {symbol}.\n"]

        for tf_label in ("1h", "4h"):
            tf = tech_ctx.get(tf_label)
            if not tf:
                continue

            bb = tf["bollinger_bands"]
            macd = tf["macd"]
            sr = tf["support_resistance"]
            vp = tf["volume_profile"]

            lines.append(f"=== {tf_label.upper()} Timeframe ===")
            lines.append(f"Current Price : {tf['current_price']}")
            lines.append(f"Market Regime : {tf['market_regime']}")
            lines.append(f"RSI (14)      : {tf['rsi']}")
            lines.append(
                f"MACD          : macd={macd['macd']}, signal={macd['signal']}, histogram={macd['histogram']}"
            )
            lines.append(
                f"Bollinger     : upper={bb['upper']}, middle={bb['middle']}, lower={bb['lower']}, "
                f"width={bb['width']}, %B={bb['percent_b']}"
            )
            lines.append(f"ATR (14)      : {tf['atr']}")
            lines.append(
                f"Support/Res   : support={sr['support']}, resistance={sr['resistance']}"
            )
            lines.append(
                f"Volume        : avg={vp['avg_volume']}, ratio={vp['volume_ratio']} (current vs 20-bar avg)"
            )
            lines.append("")

        return "\n".join(lines)
