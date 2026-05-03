# 06 — Data Pipeline

## 🔌 Data Sources

| Source | Method | Frequency | Purpose |
|---|---|---|---|
| Bybit REST | HTTP polling | On cycle | OHLCV, funding, OI |
| Bybit WebSocket | WS subscription | Real-time | Live price for execution |
| CryptoPanic | REST | Every 30 min | News headlines |
| yfinance | REST | Every 1 hour | DXY, SPX, Gold |
| FRED API | REST | Daily | Fed rate, CPI, NFP |
| Coinglass | REST | Every 1 hour | Long/short ratio |

---

## 🔧 Bybit Client

`hydra/data/bybit_client.py`:

```python
"""
Bybit unified client (REST + WebSocket) using pybit library.
Demo/Testnet support built-in.
"""
from typing import Optional
from datetime import datetime, timedelta
from decimal import Decimal

from pybit.unified_trading import HTTP, WebSocket
from loguru import logger

from hydra.config import settings


class BybitClient:
    def __init__(self):
        self.session = HTTP(
            testnet=settings.bybit.testnet,
            demo=settings.bybit.demo,
            api_key=settings.bybit.api_key,
            api_secret=settings.bybit.api_secret,
        )
        self.ws_public: Optional[WebSocket] = None
        self.ws_private: Optional[WebSocket] = None
    
    # ============= MARKET DATA =============
    
    async def get_kline(
        self,
        symbol: str,
        interval: str = "60",  # minutes: 1, 3, 5, 15, 30, 60, 120, 240, 360, 720, D, W, M
        limit: int = 200,
        end: Optional[int] = None,
    ) -> list[dict]:
        """Fetch OHLCV. Returns list of dicts."""
        response = self.session.get_kline(
            category="linear",
            symbol=symbol,
            interval=interval,
            limit=limit,
            end=end,
        )
        if response["retCode"] != 0:
            raise RuntimeError(f"Bybit error: {response['retMsg']}")
        
        # Bybit returns [start, open, high, low, close, volume, turnover]
        klines = response["result"]["list"]
        return [
            {
                "time": datetime.fromtimestamp(int(k[0]) / 1000),
                "open": Decimal(k[1]),
                "high": Decimal(k[2]),
                "low": Decimal(k[3]),
                "close": Decimal(k[4]),
                "volume": Decimal(k[5]),
                "turnover": Decimal(k[6]),
            }
            for k in reversed(klines)  # Bybit returns newest first
        ]
    
    async def get_funding_rate(self, symbol: str) -> dict:
        """Latest funding rate."""
        response = self.session.get_funding_rate_history(
            category="linear",
            symbol=symbol,
            limit=1,
        )
        item = response["result"]["list"][0]
        return {
            "time": datetime.fromtimestamp(int(item["fundingRateTimestamp"]) / 1000),
            "rate": Decimal(item["fundingRate"]),
        }
    
    async def get_open_interest(self, symbol: str, interval: str = "1h") -> Decimal:
        """Current open interest."""
        response = self.session.get_open_interest(
            category="linear",
            symbol=symbol,
            intervalTime=interval,
            limit=1,
        )
        return Decimal(response["result"]["list"][0]["openInterest"])
    
    async def get_ticker(self, symbol: str) -> dict:
        response = self.session.get_tickers(category="linear", symbol=symbol)
        ticker = response["result"]["list"][0]
        return {
            "last_price": Decimal(ticker["lastPrice"]),
            "mark_price": Decimal(ticker["markPrice"]),
            "index_price": Decimal(ticker["indexPrice"]),
            "high_24h": Decimal(ticker["highPrice24h"]),
            "low_24h": Decimal(ticker["lowPrice24h"]),
            "volume_24h": Decimal(ticker["volume24h"]),
            "turnover_24h": Decimal(ticker["turnover24h"]),
            "funding_rate": Decimal(ticker["fundingRate"]),
            "next_funding_time": datetime.fromtimestamp(int(ticker["nextFundingTime"]) / 1000),
            "open_interest": Decimal(ticker["openInterest"]),
        }
    
    async def get_recent_liquidations(self, symbol: str) -> dict:
        """Get 24h liquidation volume."""
        # Note: Bybit doesn't have public endpoint, can use WS or aggregate from trades
        # Alternative: fetch from third-party (Coinglass)
        pass
    
    # ============= ACCOUNT =============
    
    async def get_wallet_balance(self) -> dict:
        response = self.session.get_wallet_balance(accountType="UNIFIED")
        return response["result"]["list"][0]
    
    async def get_positions(self, symbol: Optional[str] = None) -> list[dict]:
        params = {"category": "linear", "settleCoin": "USDT"}
        if symbol:
            params["symbol"] = symbol
        response = self.session.get_positions(**params)
        return response["result"]["list"]
    
    # ============= EXECUTION =============
    
    async def place_order(
        self,
        symbol: str,
        side: str,           # "Buy" or "Sell"
        order_type: str,     # "Market" or "Limit"
        qty: str,
        price: Optional[str] = None,
        stop_loss: Optional[str] = None,
        take_profit: Optional[str] = None,
        leverage: Optional[int] = None,
        **kwargs,
    ) -> dict:
        """Place order on Bybit."""
        # Set leverage first if specified
        if leverage is not None:
            try:
                self.session.set_leverage(
                    category="linear",
                    symbol=symbol,
                    buyLeverage=str(leverage),
                    sellLeverage=str(leverage),
                )
            except Exception as e:
                # Leverage might already be set
                logger.debug(f"Set leverage skip: {e}")
        
        params = {
            "category": "linear",
            "symbol": symbol,
            "side": side,
            "orderType": order_type,
            "qty": qty,
            "timeInForce": "GTC",
        }
        if price:
            params["price"] = price
        if stop_loss:
            params["stopLoss"] = stop_loss
        if take_profit:
            params["takeProfit"] = take_profit
        params.update(kwargs)
        
        response = self.session.place_order(**params)
        if response["retCode"] != 0:
            raise RuntimeError(f"Order failed: {response['retMsg']}")
        return response["result"]
    
    async def close_position(self, symbol: str) -> dict:
        positions = await self.get_positions(symbol=symbol)
        if not positions or float(positions[0]["size"]) == 0:
            return {"status": "no_position"}
        
        pos = positions[0]
        side = "Sell" if pos["side"] == "Buy" else "Buy"
        return await self.place_order(
            symbol=symbol,
            side=side,
            order_type="Market",
            qty=pos["size"],
            reduceOnly=True,
        )
    
    # ============= WEBSOCKET =============
    
    def subscribe_kline(self, symbol: str, interval: str, callback):
        """Subscribe to kline updates via WebSocket."""
        if self.ws_public is None:
            self.ws_public = WebSocket(
                testnet=settings.bybit.testnet,
                channel_type="linear",
            )
        self.ws_public.kline_stream(
            interval=interval,
            symbol=symbol,
            callback=callback,
        )
    
    def subscribe_position(self, callback):
        """Subscribe to private position updates."""
        if self.ws_private is None:
            self.ws_private = WebSocket(
                testnet=settings.bybit.testnet,
                channel_type="private",
                api_key=settings.bybit.api_key,
                api_secret=settings.bybit.api_secret,
            )
        self.ws_private.position_stream(callback=callback)
```

---

## 📰 News Client

`hydra/data/news_client.py`:

```python
"""
News aggregator: CryptoPanic + RSS feeds.
"""
from datetime import datetime, timedelta
from typing import Optional

import httpx
import feedparser
from loguru import logger

from hydra.config import settings


class NewsClient:
    CRYPTOPANIC_BASE = "https://cryptopanic.com/api/v1"
    
    RSS_FEEDS = [
        "https://www.coindesk.com/arc/outboundfeeds/rss/",
        "https://cointelegraph.com/rss",
        "https://decrypt.co/feed",
    ]
    
    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30.0)
        self.api_key = settings.cryptopanic_api_key
    
    async def get_recent_headlines(
        self,
        symbol: Optional[str] = None,
        hours_back: int = 4,
        limit: int = 50,
    ) -> list[dict]:
        """Fetch from CryptoPanic + RSS."""
        results = []
        
        # CryptoPanic
        if self.api_key:
            results.extend(await self._fetch_cryptopanic(symbol, limit=20))
        
        # RSS feeds
        results.extend(await self._fetch_rss())
        
        # Filter by time
        cutoff = datetime.utcnow() - timedelta(hours=hours_back)
        results = [r for r in results if r["published_at"] > cutoff]
        
        # Deduplicate by URL
        seen = set()
        unique = []
        for r in results:
            if r["url"] not in seen:
                seen.add(r["url"])
                unique.append(r)
        
        # Sort by recency, return top N
        unique.sort(key=lambda x: x["published_at"], reverse=True)
        return unique[:limit]
    
    async def _fetch_cryptopanic(
        self,
        symbol: Optional[str],
        limit: int = 20,
    ) -> list[dict]:
        params = {
            "auth_token": self.api_key,
            "kind": "news",
            "filter": "rising",
            "public": "true",
        }
        if symbol:
            # CryptoPanic uses currency code (BTC, ETH)
            currency = symbol.replace("USDT", "")
            params["currencies"] = currency
        
        try:
            response = await self.client.get(
                f"{self.CRYPTOPANIC_BASE}/posts/",
                params=params,
            )
            data = response.json()
            return [
                {
                    "source": "cryptopanic",
                    "url": item["url"],
                    "title": item["title"],
                    "published_at": datetime.fromisoformat(item["published_at"].replace("Z", "+00:00")),
                    "sentiment_label": self._cp_sentiment(item.get("votes", {})),
                    "related_symbols": [c["code"] for c in item.get("currencies", [])],
                }
                for item in data.get("results", [])[:limit]
            ]
        except Exception as e:
            logger.error(f"CryptoPanic fetch error: {e}")
            return []
    
    def _cp_sentiment(self, votes: dict) -> str:
        positive = votes.get("positive", 0)
        negative = votes.get("negative", 0)
        if positive > negative * 1.5:
            return "bullish"
        elif negative > positive * 1.5:
            return "bearish"
        return "neutral"
    
    async def _fetch_rss(self) -> list[dict]:
        results = []
        for url in self.RSS_FEEDS:
            try:
                # feedparser is sync, run in executor
                import asyncio
                loop = asyncio.get_event_loop()
                feed = await loop.run_in_executor(None, feedparser.parse, url)
                
                for entry in feed.entries[:15]:
                    results.append({
                        "source": feed.feed.get("title", "rss"),
                        "url": entry.link,
                        "title": entry.title,
                        "published_at": datetime(*entry.published_parsed[:6]) if entry.get("published_parsed") else datetime.utcnow(),
                        "sentiment_label": "neutral",
                        "related_symbols": [],
                    })
            except Exception as e:
                logger.error(f"RSS fetch error {url}: {e}")
        return results
```

---

## 🌍 Macro Client

`hydra/data/macro_client.py`:

```python
"""
Macro data: yfinance + FRED API.
"""
import asyncio
from datetime import datetime, timedelta

import httpx
import yfinance as yf
from loguru import logger

from hydra.config import settings


class MacroClient:
    FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"
    
    SYMBOLS = {
        "DXY": "DX-Y.NYB",
        "SPX": "^GSPC",
        "GOLD": "GC=F",
        "VIX": "^VIX",
        "US10Y": "^TNX",
    }
    
    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30.0)
        self.fred_key = settings.fred_api_key
    
    async def get_current_macro(self) -> dict:
        """Get latest values for all macro indicators."""
        loop = asyncio.get_event_loop()
        results = {}
        
        for name, ticker in self.SYMBOLS.items():
            try:
                data = await loop.run_in_executor(
                    None,
                    lambda t=ticker: yf.Ticker(t).history(period="2d", interval="1h"),
                )
                if not data.empty:
                    last = data.iloc[-1]
                    prev_24h = data.iloc[0] if len(data) > 1 else last
                    results[name] = {
                        "value": float(last["Close"]),
                        "change_24h_pct": float((last["Close"] - prev_24h["Close"]) / prev_24h["Close"] * 100),
                        "timestamp": last.name.to_pydatetime(),
                    }
            except Exception as e:
                logger.error(f"yfinance error for {name}: {e}")
        
        return results
    
    async def get_fred_series(self, series_id: str) -> dict:
        """Get latest value from FRED."""
        if not self.fred_key:
            return {}
        
        params = {
            "series_id": series_id,
            "api_key": self.fred_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": 1,
        }
        try:
            response = await self.client.get(self.FRED_BASE, params=params)
            data = response.json()
            obs = data["observations"][0]
            return {
                "series_id": series_id,
                "value": float(obs["value"]),
                "date": datetime.strptime(obs["date"], "%Y-%m-%d"),
            }
        except Exception as e:
            logger.error(f"FRED error: {e}")
            return {}
    
    async def get_fed_funds_rate(self):
        return await self.get_fred_series("FEDFUNDS")
    
    async def get_cpi(self):
        return await self.get_fred_series("CPIAUCSL")
```

---

## 🏃 Data Refresh Orchestrator

`hydra/data/refresh.py`:

```python
"""
Coordinates parallel data fetching at start of trading cycle.
"""
import asyncio
from datetime import datetime
from loguru import logger

from hydra.data.bybit_client import BybitClient
from hydra.data.news_client import NewsClient
from hydra.data.macro_client import MacroClient
from hydra.data.storage import save_market_data, save_news, save_macro
from hydra.config import settings


async def refresh_all_data(symbol: str) -> dict:
    """
    Parallel fetch dari semua sumber.
    Returns dict yang siap diumpan ke analyst layer.
    """
    bybit = BybitClient()
    news = NewsClient()
    macro = MacroClient()
    
    start = datetime.utcnow()
    
    # Run all fetches in parallel
    results = await asyncio.gather(
        # Bybit data
        bybit.get_kline(symbol, "1", limit=200),    # 1m for short term
        bybit.get_kline(symbol, "5", limit=200),    # 5m
        bybit.get_kline(symbol, "60", limit=200),   # 1h
        bybit.get_kline(symbol, "240", limit=200),  # 4h
        bybit.get_ticker(symbol),
        bybit.get_funding_rate(symbol),
        
        # News
        news.get_recent_headlines(symbol=symbol, hours_back=4, limit=20),
        
        # Macro
        macro.get_current_macro(),
        
        return_exceptions=True,
    )
    
    klines_1m, klines_5m, klines_1h, klines_4h, ticker, funding, headlines, macro_data = results
    
    # Save to DB (async, don't block)
    asyncio.create_task(save_market_data(symbol, "1m", klines_1m))
    asyncio.create_task(save_market_data(symbol, "5m", klines_5m))
    asyncio.create_task(save_market_data(symbol, "1h", klines_1h))
    asyncio.create_task(save_market_data(symbol, "4h", klines_4h))
    asyncio.create_task(save_news(headlines))
    asyncio.create_task(save_macro(macro_data))
    
    elapsed_ms = int((datetime.utcnow() - start).total_seconds() * 1000)
    logger.info(f"Data refresh completed in {elapsed_ms}ms")
    
    return {
        "symbol": symbol,
        "ticker": ticker,
        "klines": {
            "1m": klines_1m,
            "5m": klines_5m,
            "1h": klines_1h,
            "4h": klines_4h,
        },
        "funding": funding,
        "news": headlines,
        "macro": macro_data,
        "elapsed_ms": elapsed_ms,
    }
```
