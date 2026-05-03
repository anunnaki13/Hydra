import hashlib
import hmac
import json
import time
from dataclasses import dataclass

import httpx
import structlog

from app.config import get_settings
from app.debate.trader_agent import TradingDecision
from app.execution.position_sizer import calculate_position_size, calculate_sl_tp

logger = structlog.get_logger(__name__)

BYBIT_TESTNET_BASE = "https://api-testnet.bybit.com"
MIN_ORDER_QTY = 0.001       # BTC minimum for BTCUSDT linear


@dataclass
class PortfolioState:
    equity: float
    available_balance: float
    open_positions_count: int
    daily_pnl_pct: float
    win_rate: float
    total_trades: int


@dataclass
class ExecutionResult:
    success: bool
    order_id: str | None
    side: str
    qty: float
    entry_price: float
    stop_loss: float
    take_profit: float
    notional_value: float
    error: str | None


class PaperExecutor:
    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.bybit_api_key
        self._api_secret = settings.bybit_api_secret
        self._client = httpx.AsyncClient(
            base_url=BYBIT_TESTNET_BASE,
            timeout=30.0,
        )

    def _sign(self, params_str: str, timestamp: str, recv_window: str = "5000") -> str:
        payload = timestamp + self._api_key + recv_window + params_str
        return hmac.new(
            self._api_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _auth_headers(self, body_str: str) -> dict[str, str]:
        timestamp = str(int(time.time() * 1000))
        recv_window = "5000"
        signature = self._sign(body_str, timestamp, recv_window)
        return {
            "X-BAPI-API-KEY": self._api_key,
            "X-BAPI-SIGN": signature,
            "X-BAPI-SIGN-TYPE": "2",
            "X-BAPI-TIMESTAMP": timestamp,
            "X-BAPI-RECV-WINDOW": recv_window,
            "Content-Type": "application/json",
        }

    async def _post(self, path: str, body: dict) -> dict:
        body_str = json.dumps(body)
        headers = self._auth_headers(body_str)
        response = await self._client.post(path, content=body_str, headers=headers)
        response.raise_for_status()
        data = response.json()
        if data.get("retCode", 0) != 0:
            raise RuntimeError(
                f"Bybit API error {data.get('retCode')}: {data.get('retMsg', 'Unknown')}"
            )
        return data

    async def _get_auth(self, path: str, params: dict) -> dict:
        timestamp = str(int(time.time() * 1000))
        recv_window = "5000"
        params_str = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        signature = self._sign(params_str, timestamp, recv_window)
        headers = {
            "X-BAPI-API-KEY": self._api_key,
            "X-BAPI-SIGN": signature,
            "X-BAPI-SIGN-TYPE": "2",
            "X-BAPI-TIMESTAMP": timestamp,
            "X-BAPI-RECV-WINDOW": recv_window,
        }
        response = await self._client.get(path, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
        if data.get("retCode", 0) != 0:
            raise RuntimeError(
                f"Bybit API error {data.get('retCode')}: {data.get('retMsg', 'Unknown')}"
            )
        return data

    async def get_portfolio_state(self) -> PortfolioState:
        try:
            wallet_data = await self._get_auth(
                "/v5/account/wallet-balance",
                {"accountType": "UNIFIED"},
            )
            accounts = wallet_data["result"]["list"]
            equity = 0.0
            available = 0.0
            if accounts:
                acc = accounts[0]
                equity = float(acc.get("totalEquity", 0.0))
                available = float(acc.get("totalAvailableBalance", 0.0))

            positions_data = await self._get_auth(
                "/v5/position/list",
                {"category": "linear", "settleCoin": "USDT"},
            )
            open_positions = [
                p
                for p in positions_data["result"]["list"]
                if float(p.get("size", 0)) > 0
            ]

            # Approximate daily PnL from unrealized + session realized
            daily_pnl_pct = 0.0
            if equity > 0 and open_positions:
                unrealized = sum(float(p.get("unrealisedPnl", 0)) for p in open_positions)
                daily_pnl_pct = unrealized / equity * 100

            return PortfolioState(
                equity=equity,
                available_balance=available,
                open_positions_count=len(open_positions),
                daily_pnl_pct=daily_pnl_pct,
                win_rate=0.0,   # Would require trade history endpoint; omitted for brevity
                total_trades=0,
            )
        except Exception as exc:
            logger.warning("paper_executor.portfolio_fetch_failed", error=str(exc))
            return PortfolioState(
                equity=10_000.0,
                available_balance=10_000.0,
                open_positions_count=0,
                daily_pnl_pct=0.0,
                win_rate=0.0,
                total_trades=0,
            )

    async def execute_decision(
        self,
        decision: TradingDecision,
        portfolio: PortfolioState,
        symbol: str = "BTCUSDT",
    ) -> ExecutionResult | None:
        if decision.action == "HOLD":
            return None

        side = "Buy" if decision.action == "LONG" else "Sell"

        sizing = calculate_position_size(
            portfolio_equity=portfolio.equity,
            confidence=decision.confidence,
            max_position_pct=decision.position_size_pct,
            current_price=decision.entry_price or 1.0,
            leverage=1.0,
        )

        qty = sizing["contracts"]
        notional = sizing["notional_value"]

        if qty < MIN_ORDER_QTY:
            logger.warning(
                "paper_executor.qty_too_small",
                qty=qty,
                min_qty=MIN_ORDER_QTY,
            )
            return ExecutionResult(
                success=False,
                order_id=None,
                side=side,
                qty=qty,
                entry_price=decision.entry_price or 0.0,
                stop_loss=0.0,
                take_profit=0.0,
                notional_value=notional,
                error=f"Qty {qty} below minimum {MIN_ORDER_QTY}",
            )

        try:
            order_body = {
                "category": "linear",
                "symbol": symbol,
                "side": side,
                "orderType": "Market",
                "qty": str(qty),
                "timeInForce": "IOC",
                "reduceOnly": False,
            }
            order_resp = await self._post("/v5/order/create", order_body)
            order_id = order_resp["result"].get("orderId", "")

            # Use decision entry price for SL/TP calculation; market fill may differ slightly
            entry_for_sltp = decision.entry_price or 1.0
            sltp = calculate_sl_tp(
                entry_price=entry_for_sltp,
                action=decision.action,
                stop_loss_pct=decision.stop_loss_pct,
                take_profit_pct=decision.take_profit_pct,
            )

            sltp_body = {
                "category": "linear",
                "symbol": symbol,
                "stopLoss": str(sltp["stop_loss"]),
                "takeProfit": str(sltp["take_profit"]),
                "tpslMode": "Full",
                "slOrderType": "Market",
                "tpOrderType": "Market",
            }
            try:
                await self._post("/v5/position/set-tpsl", sltp_body)
            except Exception as sltp_exc:
                # SL/TP failure is non-fatal; position is already open
                logger.warning(
                    "paper_executor.sltp_failed",
                    order_id=order_id,
                    error=str(sltp_exc),
                )

            logger.info(
                "paper_executor.order_placed",
                order_id=order_id,
                side=side,
                qty=qty,
                symbol=symbol,
            )
            return ExecutionResult(
                success=True,
                order_id=order_id,
                side=side,
                qty=qty,
                entry_price=entry_for_sltp,
                stop_loss=sltp["stop_loss"],
                take_profit=sltp["take_profit"],
                notional_value=notional,
                error=None,
            )

        except Exception as exc:
            logger.error("paper_executor.order_failed", error=str(exc))
            return ExecutionResult(
                success=False,
                order_id=None,
                side=side,
                qty=qty,
                entry_price=decision.entry_price or 0.0,
                stop_loss=0.0,
                take_profit=0.0,
                notional_value=notional,
                error=str(exc),
            )

    async def aclose(self) -> None:
        await self._client.aclose()
