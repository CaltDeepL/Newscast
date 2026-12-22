"""articles.json の読み込みと lineup.json の書き出し。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from newscast.curation.domain import ArticlesUnavailableError
from newscast.curation.infrastructure import JsonFileArticleReader, JsonFileLineupWriter
from newscast.shared.lineup import Lineup, LineupCorner, Topic
from tests.factories import make_article


def test_reader_reads_articles_written_as_json(tmp_path: Path) -> None:
    """articles.json を Article の一覧として読む"""
    articles = [make_article("hatena-it", 1, metrics={"bookmarks": 3}), make_article("zenn-trend")]
    path = tmp_path / "articles.json"
    path.write_text(json.dumps([a.model_dump(mode="json") for a in articles]), encoding="utf-8")
    assert JsonFileArticleReader(path).read() == articles


@pytest.mark.parametrize("content", [None, "[", '{"a": 1}', '[{"title": "x"}]'])
def test_reader_rejects_missing_or_invalid_file(tmp_path: Path, content: str | None) -> None:
    """ファイルがない・壊れている・形が違うときは ArticlesUnavailableError"""
    path = tmp_path / "articles.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(ArticlesUnavailableError) as info:
        JsonFileArticleReader(path).read()
    assert str(tmp_path) not in str(info.value)  # パスも中身も文言に入れない


def test_writer_round_trips_and_leaves_no_temp_files(tmp_path: Path) -> None:
    """lineup.json に書いて読み戻すと同じ値になり、一時ファイルが残らない"""
    lineup = Lineup(
        corners=[
            LineupCorner(
                id="it",
                name="IT",
                minutes=25,
                slots=15,
                planned_minutes=1.67,
                topics=[Topic(title="話題", score=0.75, articles=[make_article()])],
            )
        ]
    )
    path = tmp_path / "runs" / "2026-12-22" / "lineup.json"
    JsonFileLineupWriter(path).write(lineup)
    assert Lineup.model_validate_json(path.read_text(encoding="utf-8")) == lineup
    assert [p.name for p in path.parent.iterdir()] == ["lineup.json"]
