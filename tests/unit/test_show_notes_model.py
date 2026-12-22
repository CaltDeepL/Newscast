"""shared の ShowNotes（ShowNotesCorner・ShowNotesTopic）の検査。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from newscast.shared.show_notes import ShowNotes, ShowNotesCorner, ShowNotesTopic


def topic(**overrides: object) -> ShowNotesTopic:
    base: dict[str, object] = {
        "title": "話題",
        "summary": "要約",
        "source_urls": ["https://example.test/a"],
    }
    return ShowNotesTopic.model_validate(base | overrides)


def corner(corner_id: str = "ai-dev", **overrides: object) -> ShowNotesCorner:
    base: dict[str, object] = {
        "id": corner_id,
        "name": "AI・開発",
        "topics": [topic()],
    }
    return ShowNotesCorner.model_validate(base | overrides)


def test_valid_show_notes() -> None:
    """有効な詳細テキストを作れる"""
    notes = ShowNotes(corners=[corner()])
    assert notes.corners[0].topics[0].source_urls == ["https://example.test/a"]


def test_topic_without_source_urls_is_rejected() -> None:
    """出典 URL が 0 件のトピックは拒否する"""
    with pytest.raises(ValidationError):
        topic(source_urls=[])


@pytest.mark.parametrize(
    "url", ["ftp://example.test/a", "javascript:alert(1)", "example.test/a", "https://", ""]
)
def test_non_http_source_urls_are_rejected(url: str) -> None:
    """http https 以外の出典 URL は拒否する"""
    with pytest.raises(ValidationError):
        topic(source_urls=["https://example.test/a", url])


@pytest.mark.parametrize("field", ["title", "summary"])
def test_empty_topic_text_is_rejected(field: str) -> None:
    """空の title と summary は拒否する"""
    with pytest.raises(ValidationError):
        topic(**{field: ""})


@pytest.mark.parametrize("field", ["id", "name"])
def test_empty_corner_fields_are_rejected(field: str) -> None:
    """空の corner id と corner name は拒否する"""
    with pytest.raises(ValidationError):
        corner(**{field: ""})


def test_duplicate_corner_ids_are_rejected() -> None:
    """コーナーの id が重複すると拒否する"""
    with pytest.raises(ValidationError):
        ShowNotes(corners=[corner("a"), corner("a")])


def test_unknown_field_is_rejected() -> None:
    """未知の項目は拒否する"""
    with pytest.raises(ValidationError):
        topic(body="本文")


@pytest.mark.parametrize("summary", [" ", "\n", "　", " \t\n"])
def test_whitespace_only_summary_is_rejected(summary: str) -> None:
    """空白だけの要約は拒否する"""
    with pytest.raises(ValidationError):
        topic(summary=summary)


def test_show_notes_is_frozen() -> None:
    """変更できない"""
    notes = ShowNotes(corners=[corner()])
    with pytest.raises(ValidationError):
        notes.corners = []  # type: ignore[misc]


@pytest.mark.parametrize("field", ["corner_id", "corner_name"])
def test_reference_style_names_are_not_accepted_on_a_corner_type(field: str) -> None:
    """コーナー自身の型は id と name を使う。参照用の corner id・corner name は受け付けない"""
    data: dict[str, object] = {"id": "ai-dev", "name": "AI・開発", "topics": [], field: "x"}
    with pytest.raises(ValidationError):
        ShowNotesCorner.model_validate(data)
