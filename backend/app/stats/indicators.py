import math
from typing import Any


def to_series(candles: list[dict[str, Any]]) -> dict[str, list[float]]:
    return {
        "open": [float(c["open"]) for c in candles],
        "high": [float(c["high"]) for c in candles],
        "low": [float(c["low"]) for c in candles],
        "close": [float(c["close"]) for c in candles],
        "volume": [float(c["volume"]) for c in candles],
        "timestamps": [c["timestamp"] for c in candles],
    }


def calc_rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0

    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))

    # Initial averages over first `period` deltas
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    # Wilder smoothing over remaining deltas
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_loss == 0.0:
        return 100.0

    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def calc_ema(closes: list[float], period: int) -> list[float]:
    if not closes:
        return []

    k = 2.0 / (period + 1)
    ema_values: list[float] = [closes[0]]

    for price in closes[1:]:
        ema_values.append(price * k + ema_values[-1] * (1.0 - k))

    return ema_values


def calc_macd(closes: list[float]) -> dict[str, float]:
    if len(closes) < 26:
        return {"macd": 0.0, "signal": 0.0, "histogram": 0.0}

    ema12 = calc_ema(closes, 12)
    ema26 = calc_ema(closes, 26)

    macd_line = [ema12[i] - ema26[i] for i in range(len(closes))]
    signal_line = calc_ema(macd_line, 9)

    macd_val = macd_line[-1]
    signal_val = signal_line[-1]
    return {
        "macd": round(macd_val, 8),
        "signal": round(signal_val, 8),
        "histogram": round(macd_val - signal_val, 8),
    }


def calc_bollinger_bands(
    closes: list[float], period: int = 20, std_dev: float = 2.0
) -> dict[str, float]:
    if len(closes) < period:
        last = closes[-1] if closes else 0.0
        return {"upper": last, "middle": last, "lower": last, "width": 0.0, "percent_b": 0.5}

    window = closes[-period:]
    middle = sum(window) / period
    variance = sum((x - middle) ** 2 for x in window) / period
    std = math.sqrt(variance)
    band = std_dev * std

    upper = middle + band
    lower = middle - band
    width = (upper - lower) / middle if middle != 0.0 else 0.0

    current = closes[-1]
    denom = upper - lower
    percent_b = (current - lower) / denom if denom != 0.0 else 0.5

    return {
        "upper": round(upper, 8),
        "middle": round(middle, 8),
        "lower": round(lower, 8),
        "width": round(width, 6),
        "percent_b": round(percent_b, 4),
    }


def calc_atr(
    candles_high: list[float],
    candles_low: list[float],
    candles_close: list[float],
    period: int = 14,
) -> float:
    if len(candles_close) < 2:
        return 0.0

    true_ranges: list[float] = []
    for i in range(1, len(candles_close)):
        hl = candles_high[i] - candles_low[i]
        hc = abs(candles_high[i] - candles_close[i - 1])
        lc = abs(candles_low[i] - candles_close[i - 1])
        true_ranges.append(max(hl, hc, lc))

    if len(true_ranges) < period:
        return sum(true_ranges) / len(true_ranges) if true_ranges else 0.0

    # Wilder smoothing
    atr = sum(true_ranges[:period]) / period
    for tr in true_ranges[period:]:
        atr = (atr * (period - 1) + tr) / period

    return round(atr, 8)


def calc_volume_profile(candles: list[dict[str, Any]]) -> dict[str, float]:
    if not candles:
        return {"avg_volume": 0.0, "volume_ratio": 1.0}

    volumes = [float(c["volume"]) for c in candles]
    window = volumes[-20:] if len(volumes) >= 20 else volumes
    avg_volume = sum(window) / len(window)
    current_volume = volumes[-1]
    volume_ratio = current_volume / avg_volume if avg_volume != 0.0 else 1.0

    return {
        "avg_volume": round(avg_volume, 2),
        "volume_ratio": round(volume_ratio, 4),
    }


def calc_support_resistance(closes: list[float], period: int = 20) -> dict[str, float]:
    if not closes:
        return {"support": 0.0, "resistance": 0.0}

    window = closes[-period:] if len(closes) >= period else closes
    return {
        "support": round(min(window), 8),
        "resistance": round(max(window), 8),
    }


def get_market_regime(closes: list[float]) -> str:
    if len(closes) < 50:
        return "ranging"

    ema20 = calc_ema(closes, 20)
    ema50 = calc_ema(closes, 50)

    current_ema20 = ema20[-1]
    current_ema50 = ema50[-1]

    # Measure how consistently price has trended by comparing EMA spread over recent bars
    spread_pct = (current_ema20 - current_ema50) / current_ema50 if current_ema50 != 0.0 else 0.0

    # Approximate trend strength: std dev of last 14 EMA20 changes relative to mean price
    recent_ema20 = ema20[-14:]
    if len(recent_ema20) >= 2:
        changes = [abs(recent_ema20[i] - recent_ema20[i - 1]) for i in range(1, len(recent_ema20))]
        avg_change = sum(changes) / len(changes)
        # Normalise by current price to get a dimensionless volatility proxy
        directional_strength = avg_change / closes[-1] if closes[-1] != 0.0 else 0.0
    else:
        directional_strength = 0.0

    # Use both the EMA spread and directional strength to classify regime
    if spread_pct > 0.005 and directional_strength > 0.0005:
        return "trending_up"
    if spread_pct < -0.005 and directional_strength > 0.0005:
        return "trending_down"
    return "ranging"


def prepare_technical_context(
    candles_1h: list[dict[str, Any]],
    candles_4h: list[dict[str, Any]],
) -> dict[str, Any]:
    def _build_tf_context(candles: list[dict[str, Any]], label: str) -> dict[str, Any]:
        if not candles:
            return {}

        s = to_series(candles)
        closes = s["close"]
        highs = s["high"]
        lows = s["low"]

        return {
            "timeframe": label,
            "current_price": round(closes[-1], 8) if closes else 0.0,
            "rsi": round(calc_rsi(closes), 2),
            "macd": calc_macd(closes),
            "bollinger_bands": calc_bollinger_bands(closes),
            "atr": calc_atr(highs, lows, closes),
            "support_resistance": calc_support_resistance(closes),
            "volume_profile": calc_volume_profile(candles),
            "market_regime": get_market_regime(closes),
        }

    return {
        "1h": _build_tf_context(candles_1h, "1h"),
        "4h": _build_tf_context(candles_4h, "4h"),
    }
