"""shared の Lineup（Topic・LineupCorner）の型の検査。"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from newscast.shared.article import Article
from newscast.shared.lineup import Lineup, LineupCorner, Topic


def article(n: int = 1) -> Article:
    return Article(
        source_id="hatena-it",
        title=f"合成記事 {n}",
        summary="要旨",
        url=f"https://example.test/{n}",
        published_at=datetime(2026, 12, 22, 0, 0, tzinfo=UTC),
        position=n,
        metrics={"bookmarks": 100},
    )


def topic(n: int = 1) -> Topic:
    return Topic(title=f"合成記事 {n}", score=0.5, articles=[article(n)])


def corner(topics: list[Topic], slots: int = 3, planned: float = 5.0) -> LineupCorner:
    return LineupCorner(
        id="ai-dev",
        name="AI・開発",
        minutes=5,
        slots=slots,
        planned_minutes=planned,
        topics=topics,
    )


def test_json_round_trip_gives_same_value() -> None:
    """JSON に書いて読み戻すと同じ値になる"""
    lineup = Lineup(corners=[corner([topic(1), topic(2)], planned=3.33)])
    restored = Lineup.model_validate_json(lineup.model_dump_json())
    assert restored == lineup


def test_topic_without_article_is_rejected() -> None:
    """出典 URL（記事）のないトピックは拒否される"""
    with pytest.raises(ValidationError):
        Topic(title="出典なし", score=0.1, articles=[])


def test_topic_has_no_body_field() -> None:
    """本文の項目を持たない（未知の項目は拒否される）"""
    with pytest.raises(ValidationError):
        Topic.model_validate(
            {"title": "t", "score": 0.1, "articles": [article().model_dump()], "body": "本文"}
        )
    assert "body" not in Topic.model_fields
    assert "body" not in LineupCorner.model_fields


def test_corner_rejects_more_topics_than_slots() -> None:
    """枠を超えるトピックを持つコーナーは拒否される"""
    with pytest.raises(ValidationError):
        corner([topic(1), topic(2)], slots=1)


@pytest.mark.parametrize("planned", [-0.1, 5.01])
def test_planned_minutes_must_be_between_zero_and_minutes(planned: float) -> None:
    """planned_minutes は 0 以上、設定した尺以下"""
    with pytest.raises(ValidationError):
        corner([topic(1)], planned=planned)


def test_corner_ids_must_be_unique() -> None:
    """コーナーの id が重複した Lineup は拒否される"""
    with pytest.raises(ValidationError):
        Lineup(corners=[corner([]), corner([])])
