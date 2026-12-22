"""編成のユースケース：articles.json → lineup.json（偽の入出力）。"""

from __future__ import annotations

import logging

import pytest

from newscast.curation.application import curate
from newscast.curation.domain import ArticlesUnavailableError
from tests.factories import make_article, make_settings
from tests.fakes.curation_io import FakeArticleReader, FakeLineupWriter
from tests.fakes.title_similarity import FakeTitleSimilarity


def test_reads_curates_and_writes_once() -> None:
    """記事を読み、編成して、lineup を 1 回書く"""
    writer = FakeLineupWriter()
    articles = [make_article("zenn-trend", 1), make_article("hatena-it", 1)]
    outcome = curate(FakeArticleReader(articles), writer, make_settings(), FakeTitleSimilarity())
    assert writer.written == [outcome.lineup]
    assert [len(c.topics) for c in outcome.lineup.corners] == [1, 1]


def test_unreadable_articles_stop_without_writing() -> None:
    """articles を読めなければ止まり、何も書かない"""
    writer = FakeLineupWriter()
    reader = FakeArticleReader(ArticlesUnavailableError("読めない"))
    with pytest.raises(ArticlesUnavailableError):
        curate(reader, writer, make_settings(), FakeTitleSimilarity())
    assert writer.written == []


def test_logs_counts_only(caplog: pytest.LogCaptureFixture) -> None:
    """ログには件数と所要時間だけを出し、URL・見出しは出さない"""
    articles = [
        make_article("zenn-trend", 1, title="秘密めいた見出し"),
        make_article("hatena-it", 1),
        make_article("unlisted", 1),
    ]
    with caplog.at_level(logging.DEBUG):
        curate(
            FakeArticleReader(articles), FakeLineupWriter(), make_settings(), FakeTitleSimilarity()
        )
    text = caplog.text
    assert "ai-dev 1/3" in text
    assert "it 1/15" in text
    assert "秘密めいた見出し" not in text
    assert "example.test" not in text
    assert "https://" not in text
