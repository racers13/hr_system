from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests


@dataclass
class FetchResult:
    url: str
    status_code: int | None
    html: str = ""
    error: str | None = None
    blocked: bool = False


@dataclass
class SourceStats:
    source: str
    pages_requested: int = 0
    pages_parsed: int = 0
    cards_found: int = 0
    detail_pages_requested: int = 0
    detail_pages_fetched: int = 0
    warnings: list[str] = field(default_factory=list)


class HtmlClient:
    """Conservative HTML client. It never attempts to defeat access controls."""

    BLOCK_MARKERS = ("captcha", "robot check", "проверка на робота", "доступ ограничен")

    def __init__(self, user_agent: str, timeout: int = 25, retries: int = 2):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://hh.ru/",
        })
        self.timeout = timeout
        self.retries = retries

    @staticmethod
    def with_page(url: str, parameter: str, page: int) -> str:
        parts = urlsplit(url)
        # Preserve repeated search_field and other multi-value query parameters.
        query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != parameter]
        query.append((parameter, str(page)))
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, doseq=True), parts.fragment))

    def get(self, url: str, delay: float = 0.0) -> FetchResult:
        if delay > 0:
            time.sleep(delay)
        last_error: str | None = None
        for attempt in range(self.retries + 1):
            try:
                response = self.session.get(url, timeout=self.timeout)
                text = response.text or ""
                low = text[:50000].lower()
                blocked = response.status_code in (401, 403, 429) or any(m in low for m in self.BLOCK_MARKERS)
                if blocked:
                    return FetchResult(url, response.status_code, text, "Access challenge or request limit detected", True)
                if response.status_code >= 500 and attempt < self.retries:
                    time.sleep(2 ** attempt)
                    continue
                response.raise_for_status()
                return FetchResult(url, response.status_code, text)
            except requests.RequestException as exc:
                last_error = str(exc)
                if attempt < self.retries:
                    time.sleep(2 ** attempt)
        return FetchResult(url, None, error=last_error or "Unknown request error")
