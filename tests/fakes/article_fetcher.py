"""ArticleFetcher と ArticleWriter の偽物。本物のネットワークもファイルも使わない。"""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence

from newscast.collection.domain import ArticleFetcher, Source
from newscast.shared.article import Article


class FakeArticleFetcher(ArticleFetcher):
    """情報源の id ごとに、決めた記事か例外を返す。delays で取得の遅れも作れる。"""

    def __init__(
        self,
        results: Mapping[str, Sequence[Article] | Exception],
        delays: Mapping[str, float] | None = None,
    ) -> None:
        self._results = results
        self._delays = delays or {}

    def fetch(self, source: Source) -> list[Article]:
        time.sleep(self._delays.get(source.id, 0))
        result = self._results[source.id]
        if isinstance(result, Exception):
            raise result
        return list(result)


class FakeArticleWriter:
    """書かれた記事をメモリに残す。"""

    def __init__(self) -> None:
        self.written: list[list[Article]] = []

    def write(self, articles: Sequence[Article]) -> None:
        self.written.append(list(articles))
