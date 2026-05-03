from datetime import datetime
from typing import Any

import httpx

from app.config import get_settings

BYBIT_MAINNET_BASE = "https://api.bybit.com"
BYBIT_TESTNET_BASE = "https://api-testnet.bybit.com"

INTERVAL_MAP = {
    "1m": "1",
    "5m": "5",
    "15m": "15",
    "30m": "30",
    "1h": "60",
    "4h": "240",
    "1d": "D",
    "1w": "W",
}


class BybitClient:
    def __init__(self) -> None:
        settings = get_settings()
        self._base_url = BYBIT_TESTNET_BASE if settings.bybit_testnet else BYBIT_MAINNET_BASE
        self._api_key = settings.bybit_api_key
        self._api_secret = settings.bybit_api_secret
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=30.0,
            headers={"Content-Type": "application/json"},
        )

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self._client.get(path, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("retCode", 0) != 0:
            raise RuntimeError(
                f"Bybit API error {data.get('retCode')}: {data.get('retMsg', 'Unknown error')}"
            )
        return data

    async def get_ohlcv(
        self,
        symbol: str,
        interval: str,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        bybit_interval = INTERVAL_MAP.get(interval, interval)
        data = await self._get(
            "/v5/market/kline",
            params={
                "category": "linear",
                "symbol": symbol,
                "interval": bybit_interval,
                "limit": limit,
            },
        )
        candles = data["result"]["list"]
        # Bybit returns newest first: [timestamp, open, high, low, close, volume, turnover]
        return [
            {
                "timestamp": datetime.fromtimestamp(int(c[0]) / 1000),
                "open": float(c[1]),
                "high": float(c[2]),
                "low": float(c[3]),
                "close": float(c[4]),
                "volume": float(c[5]),
            }
            for c in reversed(candles)
        ]

    async def get_funding_rate(self, symbol: str) -> dict[str, Any]:
        data = await self._get(
            "/v5/market/funding/history",
            params={
                "category": "linear",
                "symbol": symbol,
                "limit": 1,
            },
        )
        entries = data["result"]["list"]
        if not entries:
            raise RuntimeError(f"No funding rate data returned for {symbol}")
        entry = entries[0]
        return {
            "funding_rate": float(entry["fundingRate"]),
            "funding_rate_timestamp": datetime.fromtimestamp(int(entry["fundingRateTimestamp"]) / 1000),
        }

    async def get_orderbook(self, symbol: str, limit: int = 25) -> dict[str, Any]:
        data = await self._get(
            "/v5/market/orderbook",
            params={
                "category": "linear",
                "symbol": symbol,
                "limit": limit,
            },
        )
        result = data["result"]
        return {
            "symbol": result["s"],
            "bids": [[float(p), float(q)] for p, q in result["b"]],
            "asks": [[float(p), float(q)] for p, q in result["a"]],
            "timestamp": datetime.fromtimestamp(int(result["ts"]) / 1000),
        }

    async def get_ticker(self, symbol: str) -> dict[str, Any]:
        data = await self._get(
            "/v5/market/tickers",
            params={
                "category": "linear",
                "symbol": symbol,
            },
        )
        tickers = data["result"]["list"]
        if not tickers:
            raise RuntimeError(f"No ticker data returned for {symbol}")
        t = tickers[0]
        return {
            "symbol": t["symbol"],
            "last_price": float(t["lastPrice"]),
            "volume_24h": float(t["volume24h"]),
            "price_change_pct": float(t["price24hPcnt"]) * 100,
            "high_24h": float(t["highPrice24h"]),
            "low_24h": float(t["lowPrice24h"]),
            "open_interest": float(t.get("openInterest", 0)),
        }

    async def aclose(self) -> None:
        await self._client.aclose()
