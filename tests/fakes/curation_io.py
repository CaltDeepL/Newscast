"""編成の入出力の偽物。本物のファイルを使わない。"""

from __future__ import annotations

from collections.abc import Sequence

from newscast.shared.article import Article
from newscast.shared.lineup import Lineup


class FakeArticleReader:
    def __init__(self, articles: Sequence[Article] | Exception) -> None:
        self._articles = articles

    def read(self) -> list[Article]:
        if isinstance(self._articles, Exception):
            raise self._articles
        return list(self._articles)


class FakeLineupWriter:
    def __init__(self) -> None:
        self.written: list[Lineup] = []

    def write(self, lineup: Lineup) -> None:
        self.written.append(lineup)
