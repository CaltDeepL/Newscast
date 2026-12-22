"""段の間で受け渡す 5 つの型（Article・Lineup・Script・ShowNotes・RunLog）の共通の検査。"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from newscast.shared.article import Article
from newscast.shared.lineup import Lineup
from newscast.shared.run_log import RunLog
from newscast.shared.script import Script
from newscast.shared.show_notes import ShowNotes

APPROVED = Path(__file__).parent.parent / "approved"


def sample_article() -> dict[str, Any]:
    return {
        "source_id": "hatena-it",
        "title": "見出し",
        "summary": "要旨",
        "url": "https://example.test/a",
        "published_at": datetime(2026, 12, 21, 12, 0, tzinfo=UTC).isoformat(),
        "position": 1,
        "metrics": {"bookmarks": 10},
    }


def sample_lineup() -> dict[str, Any]:
    return {
        "corners": [
            {
                "id": "ai-dev",
                "name": "AI・開発",
                "minutes": 5.0,
                "slots": 2,
                "planned_minutes": 3.0,
                "topics": [{"title": "話題", "score": 1.0, "articles": [sample_article()]}],
            }
        ]
    }


def sample_script() -> dict[str, Any]:
    return {"segments": [{"corner_id": "ai-dev", "corner_name": "AI・開発", "text": "原稿"}]}


def sample_show_notes() -> dict[str, Any]:
    return {
        "corners": [
            {
                "corner_id": "ai-dev",
                "corner_name": "AI・開発",
                "topics": [
                    {
                        "title": "話題",
                        "summary": "要約",
                        "source_urls": ["https://example.test/a"],
                    }
                ],
            }
        ]
    }


def sample_run_log() -> dict[str, Any]:
    return {
        "run_date": date(2026, 12, 22).isoformat(),
        "stages": [
            {
                "stage": "collection",
                "status": "ok",
                "duration_seconds": 12.5,
                "item_count": 40,
                "failed_source_ids": ["hatena-it"],
            },
            {
                "stage": "scripting",
                "status": "failed",
                "duration_seconds": 30.0,
                "item_count": 0,
                "input_tokens": 1000,
                "output_tokens": 500,
                "estimated_cost_jpy": 3.5,
                "error_kind": "validation",
            },
        ],
    }


# (型, サンプルを作る関数, 欠けると拒否されるべき必須項目の経路)
CASES: list[tuple[type[BaseModel], Callable[[], dict[str, Any]], list[list[str | int]]]] = [
    (
        Article,
        sample_article,
        [["source_id"], ["title"], ["summary"], ["url"], ["published_at"], ["position"]],
    ),
    (
        Lineup,
        sample_lineup,
        [
            ["corners"],
            ["corners", 0, "id"],
            ["corners", 0, "name"],
            ["corners", 0, "minutes"],
            ["corners", 0, "slots"],
            ["corners", 0, "planned_minutes"],
            ["corners", 0, "topics", 0, "title"],
            ["corners", 0, "topics", 0, "score"],
            ["corners", 0, "topics", 0, "articles"],
        ],
    ),
    (
        Script,
        sample_script,
        [
            ["segments"],
            ["segments", 0, "corner_id"],
            ["segments", 0, "corner_name"],
            ["segments", 0, "text"],
        ],
    ),
    (
        ShowNotes,
        sample_show_notes,
        [
            ["corners"],
            ["corners", 0, "corner_id"],
            ["corners", 0, "corner_name"],
            ["corners", 0, "topics"],
            ["corners", 0, "topics", 0, "title"],
            ["corners", 0, "topics", 0, "summary"],
            ["corners", 0, "topics", 0, "source_urls"],
        ],
    ),
    (
        RunLog,
        sample_run_log,
        [
            ["run_date"],
            ["stages"],
            ["stages", 0, "stage"],
            ["stages", 0, "status"],
            ["stages", 0, "duration_seconds"],
            ["stages", 0, "item_count"],
        ],
    ),
]

MODELS = [case[0] for case in CASES]


def without(data: dict[str, Any], path: list[str | int]) -> dict[str, Any]:
    """path が指す項目を取り除いた複製を返す。"""
    copy = json.loads(json.dumps(data))
    node: Any = copy
    for key in path[:-1]:
        node = node[key]
    del node[path[-1]]
    return copy  # type: ignore[no-any-return]


@pytest.mark.parametrize(("model", "sample"), [(c[0], c[1]) for c in CASES])
def test_json_roundtrip_gives_the_same_value(
    model: type[BaseModel], sample: Callable[[], dict[str, Any]]
) -> None:
    """JSON に書いて読み戻すと同じ値になる"""
    original = model.model_validate(sample())
    restored = model.model_validate_json(original.model_dump_json())
    assert restored == original


@pytest.mark.parametrize(
    ("model", "sample", "path"),
    [(model, sample, path) for model, sample, paths in CASES for path in paths],
    ids=lambda v: ".".join(map(str, v)) if isinstance(v, list) else getattr(v, "__name__", ""),
)
def test_missing_required_field_is_rejected(
    model: type[BaseModel], sample: Callable[[], dict[str, Any]], path: list[str | int]
) -> None:
    """必須項目が欠けたデータは拒否される"""
    with pytest.raises(ValidationError):
        model.model_validate(without(sample(), path))


def test_approved_articles_are_read_back_unchanged() -> None:
    """承認フィクスチャの articles.json を読み込んで書き戻しても同じ"""
    raw = json.loads((APPROVED / "articles.json").read_text(encoding="utf-8"))
    articles = [Article.model_validate(item) for item in raw]
    assert articles
    restored = [Article.model_validate_json(a.model_dump_json()) for a in articles]
    assert restored == articles


def test_approved_lineup_is_read_back_unchanged() -> None:
    """承認フィクスチャの lineup.json を読み込んで書き戻しても同じ"""
    lineup = Lineup.model_validate_json((APPROVED / "lineup.json").read_text(encoding="utf-8"))
    assert Lineup.model_validate_json(lineup.model_dump_json()) == lineup


def test_article_has_no_body_field() -> None:
    """Article に記事本文の項目がない"""
    forbidden = {"body", "content", "text", "html", "full_text", "article_body"}
    assert forbidden.isdisjoint(Article.model_fields)


def test_article_rejects_body_even_if_given() -> None:
    """本文を渡しても受け付けない"""
    with pytest.raises(ValidationError):
        Article.model_validate(sample_article() | {"body": "本文"})
