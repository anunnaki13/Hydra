from datetime import datetime, timezone, timedelta
from typing import Any

import feedparser
import httpx

from app.config import get_settings

RSS_FEEDS = {
    "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "cointelegraph": "https://cointelegraph.com/rss",
}

BULLISH_KEYWORDS = {
    "surge", "rally", "bull", "bullish", "soar", "gain", "rise", "pump",
    "breakout", "record", "high", "adopt", "approval", "etf", "institutional",
    "buy", "long", "recovery", "rebound", "positive", "outperform",
}

BEARISH_KEYWORDS = {
    "crash", "bear", "bearish", "dump", "drop", "fall", "plunge", "sell",
    "short", "ban", "hack", "exploit", "fraud", "scam", "liquidat", "fear",
    "decline", "negative", "loss", "risk", "warning", "investigate", "sec",
}

CRYPTOPANIC_BASE = "https://cryptopanic.com/api/v1"


class NewsClient:
    def __init__(self) -> None:
        settings = get_settings()
        self._cryptopanic_key = settings.cryptopanic_api_key
        self._client = httpx.AsyncClient(timeout=20.0)

    async def fetch_cryptopanic(
        self,
        currencies: str = "BTC",
        filter: str = "hot",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        if not self._cryptopanic_key:
            return []

        response = await self._client.get(
            f"{CRYPTOPANIC_BASE}/posts/",
            params={
                "auth_token": self._cryptopanic_key,
                "currencies": currencies,
                "filter": filter,
                "public": "true",
            },
        )
        response.raise_for_status()
        data = response.json()

        items = []
        for post in data.get("results", [])[:limit]:
            title = post.get("title", "")
            published_str = post.get("published_at", "")
            try:
                published_at = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                published_at = datetime.now(timezone.utc)

            sentiment = self.classify_sentiment(title)
            items.append(
                {
                    "source": "cryptopanic",
                    "title": title,
                    "url": post.get("url", ""),
                    "published_at": published_at,
                    "sentiment": sentiment,
                    "sentiment_score": self._sentiment_score(title),
                    "currencies": [c["code"] for c in post.get("currencies", [])],
                    "raw_content": title,
                }
            )
        return items

    async def fetch_rss_feeds(self) -> list[dict[str, Any]]:
        items = []
        for source, url in RSS_FEEDS.items():
            try:
                response = await self._client.get(url)
                response.raise_for_status()
                feed = feedparser.parse(response.text)
                for entry in feed.entries:
                    title = entry.get("title", "")
                    link = entry.get("link", "")
                    published_parsed = entry.get("published_parsed")
                    if published_parsed:
                        published_at = datetime(*published_parsed[:6], tzinfo=timezone.utc)
                    else:
                        published_at = datetime.now(timezone.utc)

                    sentiment = self.classify_sentiment(title)
                    items.append(
                        {
                            "source": source,
                            "title": title,
                            "url": link,
                            "published_at": published_at,
                            "sentiment": sentiment,
                            "sentiment_score": self._sentiment_score(title),
                            "currencies": self._extract_currencies(title),
                            "raw_content": entry.get("summary", title),
                        }
                    )
            except httpx.HTTPError:
                # Individual feed failures should not abort the entire fetch
                continue
        return items

    def classify_sentiment(self, title: str) -> str:
        lower = title.lower()
        words = set(lower.split())
        bullish_hits = sum(1 for kw in BULLISH_KEYWORDS if kw in lower)
        bearish_hits = sum(1 for kw in BEARISH_KEYWORDS if kw in lower)
        # "not", "no" negation flips the dominant signal
        negated = any(neg in words for neg in {"not", "no", "never", "fails", "failed"})
        if bullish_hits > bearish_hits:
            return "bearish" if negated else "bullish"
        if bearish_hits > bullish_hits:
            return "bullish" if negated else "bearish"
        return "neutral"

    def _sentiment_score(self, title: str) -> float:
        lower = title.lower()
        bullish_hits = sum(1 for kw in BULLISH_KEYWORDS if kw in lower)
        bearish_hits = sum(1 for kw in BEARISH_KEYWORDS if kw in lower)
        total = bullish_hits + bearish_hits
        if total == 0:
            return 0.0
        return (bullish_hits - bearish_hits) / total

    def _extract_currencies(self, text: str) -> list[str]:
        known = {"BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "AVAX", "DOT", "MATIC"}
        upper = text.upper()
        return [c for c in known if c in upper]

    async def get_recent_news(self, hours: int = 4) -> list[dict[str, Any]]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

        cryptopanic_items, rss_items = await self._gather_all()

        seen_urls: set[str] = set()
        combined = []
        for item in cryptopanic_items + rss_items:
            url = item.get("url", "")
            published = item.get("published_at")
            if not url or url in seen_urls:
                continue
            if published and published < cutoff:
                continue
            seen_urls.add(url)
            combined.append(item)

        combined.sort(key=lambda x: x.get("published_at", datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
        return combined

    async def _gather_all(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        import asyncio
        return await asyncio.gather(
            self.fetch_cryptopanic(),
            self.fetch_rss_feeds(),
        )

    async def aclose(self) -> None:
        await self._client.aclose()
