"""ZenQuotes API (https://zenquotes.io): short quotes that become new practice passages.

ZenQuotes asks free users to show "Inspirational quotes provided by ZenQuotes API"
with a link back to zenquotes.io, which the Pipeline and Practice pages do.
"""

from .errors import ServiceUnavailableError
from .http_client import CachedJsonClient

ATTRIBUTION_URL = "https://zenquotes.io/"


class ZenQuotesService(CachedJsonClient):
    name = "The quotes service"

    def __init__(self, base_url="https://zenquotes.io/api", **kwargs):
        kwargs.setdefault("ttl", 3600)
        super().__init__(base_url, **kwargs)

    def parse(self, data):
        if not isinstance(data, list):
            raise ServiceUnavailableError("The quotes service sent an answer we could not read.")
        quotes = []
        for item in data:
            if not isinstance(item, dict):
                continue
            text = str(item.get("q") or "").strip()
            author = str(item.get("a") or "").strip()
            if not text or author.lower() == "zenquotes.io":
                continue
            quotes.append({"text": text, "author": author or "Unknown"})
        if not quotes:
            raise ServiceUnavailableError("The quotes service is busy right now. Try again in a minute.")
        return quotes

    def fetch_quotes(self, limit=20):
        limit = max(1, min(int(limit), 50))
        return self.get_json("/quotes")[:limit]
