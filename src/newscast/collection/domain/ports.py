"""外部サービスへのポート。実装は infrastructure に置く。"""

from __future__ import annotations

from typing import Protocol

from newscast.collection.domain.models import Source
from newscast.shared.article import Article


class ArticleFetcher(Protocol):
    def fetch(self, source: Source) -> list[Article]:
        """情報源の記事を取得する。失敗したら FetchError を出す。"""
        ...
