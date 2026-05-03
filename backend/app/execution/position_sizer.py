def calculate_position_size(
    portfolio_equity: float,
    confidence: float,
    max_position_pct: float,
    current_price: float,
    leverage: float = 1.0,
) -> dict:
    # Simplified Kelly: f* = p - (1-p) = 2p - 1, where p = confidence
    kelly_fraction = 2.0 * confidence - 1.0

    # Never short the Kelly or exceed the max allowed allocation
    kelly_fraction = max(0.01, min(kelly_fraction, max_position_pct))

    notional_value = portfolio_equity * kelly_fraction * leverage
    contracts = round(notional_value / current_price, 3) if current_price > 0 else 0.0
    position_pct = kelly_fraction

    return {
        "notional_value": round(notional_value, 4),
        "contracts": contracts,
        "position_pct": round(position_pct, 6),
        "leverage": leverage,
    }


def calculate_sl_tp(
    entry_price: float,
    action: str,        # "LONG" | "SHORT"
    stop_loss_pct: float,
    take_profit_pct: float,
) -> dict:
    if action.upper() == "LONG":
        stop_loss = entry_price * (1.0 - stop_loss_pct)
        take_profit = entry_price * (1.0 + take_profit_pct)
    else:
        stop_loss = entry_price * (1.0 + stop_loss_pct)
        take_profit = entry_price * (1.0 - take_profit_pct)

    return {
        "stop_loss": round(stop_loss, 4),
        "take_profit": round(take_profit, 4),
    }
