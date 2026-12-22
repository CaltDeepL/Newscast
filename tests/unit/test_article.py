"""shared.Article の検証。"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from newscast.shared.article import Article


def make(**overrides: object) -> Article:
    base: dict[str, object] = {
        "source_id": "src",
        "title": "見出し",
        "summary": "要旨",
        "url": "https://example.test/a",
        "published_at": datetime(2026, 12, 21, 12, 0, tzinfo=UTC),
        "position": 1,
    }
    return Article.model_validate(base | overrides)


def test_valid_article_has_empty_metrics_by_default() -> None:
    """有効な記事を作れて metrics の既定は空"""
    article = make()
    assert article.metrics == {}


def test_json_roundtrip() -> None:
    """json に書いて読み戻せる"""
    article = make(metrics={"bookmarks": 12})
    assert Article.model_validate_json(article.model_dump_json()) == article


@pytest.mark.parametrize("url", ["http://example.test/a", "https://example.test/a"])
def test_http_and_https_urls_are_accepted(url: str) -> None:
    """http と https の url は通る"""
    assert make(url=url).url == url


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.test/a",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "data:text/html,x",
        "//example.test/a",
        "example.test/a",
        "https://",
        "",
    ],
)
def test_non_http_urls_are_rejected(url: str) -> None:
    """http https 以外の url は拒否する"""
    with pytest.raises(ValidationError):
        make(url=url)


def test_naive_datetime_is_rejected() -> None:
    """タイムゾーンのない日時は拒否する"""
    with pytest.raises(ValidationError):
        make(published_at=datetime(2026, 12, 21, 12, 0))


@pytest.mark.parametrize("position", [0, -1])
def test_position_must_be_at_least_one(position: int) -> None:
    """position は 1 以上"""
    with pytest.raises(ValidationError):
        make(position=position)


@pytest.mark.parametrize("field", ["source_id", "title"])
def test_empty_source_id_and_title_are_rejected(field: str) -> None:
    """空の source id と title は拒否する"""
    with pytest.raises(ValidationError):
        make(**{field: ""})


def test_article_is_frozen() -> None:
    """変更できない"""
    article = make()
    with pytest.raises(ValidationError):
        article.title = "別の見出し"  # type: ignore[misc]


def test_unknown_field_is_rejected() -> None:
    """未知の項目は拒否する"""
    with pytest.raises(ValidationError):
        make(body="本文")
