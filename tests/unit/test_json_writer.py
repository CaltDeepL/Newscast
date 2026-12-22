"""articles.json の書き出し。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter

from newscast.collection.infrastructure import JsonFileArticleWriter
from newscast.shared.article import Article

ARTICLES = [
    Article(
        source_id="src",
        title="日本語の見出し",
        summary="要旨",
        url="https://example.test/a",
        published_at=datetime(2026, 12, 21, 12, 0, tzinfo=UTC),
        position=1,
        metrics={"bookmarks": 5},
    )
]


def test_roundtrip_as_article_list_keeps_japanese(tmp_path: Path) -> None:
    """list article として読み戻せ 日本語はそのまま残る"""
    path = tmp_path / "runs" / "2026-12-22" / "articles.json"

    JsonFileArticleWriter(path).write(ARTICLES)

    text = path.read_text(encoding="utf-8")
    assert "日本語の見出し" in text
    assert TypeAdapter(list[Article]).validate_json(text) == ARTICLES


def test_empty_list_is_written(tmp_path: Path) -> None:
    """空でも空の配列を書く"""
    path = tmp_path / "articles.json"
    JsonFileArticleWriter(path).write([])
    assert json.loads(path.read_text(encoding="utf-8")) == []


def test_overwrite_leaves_no_temp_file(tmp_path: Path) -> None:
    """上書きでき 一時ファイルを残さない"""
    path = tmp_path / "articles.json"
    writer = JsonFileArticleWriter(path)
    writer.write(ARTICLES)
    writer.write([])

    assert json.loads(path.read_text(encoding="utf-8")) == []
    assert [p.name for p in tmp_path.iterdir()] == ["articles.json"]
