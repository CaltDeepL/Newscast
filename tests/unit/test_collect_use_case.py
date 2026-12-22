"""収集のユースケースを、偽のフェッチャーと偽のライターで確かめる。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from newscast.collection.application import collect
from newscast.collection.domain import (
    AllSourcesFailedError,
    CollectionSettings,
    FetchError,
    Source,
)
from newscast.shared.article import Article
from tests.fakes.article_fetcher import FakeArticleFetcher, FakeArticleWriter

NOW = datetime(2026, 12, 22, 0, 0, tzinfo=UTC)
SETTINGS = CollectionSettings(window_hours=24, summary_max_chars=200)


def source(source_id: str) -> Source:
    return Source(
        id=source_id, name=f"名前 {source_id}", url=f"https://secret-{source_id}.example.test/feed"
    )


def article(source_id: str, n: int, age_hours: float = 1) -> Article:
    return Article(
        source_id=source_id,
        title=f"{source_id} の記事 {n}",
        summary="要旨",
        url=f"https://example.test/{source_id}/{n}",
        published_at=NOW - timedelta(hours=age_hours),
        position=n,
    )


def test_all_succeed_and_keep_config_order() -> None:
    """全件成功なら設定の順に並べて書く"""
    sources = [source("a"), source("b"), source("c")]
    fetcher = FakeArticleFetcher(
        {
            "a": [article("a", 1), article("a", 2)],
            "b": [article("b", 1)],
            "c": [article("c", 1)],
        },
        delays={"a": 0.05},  # 先頭が遅れても、並びは設定の順のまま
    )
    writer = FakeArticleWriter()

    result = collect(sources, fetcher, writer, SETTINGS, NOW)

    assert [a.title for a in writer.written[0]] == [
        "a の記事 1",
        "a の記事 2",
        "b の記事 1",
        "c の記事 1",
    ]
    assert result.articles == writer.written[0]
    assert result.failed_source_ids == []


def test_old_articles_are_not_written() -> None:
    """24 時間より古い記事は書かない"""
    sources = [source("a")]
    fetcher = FakeArticleFetcher({"a": [article("a", 1), article("a", 2, age_hours=30)]})
    writer = FakeArticleWriter()

    result = collect(sources, fetcher, writer, SETTINGS, NOW)

    assert [a.title for a in result.articles] == ["a の記事 1"]


def test_one_failure_continues_and_reports_failed_id() -> None:
    """1 件失敗しても残りで続け 失敗した id を返す"""
    sources = [source("a"), source("b"), source("c")]
    fetcher = FakeArticleFetcher(
        {"a": [article("a", 1)], "b": FetchError("失敗"), "c": [article("c", 1)]}
    )
    writer = FakeArticleWriter()

    result = collect(sources, fetcher, writer, SETTINGS, NOW)

    assert result.failed_source_ids == ["b"]
    assert [a.source_id for a in result.articles] == ["a", "c"]
    assert len(writer.written) == 1


def test_all_failures_raise_and_write_nothing() -> None:
    """全件失敗なら例外を出し 何も書かない"""
    sources = [source("a"), source("b")]
    fetcher = FakeArticleFetcher({"a": FetchError("失敗"), "b": FetchError("失敗")})
    writer = FakeArticleWriter()

    with pytest.raises(AllSourcesFailedError):
        collect(sources, fetcher, writer, SETTINGS, NOW)

    assert writer.written == []


def test_zero_articles_is_still_written() -> None:
    """記事が 0 件でも取得に成功していれば書く"""
    sources = [source("a")]
    fetcher = FakeArticleFetcher({"a": []})
    writer = FakeArticleWriter()

    result = collect(sources, fetcher, writer, SETTINGS, NOW)

    assert result.articles == []
    assert writer.written == [[]]


def test_logs_have_counts_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """ログには成否と件数だけが出て url も例外の文言も出ない"""
    sources = [source("a"), source("b")]
    fetcher = FakeArticleFetcher(
        {"a": [article("a", 1)], "b": FetchError("https://secret-b.example.test/feed が落ちた")}
    )

    with caplog.at_level(logging.DEBUG):
        collect(sources, fetcher, FakeArticleWriter(), SETTINGS, NOW)

    assert "secret" not in caplog.text
    assert "example.test" not in caplog.text
    assert "1/2" in caplog.text  # 成功した情報源の数 / 全体


def test_unexpected_exception_counts_as_failure_and_is_not_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """想定外の例外も、その情報源の失敗として数えて続ける（文言はログに出さない）"""
    sources = [source("a"), source("b")]
    fetcher = FakeArticleFetcher(
        {"a": RuntimeError("https://secret-a.example.test/feed で想定外"), "b": [article("b", 1)]}
    )
    writer = FakeArticleWriter()

    with caplog.at_level(logging.DEBUG):
        result = collect(sources, fetcher, writer, SETTINGS, NOW)

    assert result.failed_source_ids == ["a"]
    assert [a.source_id for a in result.articles] == ["b"]
    assert "secret" not in caplog.text
    assert "example.test" not in caplog.text


def test_all_unexpected_exceptions_raise_all_sources_failed() -> None:
    """全件が想定外の例外でも、段の失敗として扱い、何も書かない"""
    sources = [source("a"), source("b")]
    fetcher = FakeArticleFetcher({"a": RuntimeError("x"), "b": ValueError("y")})
    writer = FakeArticleWriter()

    with pytest.raises(AllSourcesFailedError):
        collect(sources, fetcher, writer, SETTINGS, NOW)

    assert writer.written == []
