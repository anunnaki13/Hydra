import asyncio
from datetime import datetime, timezone
from functools import partial
from typing import Any

import httpx
import pandas as pd
import yfinance as yf

TICKER_MAP = {
    "DXY": "^DXY",
    "SPX": "^GSPC",
    "GOLD": "GC=F",
    "VIX": "^VIX",
}

COINGECKO_GLOBAL_URL = "https://api.coingecko.com/api/v3/global"


class MacroClient:
    def __init__(self) -> None:
        self._http = httpx.AsyncClient(timeout=20.0)

    def _fetch_yfinance_sync(self, tickers: list[str]) -> dict[str, pd.DataFrame]:
        result: dict[str, pd.DataFrame] = {}
        for ticker in tickers:
            try:
                df = yf.download(ticker, period="10d", interval="1d", progress=False, auto_adjust=True)
                result[ticker] = df
            except Exception as exc:
                raise RuntimeError(f"yfinance fetch failed for {ticker}: {exc}") from exc
        return result

    async def fetch_market_data(self) -> dict[str, pd.DataFrame]:
        loop = asyncio.get_event_loop()
        tickers = list(TICKER_MAP.values())
        return await loop.run_in_executor(None, partial(self._fetch_yfinance_sync, tickers))

    def calculate_changes(self, df: pd.DataFrame) -> dict[str, float]:
        if df.empty or len(df) < 2:
            return {"change_1d_pct": 0.0, "change_1w_pct": 0.0}

        closes = df["Close"].dropna()
        if len(closes) < 2:
            return {"change_1d_pct": 0.0, "change_1w_pct": 0.0}

        latest = float(closes.iloc[-1])
        prev_1d = float(closes.iloc[-2])
        prev_1w = float(closes.iloc[max(0, len(closes) - 6)])  # ~5 trading days = 1 week

        change_1d = ((latest - prev_1d) / prev_1d * 100) if prev_1d else 0.0
        change_1w = ((latest - prev_1w) / prev_1w * 100) if prev_1w else 0.0

        return {"change_1d_pct": round(change_1d, 4), "change_1w_pct": round(change_1w, 4)}

    async def fetch_btc_dominance(self) -> float:
        response = await self._http.get(COINGECKO_GLOBAL_URL)
        response.raise_for_status()
        data = response.json()
        return float(data["data"]["market_cap_percentage"].get("btc", 0.0))

    async def get_macro_snapshot(self) -> dict[str, dict[str, Any]]:
        market_data, btc_dominance = await asyncio.gather(
            self.fetch_market_data(),
            self.fetch_btc_dominance(),
        )

        snapshot: dict[str, dict[str, Any]] = {}
        now = datetime.now(timezone.utc)

        for name, yf_ticker in TICKER_MAP.items():
            df = market_data.get(yf_ticker, pd.DataFrame())
            changes = self.calculate_changes(df)

            if not df.empty:
                closes = df["Close"].dropna()
                current_value = float(closes.iloc[-1]) if not closes.empty else 0.0
                ts = closes.index[-1]
                if hasattr(ts, "to_pydatetime"):
                    ts = ts.to_pydatetime()
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
            else:
                current_value = 0.0
                ts = now

            snapshot[name] = {
                "indicator": name,
                "timestamp": ts,
                "value": current_value,
                **changes,
            }

        snapshot["BTC_DOMINANCE"] = {
            "indicator": "BTC_DOMINANCE",
            "timestamp": now,
            "value": btc_dominance,
            "change_1d_pct": 0.0,
            "change_1w_pct": 0.0,
        }

        return snapshot

    async def aclose(self) -> None:
        await self._http.aclose()
