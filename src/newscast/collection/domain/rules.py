"""収集の業務ルール：直近の窓、要旨の整形（本文は持たない）。"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from html.parser import HTMLParser

from newscast.collection.domain.models import CollectionSettings
from newscast.shared.article import Article

_ELLIPSIS = "…"
_DROPPED_TAGS = frozenset({"script", "style"})


class _TextExtractor(HTMLParser):
    """タグを除き、script / style の中身は捨てて、テキストだけを集める。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _DROPPED_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _DROPPED_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def clean_summary(raw: str, max_chars: int) -> str:
    """HTML タグを除き、空白を 1 つにまとめ、max_chars 文字以内に切る。"""
    extractor = _TextExtractor()
    extractor.feed(raw)
    extractor.close()
    text = " ".join(extractor.text().split())
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1] + _ELLIPSIS


def filter_recent(
    articles: Iterable[Article], now: datetime, settings: CollectionSettings
) -> list[Article]:
    """now から遡って window_hours 以内（now を超えない）に公開された記事だけを残す。"""
    oldest = now - timedelta(hours=settings.window_hours)
    return [a for a in articles if oldest <= a.published_at <= now]
