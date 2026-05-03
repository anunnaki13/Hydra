# 08 — Execution Layer

## 🎯 Filosofi

Execution layer adalah **last line of defense**. Setiap decision dari AI harus lewat:
1. **Deterministic safety rules** (hard-coded, NOT LLM)
2. **Position sizing math** (Kelly atau fractional)
3. **Order placement** dengan SL/TP
4. **Continuous monitoring** untuk early exit

---

## 🛡️ Safety Rules (Hard Limits)

`hydra/execution/safety_rules.py`:

```python
"""
Deterministic safety checks - last gate before any trade execution.
NEVER override these. Even if AI says yes, these rules can say no.
"""
from typing import Optional
from datetime import datetime, timedelta
from decimal import Decimal
from loguru import logger

from hydra.config import settings
from hydra.execution.portfolio import get_portfolio_state
from hydra.memory.mid_term import get_recent_trades


async def safety_check(decision: dict) -> dict:
    """
    Run all safety checks. Returns {passed: bool, reason: str}.
    """
    checks = [
        _check_confidence,
        _check_position_size,
        _check_leverage,
        _check_max_open_positions,
        _check_no_duplicate_position,
        _check_cooldown_after_loss,
        _check_daily_loss_limit,
        _check_funding_rate_extreme,
        _check_rr_ratio,
        _check_required_fields,
        _check_paper_trading_only,
    ]
    
    for check in checks:
        result = await check(decision)
        if not result["passed"]:
            logger.warning(f"Safety check failed: {result['reason']}")
            return result
    
    return {"passed": True, "reason": None}


async def _check_confidence(decision: dict) -> dict:
    if decision.get("confidence", 0) < settings.trading.min_confidence:
        return {
            "passed": False,
            "reason": f"Confidence {decision.get('confidence')} below {settings.trading.min_confidence}",
        }
    return {"passed": True}


async def _check_position_size(decision: dict) -> dict:
    if decision.get("size_pct_of_equity", 0) > settings.trading.max_position_pct:
        return {
            "passed": False,
            "reason": f"Position size {decision['size_pct_of_equity']*100}% exceeds {settings.trading.max_position_pct*100}%",
        }
    if decision.get("size_pct_of_equity", 0) <= 0:
        return {"passed": False, "reason": "Invalid position size"}
    return {"passed": True}


async def _check_leverage(decision: dict) -> dict:
    if decision.get("leverage", 1) > settings.trading.max_leverage:
        return {
            "passed": False,
            "reason": f"Leverage {decision['leverage']}x exceeds {settings.trading.max_leverage}x",
        }
    return {"passed": True}


async def _check_max_open_positions(decision: dict) -> dict:
    portfolio = await get_portfolio_state()
    if portfolio["open_count"] >= settings.trading.max_positions:
        return {
            "passed": False,
            "reason": f"Already at max {settings.trading.max_positions} open positions",
        }
    return {"passed": True}


async def _check_no_duplicate_position(decision: dict) -> dict:
    portfolio = await get_portfolio_state()
    for pos in portfolio["positions"]:
        if pos["symbol"] == decision["symbol"]:
            return {
                "passed": False,
                "reason": f"Already have open position on {decision['symbol']}",
            }
    return {"passed": True}


async def _check_cooldown_after_loss(decision: dict) -> dict:
    """After 2 losses in a row, force cooldown."""
    recent = await get_recent_trades(decision["symbol"], limit=2)
    if len(recent) >= 2 and all(t["pnl_usd"] < 0 for t in recent):
        last_close = recent[0]["closed_at"]
        cooldown = timedelta(hours=settings.risk.cooldown_after_loss_hours)
        if datetime.utcnow() - last_close < cooldown:
            return {
                "passed": False,
                "reason": f"Cooldown after consecutive losses ({cooldown})",
            }
    return {"passed": True}


async def _check_daily_loss_limit(decision: dict) -> dict:
    """Stop trading if daily PnL exceeds max drawdown."""
    portfolio = await get_portfolio_state()
    if portfolio.get("daily_pnl_pct", 0) < -settings.risk.max_drawdown_pct:
        return {
            "passed": False,
            "reason": f"Daily drawdown limit hit ({portfolio['daily_pnl_pct']*100:.1f}%)",
        }
    return {"passed": True}


async def _check_funding_rate_extreme(decision: dict) -> dict:
    """Avoid trades when funding is extreme (high cost or contrarian signal)."""
    # Get latest funding from data
    from hydra.data.bybit_client import BybitClient
    bybit = BybitClient()
    ticker = await bybit.get_ticker(decision["symbol"])
    funding = float(ticker["funding_rate"])
    
    if abs(funding) > 0.001:  # 0.1% per 8h is extreme
        return {
            "passed": False,
            "reason": f"Funding rate extreme: {funding*100:.3f}%",
        }
    return {"passed": True}


async def _check_rr_ratio(decision: dict) -> dict:
    """Risk/reward must be at least 1.5:1."""
    entry = decision.get("entry_price", 0)
    sl = decision.get("stop_loss", 0)
    tp = decision.get("take_profit_1", 0)
    
    if not all([entry, sl, tp]):
        return {"passed": False, "reason": "Missing entry/sl/tp"}
    
    if decision["action"] == "LONG":
        risk = abs(entry - sl)
        reward = abs(tp - entry)
    else:  # SHORT
        risk = abs(sl - entry)
        reward = abs(entry - tp)
    
    if risk == 0:
        return {"passed": False, "reason": "Stop loss equals entry"}
    
    rr = reward / risk
    if rr < settings.risk.min_rr_ratio:
        return {
            "passed": False,
            "reason": f"R:R {rr:.2f} below minimum {settings.risk.min_rr_ratio}",
        }
    return {"passed": True}


async def _check_required_fields(decision: dict) -> dict:
    required = ["action", "symbol", "size_pct_of_equity", "leverage", "stop_loss", "take_profit_1"]
    missing = [f for f in required if f not in decision or decision[f] is None]
    if missing:
        return {"passed": False, "reason": f"Missing fields: {missing}"}
    return {"passed": True}


async def _check_paper_trading_only(decision: dict) -> dict:
    """Until explicitly enabled, only allow paper trading."""
    if not settings.trading.paper_trading:
        if not settings.trading.live_trading_enabled:
            return {
                "passed": False,
                "reason": "Live trading not enabled. Set LIVE_TRADING_ENABLED=true to override.",
            }
    return {"passed": True}
```

---

## 📐 Position Sizing

`hydra/execution/position_sizer.py`:

```python
"""
Position sizing: convert decision % to actual quantity.
Supports Kelly criterion and fractional sizing.
"""
from decimal import Decimal
from loguru import logger

from hydra.stats.kelly import kelly_fraction
from hydra.config import settings


def calculate_position_quantity(
    decision: dict,
    equity_usd: Decimal,
    current_price: Decimal,
    contract_size: Decimal = Decimal("1"),
    qty_step: Decimal = Decimal("0.001"),
) -> Decimal:
    """
    Convert decision into actual contract quantity.
    
    Args:
        decision: trader decision dict
        equity_usd: current account equity
        current_price: current market price
        contract_size: contract size (1 for linear perpetual)
        qty_step: minimum increment (e.g. 0.001 for BTC)
    
    Returns:
        Decimal quantity to trade
    """
    size_pct = Decimal(str(decision["size_pct_of_equity"]))
    leverage = Decimal(str(decision.get("leverage", 1)))
    
    # Notional value to trade
    notional_usd = equity_usd * size_pct * leverage
    
    # Convert to base currency quantity
    qty = notional_usd / current_price
    
    # Round down to qty_step
    qty = (qty // qty_step) * qty_step
    
    logger.info(
        f"Position size: {size_pct*100}% × {leverage}x = ${notional_usd:.2f} "
        f"= {qty} contracts @ ${current_price}"
    )
    return qty


def calculate_kelly_size(
    win_rate: float,
    avg_win_pct: float,
    avg_loss_pct: float,
    kelly_fraction_multiplier: float = 0.25,  # Always use fractional Kelly
) -> float:
    """
    Use historical win rate to compute Kelly position size.
    Fractional Kelly (1/4 Kelly typical) untuk safer sizing.
    """
    if avg_loss_pct == 0 or win_rate <= 0:
        return 0.0
    
    b = avg_win_pct / abs(avg_loss_pct)  # Win/loss ratio
    p = win_rate
    q = 1 - p
    
    full_kelly = (b * p - q) / b
    
    if full_kelly <= 0:
        return 0.0
    
    fractional = full_kelly * kelly_fraction_multiplier
    
    # Cap at max
    return min(fractional, settings.trading.max_position_pct)
```

---

## 📝 Paper Executor

`hydra/execution/paper_executor.py`:

```python
"""
Paper trading executor - uses Bybit Demo/Testnet.
"""
from decimal import Decimal
from datetime import datetime
from loguru import logger

from hydra.data.bybit_client import BybitClient
from hydra.data.storage import save_position
from hydra.execution.position_sizer import calculate_position_quantity
from hydra.execution.portfolio import get_account_equity
from hydra.config import settings


class PaperExecutor:
    """Execute trades on Bybit Demo trading."""
    
    def __init__(self):
        self.bybit = BybitClient()
    
    async def execute(self, cycle_id: str, decision: dict) -> dict:
        """
        Execute the trade decision on Bybit demo.
        Returns position info.
        """
        symbol = decision["symbol"]
        action = decision["action"]
        
        if action == "HOLD":
            return {"status": "hold", "reason": "no action"}
        
        # Get current state
        equity = await get_account_equity()
        ticker = await self.bybit.get_ticker(symbol)
        current_price = ticker["last_price"]
        
        # Get instrument info untuk qty step
        instrument_info = await self._get_instrument_info(symbol)
        qty_step = Decimal(instrument_info["qty_step"])
        
        # Calculate quantity
        qty = calculate_position_quantity(
            decision=decision,
            equity_usd=equity,
            current_price=current_price,
            qty_step=qty_step,
        )
        
        if qty <= 0:
            logger.warning(f"Calculated quantity is 0 - skipping")
            return {"status": "skipped", "reason": "qty zero"}
        
        # Place order
        side = "Buy" if action == "LONG" else "Sell"
        
        order = await self.bybit.place_order(
            symbol=symbol,
            side=side,
            order_type=decision.get("entry_type", "Market").capitalize(),
            qty=str(qty),
            price=str(decision["entry_price"]) if decision.get("entry_type") == "limit" else None,
            stop_loss=str(decision["stop_loss"]),
            take_profit=str(decision["take_profit_1"]),
            leverage=decision.get("leverage", 1),
        )
        
        logger.info(f"Order placed: {order}")
        
        # Save position to DB
        position = {
            "cycle_id": cycle_id,
            "symbol": symbol,
            "side": "long" if action == "LONG" else "short",
            "entry_price": current_price,  # Update after fill
            "quantity": qty,
            "leverage": decision.get("leverage", 1),
            "stop_loss": Decimal(str(decision["stop_loss"])),
            "take_profit_1": Decimal(str(decision["take_profit_1"])),
            "take_profit_2": Decimal(str(decision.get("take_profit_2", 0))),
            "take_profit_3": Decimal(str(decision.get("take_profit_3", 0))),
            "status": "open",
            "opened_at": datetime.utcnow(),
            "bybit_order_id": order.get("orderId"),
        }
        await save_position(position)
        
        return {
            "status": "executed",
            "order_id": order.get("orderId"),
            "qty": str(qty),
            "side": side,
        }
    
    async def _get_instrument_info(self, symbol: str) -> dict:
        # Cache this in Redis for performance
        response = self.bybit.session.get_instruments_info(
            category="linear",
            symbol=symbol,
        )
        info = response["result"]["list"][0]
        return {
            "qty_step": info["lotSizeFilter"]["qtyStep"],
            "min_qty": info["lotSizeFilter"]["minOrderQty"],
            "max_qty": info["lotSizeFilter"]["maxOrderQty"],
            "tick_size": info["priceFilter"]["tickSize"],
        }
```

---

## 📊 Portfolio Tracking

`hydra/execution/portfolio.py`:

```python
"""
Portfolio state management.
"""
from decimal import Decimal
from datetime import datetime, date
from sqlalchemy import select, func, and_

from hydra.data.bybit_client import BybitClient
from hydra.data.storage import get_session
from hydra.data.models import Position, TradeOutcome


async def get_account_equity() -> Decimal:
    """Get current account equity from Bybit."""
    bybit = BybitClient()
    balance = await bybit.get_wallet_balance()
    return Decimal(balance["totalEquity"])


async def get_portfolio_state() -> dict:
    """Comprehensive portfolio snapshot."""
    bybit = BybitClient()
    
    # From Bybit
    balance = await bybit.get_wallet_balance()
    bybit_positions = await bybit.get_positions()
    
    equity = Decimal(balance["totalEquity"])
    
    # Active positions count
    active = [p for p in bybit_positions if Decimal(p["size"]) > 0]
    
    # Daily PnL from DB
    daily_pnl = await _get_daily_pnl()
    
    # Recent win rate
    win_rate_20 = await _get_recent_win_rate(20)
    
    # Last 3 trades summary
    last_trades = await _get_last_n_trade_summaries(3)
    
    return {
        "equity": equity,
        "available_balance": Decimal(balance.get("totalAvailableBalance", 0)),
        "open_count": len(active),
        "positions": [
            {
                "symbol": p["symbol"],
                "side": p["side"],
                "size": Decimal(p["size"]),
                "entry_price": Decimal(p["avgPrice"]),
                "unrealized_pnl": Decimal(p["unrealisedPnl"]),
                "leverage": int(p["leverage"]),
            }
            for p in active
        ],
        "daily_pnl_usd": daily_pnl["usd"],
        "daily_pnl_pct": daily_pnl["pct"],
        "win_rate_20": win_rate_20,
        "last_3_trades": last_trades,
        "recent_dd_pct": daily_pnl["pct"] if daily_pnl["pct"] < 0 else 0,
    }


async def _get_daily_pnl() -> dict:
    today_start = datetime.combine(date.today(), datetime.min.time())
    
    async with get_session() as session:
        result = await session.execute(
            select(func.sum(TradeOutcome.pnl_usd), func.sum(TradeOutcome.pnl_pct))
            .where(TradeOutcome.created_at >= today_start)
        )
        total_usd, total_pct = result.first()
    
    return {
        "usd": float(total_usd or 0),
        "pct": float(total_pct or 0) / 100,  # Convert to fraction
    }


async def _get_recent_win_rate(n: int = 20) -> float:
    async with get_session() as session:
        result = await session.execute(
            select(TradeOutcome.pnl_usd)
            .order_by(TradeOutcome.created_at.desc())
            .limit(n)
        )
        pnls = [r[0] for r in result.all()]
    
    if not pnls:
        return 0.0
    wins = sum(1 for p in pnls if p > 0)
    return wins / len(pnls)


async def _get_last_n_trade_summaries(n: int = 3) -> list:
    async with get_session() as session:
        result = await session.execute(
            select(TradeOutcome, Position)
            .join(Position, TradeOutcome.position_id == Position.id)
            .order_by(TradeOutcome.created_at.desc())
            .limit(n)
        )
        rows = result.all()
    
    return [
        {
            "symbol": pos.symbol,
            "side": pos.side,
            "pnl_pct": float(outcome.pnl_pct),
            "outcome": "win" if outcome.pnl_usd > 0 else "loss",
        }
        for outcome, pos in rows
    ]
```

---

## 👁️ Position Monitor

Background task untuk monitor open positions dan trigger early exit:

`hydra/execution/monitor.py`:

```python
"""
Background monitor untuk open positions.
Detects:
- SL/TP hit (let Bybit handle, but log)
- Time-based exit (max_hold_hours)
- Drastic adverse move (early exit before SL)
"""
import asyncio
from datetime import datetime, timedelta
from loguru import logger

from hydra.data.bybit_client import BybitClient
from hydra.data.storage import get_open_positions, mark_position_closed


class PositionMonitor:
    def __init__(self):
        self.bybit = BybitClient()
        self.running = False
    
    async def start(self, check_interval_seconds: int = 60):
        self.running = True
        while self.running:
            try:
                await self._check_positions()
            except Exception as e:
                logger.exception(f"Monitor error: {e}")
            await asyncio.sleep(check_interval_seconds)
    
    async def _check_positions(self):
        positions = await get_open_positions()
        if not positions:
            return
        
        # Get current prices
        for pos in positions:
            try:
                ticker = await self.bybit.get_ticker(pos.symbol)
                current_price = ticker["last_price"]
                
                # Check time-based exit
                hold_duration = datetime.utcnow() - pos.opened_at
                max_hold = timedelta(hours=24)  # Configurable
                
                if hold_duration > max_hold:
                    logger.info(f"Time exit triggered for {pos.symbol}")
                    await self._close_position(pos, "time_exit")
                
                # Track unrealized for monitoring
                # ... could implement trailing stops here
                
            except Exception as e:
                logger.error(f"Failed to monitor {pos.symbol}: {e}")
    
    async def _close_position(self, position, reason: str):
        await self.bybit.close_position(position.symbol)
        await mark_position_closed(position.id, reason)
    
    def stop(self):
        self.running = False
```
