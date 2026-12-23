"""News fetcher using Google News RSS feeds."""
from __future__ import annotations
import asyncio
import logging
import re
import time
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import quote_plus
import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Google News RSS URL template
GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"


class NewsArticle(BaseModel):
    """A news article from Google News."""
    title: str
    source: str
    url: str
    published_at: Optional[datetime] = None


class NewsFetcher:
    """
    Fetches recent headlines for market titles from Google News RSS.

    Free and keyless. Headlines are decoration: fetched when somebody asks,
    a few at a time, and kept for ten minutes.
    """

    CACHE_TTL_SECONDS = 600
    CACHE_ENTRIES = 256
    CONCURRENCY = 4

    def __init__(self):
        # keywords -> (articles, time.time() when fetched)
        self._cache: Dict[str, tuple] = {}
        self._gate = asyncio.Semaphore(self.CONCURRENCY)

    @staticmethod
    def _new_client() -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(5.0, connect=3.0),
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; NewsBot/1.0)",
                "Accept": "application/rss+xml, application/xml, text/xml",
            },
            follow_redirects=True,
        )

    def _cached(self, key: str) -> Optional[List[NewsArticle]]:
        hit = self._cache.get(key)
        if hit and time.time() - hit[1] < self.CACHE_TTL_SECONDS:
            return hit[0]
        return None

    async def _fetch(self, client: httpx.AsyncClient, query: str) -> List[NewsArticle]:
        response = await client.get(GOOGLE_NEWS_RSS_URL.format(query=quote_plus(query)))
        response.raise_for_status()
        articles = self._parse_rss(response.text)
        self._cache[query.lower().strip()] = (articles, time.time())
        while len(self._cache) > self.CACHE_ENTRIES:
            self._cache.pop(next(iter(self._cache)))
        return articles

    def _extract_keywords(self, title: str) -> str:
        """
        Extract search keywords from a market/event title.

        Removes common words and keeps the key terms.
        """
        # Remove common prediction market question patterns
        title = re.sub(r"^(Will |What |When |Who |How |Is |Are |Does |Do |Can )", "", title, flags=re.IGNORECASE)
        title = re.sub(r"\?$", "", title)

        # Remove common filler words
        stop_words = {
            "the", "a", "an", "in", "on", "at", "to", "for", "of", "with", "by",
            "this", "that", "these", "those", "be", "been", "being", "have", "has",
            "had", "do", "does", "did", "will", "would", "could", "should", "may",
            "might", "must", "can", "need", "before", "after", "during", "between",
            "if", "when", "where", "what", "which", "who", "whom", "why", "how",
            "yes", "no", "not", "and", "or", "but", "than", "more", "less", "most",
            "any", "some", "all", "each", "every", "both", "either", "neither",
        }

        words = title.split()
        keywords = [w for w in words if w.lower() not in stop_words and len(w) > 2]

        # Take first 5 keywords to keep query focused
        return " ".join(keywords[:5])

    def _parse_rss(self, xml_text: str) -> List[NewsArticle]:
        """Parse Google News RSS XML into NewsArticle objects."""
        articles = []

        # Simple regex-based XML parsing (avoids heavy dependencies)
        items = re.findall(r"<item>(.*?)</item>", xml_text, re.DOTALL)

        for item in items[:5]:  # Max 5 articles per query
            # Extract title
            title_match = re.search(r"<title>(.*?)</title>", item)
            title = title_match.group(1) if title_match else ""
            # Clean CDATA and HTML entities
            title = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", title)
            title = title.replace("&amp;", "&").replace("&quot;", '"')

            # Extract source from title (Google News format: "Title - Source")
            source = "Unknown"
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                if len(parts) == 2:
                    title = parts[0].strip()
                    source = parts[1].strip()

            # Extract link
            link_match = re.search(r"<link>(.*?)</link>", item)
            url = link_match.group(1) if link_match else ""
            url = url.replace("&amp;", "&")

            # Extract pubDate
            pub_match = re.search(r"<pubDate>(.*?)</pubDate>", item)
            published_at = None
            if pub_match:
                try:
                    # Parse RFC 2822 date format
                    from email.utils import parsedate_to_datetime
                    published_at = parsedate_to_datetime(pub_match.group(1))
                except Exception:
                    pass

            if title and url:
                articles.append(NewsArticle(
                    title=title,
                    source=source,
                    url=url,
                    published_at=published_at,
                ))

        return articles

    async def get_news_for_market(self, title: str, limit: int = 1) -> List[NewsArticle]:
        """Headlines for one market title (at most `limit`)."""
        keywords = self._extract_keywords(title)
        if not keywords:
            return []
        cached = self._cached(keywords.lower().strip())
        if cached is not None:
            return cached[:limit]
        try:
            async with self._gate, self._new_client() as client:
                return (await self._fetch(client, keywords))[:limit]
        except Exception as e:
            logger.warning(f"Failed to fetch news for '{keywords}': {e}")
            return []


# Global singleton
_news_fetcher: Optional[NewsFetcher] = None


def get_news_fetcher() -> NewsFetcher:
    """Get the global NewsFetcher instance."""
    global _news_fetcher
    if _news_fetcher is None:
        _news_fetcher = NewsFetcher()
    return _news_fetcher
