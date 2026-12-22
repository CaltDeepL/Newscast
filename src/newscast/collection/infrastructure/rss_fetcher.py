"""RSS / Atom を httpx で取得し、feedparser で解析して Article にそろえる。

feedparser にはバイト列だけを渡す（URL を渡すと feedparser が自分で通信してしまうため）。
本文（content:encoded や Atom の content）は読まない。
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from time import struct_time
from typing import Any

import feedparser  # type: ignore[import-untyped]
import httpx
from pydantic import ValidationError

from newscast.collection.domain import CollectionSettings, FetchError, Source, clean_summary
from newscast.shared.article import Article

logger = logging.getLogger(__name__)

USER_AGENT = "newscast/0.1 (personal news digest)"
DEFAULT_MAX_BYTES = 2 * 1024 * 1024
_TIMEOUT_SECONDS = 10.0
_MAX_REDIRECTS = 3
_MAX_TITLE_CHARS = 300


def build_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """汎用の User-Agent・タイムアウト・リダイレクト上限を付けた HTTP クライアント。"""
    return httpx.Client(
        transport=transport,
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(_TIMEOUT_SECONDS),
        follow_redirects=True,
        max_redirects=_MAX_REDIRECTS,
    )


class RssFetcher:
    """ArticleFetcher の RSS 実装。失敗は FetchError にそろえ、文言に URL を入れない。"""

    def __init__(
        self,
        client: httpx.Client,
        settings: CollectionSettings,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> None:
        self._client = client
        self._settings = settings
        self._max_bytes = max_bytes

    def fetch(self, source: Source) -> list[Article]:
        content = self._download(source.url)
        parsed = feedparser.parse(content)
        if not parsed.get("version") or (parsed.bozo and not parsed.entries):
            raise FetchError("フィードを解析できない")

        articles: list[Article] = []
        for position, entry in enumerate(parsed.entries, start=1):
            article = self._to_article(source, position, entry)
            if article is not None:
                articles.append(article)
        return articles

    def _download(self, url: str) -> bytes:
        chunks: list[bytes] = []
        total = 0
        try:
            with self._client.stream("GET", url) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > self._max_bytes:
                        raise FetchError("応答がサイズ上限を超えた")
                    chunks.append(chunk)
        except httpx.HTTPError as exc:
            # httpx の例外の文言には URL が入りうるので、種類だけを残して元の例外は引き継がない
            raise FetchError(f"取得に失敗した（{type(exc).__name__}）") from None
        return b"".join(chunks)

    def _to_article(self, source: Source, position: int, entry: Any) -> Article | None:
        """記事にできない項目（日付なし・URL が不正・見出しなし）は None で除く。"""
        published_at = _published_at(entry)
        title = clean_summary(entry.get("title") or "", _MAX_TITLE_CHARS)
        link = entry.get("link") or ""
        if published_at is None or not title or not link:
            return None
        try:
            return Article(
                source_id=source.id,
                title=title,
                summary=clean_summary(entry.get("summary") or "", self._settings.summary_max_chars),
                url=link,
                published_at=published_at,
                position=position,
                metrics=_metrics(source, entry),
            )
        except ValidationError:
            return None


def _published_at(entry: Any) -> datetime | None:
    parsed: struct_time | None = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed is None:
        return None
    try:
        return datetime(*parsed[:6], tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def _metrics(source: Source, entry: Any) -> dict[str, int]:
    metrics: dict[str, int] = {}
    for name, key in source.metrics.items():
        try:
            metrics[name] = int(entry.get(key))
        except (TypeError, ValueError):
            continue
    return metrics
