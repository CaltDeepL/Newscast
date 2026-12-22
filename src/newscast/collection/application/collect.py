"""収集のユースケース：情報源ごとに取得し、失敗を記録して続け、articles.json を書く。"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Protocol

from newscast.collection.domain import (
    AllSourcesFailedError,
    ArticleFetcher,
    CollectionSettings,
    FetchResult,
    Source,
    filter_recent,
)
from newscast.shared.article import Article

logger = logging.getLogger(__name__)

_MAX_WORKERS = 8


class ArticleWriter(Protocol):
    def write(self, articles: Sequence[Article]) -> None: ...


def collect(
    sources: Sequence[Source],
    fetcher: ArticleFetcher,
    writer: ArticleWriter,
    settings: CollectionSettings,
    now: datetime,
) -> FetchResult:
    """全情報源を並行で取得する。全件失敗なら AllSourcesFailedError を出し、何も書かない。

    ログに出すのは成否・件数・所要時間だけ。URL も例外の文言も出さない。
    """
    started = time.monotonic()

    def fetch_one(source: Source) -> list[Article] | None:
        try:
            return fetcher.fetch(source)
        except (
            Exception
        ):  # 想定外の例外も 1 件の失敗として数える。文言は URL を含みうるので残さない
            return None

    with ThreadPoolExecutor(max_workers=min(_MAX_WORKERS, max(1, len(sources)))) as pool:
        outcomes = list(pool.map(fetch_one, sources))  # 並びは sources の順のまま

    failed = [s.id for s, outcome in zip(sources, outcomes, strict=True) if outcome is None]
    succeeded = len(sources) - len(failed)
    if succeeded == 0:
        logger.error("収集: 全 %d 件の情報源が失敗した（%.1f 秒）", len(sources), _elapsed(started))
        raise AllSourcesFailedError

    fetched = [a for outcome in outcomes if outcome is not None for a in outcome]
    articles = filter_recent(fetched, now, settings)
    writer.write(articles)

    logger.info(
        "収集: 情報源 %d/%d 件が成功、失敗 %d 件、記事 %d 件"
        "（取得 %d 件、窓の外 %d 件を除外）、%.1f 秒",
        succeeded,
        len(sources),
        len(failed),
        len(articles),
        len(fetched),
        len(fetched) - len(articles),
        _elapsed(started),
    )
    return FetchResult(articles=articles, failed_source_ids=failed)


def _elapsed(started: float) -> float:
    return time.monotonic() - started
