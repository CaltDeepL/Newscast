"""編成のユースケース：articles.json を読み、編成して、lineup.json を書く。"""

from __future__ import annotations

import logging
import time
from typing import Protocol

from newscast.curation.domain import (
    CurationOutcome,
    CurationSettings,
    TitleSimilarity,
    build_lineup,
)
from newscast.shared.article import Article
from newscast.shared.lineup import Lineup

logger = logging.getLogger(__name__)


class ArticleReader(Protocol):
    def read(self) -> list[Article]:
        """articles を読む。読めなければ ArticlesUnavailableError を出す。"""
        ...


class LineupWriter(Protocol):
    def write(self, lineup: Lineup) -> None: ...


def curate(
    reader: ArticleReader,
    writer: LineupWriter,
    settings: CurationSettings,
    similarity: TitleSimilarity,
) -> CurationOutcome:
    """記事を読めなければ ArticlesUnavailableError を出し、何も書かない。

    ログに出すのは件数と所要時間だけ。URL も見出しも出さない。
    """
    started = time.monotonic()
    articles = reader.read()
    outcome = build_lineup(articles, settings, similarity)
    writer.write(outcome.lineup)

    per_corner = "、".join(f"{c.id} {len(c.topics)}/{c.slots}" for c in outcome.lineup.corners)
    logger.info(
        "編成: 記事 %d 件（対象外 %d 件）、トピック %d 件、選んだ数/枠: %s、%.1f 秒",
        len(articles),
        outcome.ignored_articles,
        outcome.topic_count,
        per_corner,
        time.monotonic() - started,
    )
    return outcome
