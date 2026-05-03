import math
from typing import Any

from app.analysts.base import AnalystOutput, BaseAnalyst
from app.llm.router import LLMRouter
from app.prompts.analyst_prompts import QUANT_SYSTEM
from app.stats.indicators import calc_ema, get_market_regime, to_series


def _calc_volatility(closes: list[float], period: int = 24) -> float:
    if len(closes) < 2:
        return 0.0

    window = closes[-period:] if len(closes) >= period else closes
    returns = [
        (window[i] - window[i - 1]) / window[i - 1]
        for i in range(1, len(window))
        if window[i - 1] != 0.0
    ]
    if not returns:
        return 0.0

    mean_r = sum(returns) / len(returns)
    variance = sum((r - mean_r) ** 2 for r in returns) / len(returns)
    return round(math.sqrt(variance), 6)


def _calc_mean_reversion_signal(closes: list[float], period: int = 20) -> float:
    """Z-score of current price vs rolling mean: (current - mean) / std."""
    if len(closes) < period:
        return 0.0

    window = closes[-period:]
    mean = sum(window) / period
    variance = sum((x - mean) ** 2 for x in window) / period
    std = math.sqrt(variance)

    if std == 0.0:
        return 0.0

    return round((closes[-1] - mean) / std, 4)


def _calc_momentum_score(closes: list[float], days: int = 7) -> float:
    """Sum of daily returns over the last `days` periods."""
    if len(closes) < days + 1:
        return 0.0

    window = closes[-(days + 1):]
    returns = [
        (window[i] - window[i - 1]) / window[i - 1]
        for i in range(1, len(window))
        if window[i - 1] != 0.0
    ]
    return round(sum(returns), 6)


class QuantAnalyst(BaseAnalyst):
    def __init__(self, router: LLMRouter) -> None:
        super().__init__(router)

    async def analyze(self, context: dict[str, Any]) -> AnalystOutput:
        symbol: str = context["symbol"]
        candles_1h: list[dict] = context.get("candles_1h", [])
        candles_4h: list[dict] = context.get("candles_4h", [])
        candles_1d: list[dict] = context.get("candles_1d", [])

        quant_ctx = self._compute_quant_metrics(candles_1h, candles_4h, candles_1d)

        user_content = self._build_user_message(symbol, quant_ctx)

        messages = [
            {"role": "system", "content": QUANT_SYSTEM},
            {"role": "user", "content": user_content},
        ]

        raw_response = await self.router.route("analyst", messages)
        parsed = self._parse_json_response(raw_response)

        return AnalystOutput(
            analyst_type="quant",
            bias=parsed.get("bias", "neutral"),
            confidence=float(parsed.get("confidence", 0.5)),
            key_points=parsed.get("key_points", []),
            data_summary=quant_ctx,
            raw_response=raw_response,
        )

    def _compute_quant_metrics(
        self,
        candles_1h: list[dict],
        candles_4h: list[dict],
        candles_1d: list[dict],
    ) -> dict[str, Any]:
        closes_1h = to_series(candles_1h)["close"] if candles_1h else []
        closes_4h = to_series(candles_4h)["close"] if candles_4h else []
        closes_1d = to_series(candles_1d)["close"] if candles_1d else []

        current_price = closes_1h[-1] if closes_1h else (closes_1d[-1] if closes_1d else 0.0)

        return {
            "current_price": current_price,
            "volatility_24h": _calc_volatility(closes_1h, period=24),
            "volatility_7d": _calc_volatility(closes_1d, period=7),
            "mean_reversion_signal_1h": _calc_mean_reversion_signal(closes_1h, period=20),
            "mean_reversion_signal_1d": _calc_mean_reversion_signal(closes_1d, period=20),
            "momentum_score_7d": _calc_momentum_score(closes_1d, days=7),
            "market_regime_1h": get_market_regime(closes_1h) if len(closes_1h) >= 50 else "unknown",
            "market_regime_4h": get_market_regime(closes_4h) if len(closes_4h) >= 50 else "unknown",
            "btc_correlation_hint": "cross-asset correlation data available in macro analysis",
        }

    def _build_user_message(self, symbol: str, quant_ctx: dict[str, Any]) -> str:
        lines: list[str] = [f"Analyze quantitative metrics for {symbol}.\n"]
        lines.append(f"Current Price            : {quant_ctx['current_price']}")
        lines.append(f"Volatility (24h, 1h bars): {quant_ctx['volatility_24h']} (std dev of returns)")
        lines.append(f"Volatility (7d, daily)   : {quant_ctx['volatility_7d']}")
        lines.append(
            f"Mean Reversion Z-score   : {quant_ctx['mean_reversion_signal_1h']} (1h/20-bar) "
            f"| {quant_ctx['mean_reversion_signal_1d']} (1d/20-bar)"
        )
        lines.append(
            f"Momentum Score (7d sum)  : {quant_ctx['momentum_score_7d']} "
            "(positive = upward drift, negative = downward)"
        )
        lines.append(f"Market Regime 1h         : {quant_ctx['market_regime_1h']}")
        lines.append(f"Market Regime 4h         : {quant_ctx['market_regime_4h']}")
        lines.append(f"BTC Correlation          : {quant_ctx['btc_correlation_hint']}")
        return "\n".join(lines)
