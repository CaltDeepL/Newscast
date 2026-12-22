"""shared の Script（Segment）の検査。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from newscast.shared.script import Script, Segment


def segment(corner_id: str = "ai-dev", **overrides: object) -> Segment:
    base: dict[str, object] = {
        "corner_id": corner_id,
        "corner_name": "AI・開発",
        "text": "おはようございます。",
    }
    return Segment.model_validate(base | overrides)


def test_valid_script_keeps_segment_order() -> None:
    """セグメントの並びがそのまま残る"""
    script = Script(segments=[segment("a"), segment("b")])
    assert [s.corner_id for s in script.segments] == ["a", "b"]


@pytest.mark.parametrize("field", ["corner_id", "corner_name", "text"])
def test_empty_segment_fields_are_rejected(field: str) -> None:
    """空の corner id、corner name、text は拒否する"""
    with pytest.raises(ValidationError):
        segment(**{field: ""})


def test_duplicate_corner_ids_are_rejected() -> None:
    """同じコーナーのセグメントが 2 つあると拒否する"""
    with pytest.raises(ValidationError):
        Script(segments=[segment("a"), segment("a")])


def test_unknown_field_is_rejected() -> None:
    """未知の項目は拒否する"""
    with pytest.raises(ValidationError):
        segment(extra="x")


def test_script_is_frozen() -> None:
    """変更できない"""
    script = Script(segments=[segment()])
    with pytest.raises(ValidationError):
        script.segments = []  # type: ignore[misc]


@pytest.mark.parametrize("text", [" ", "\n", "　", " \t\n"])
def test_whitespace_only_text_is_rejected(text: str) -> None:
    """空白だけの原稿は拒否する"""
    with pytest.raises(ValidationError):
        segment(text=text)


def test_text_is_kept_as_given() -> None:
    """前後に空白のある原稿は、そのまま保つ（勝手に削らない）"""
    assert segment(text=" 原稿 \n").text == " 原稿 \n"


@pytest.mark.parametrize("field", ["id", "name"])
def test_corner_own_style_names_are_not_accepted_on_a_segment(field: str) -> None:
    """Segment はコーナーを参照する型なので corner id・corner name を使い、id・name は受け付けない"""
    data: dict[str, object] = {
        "corner_id": "ai-dev",
        "corner_name": "AI・開発",
        "text": "原稿",
        field: "x",
    }
    with pytest.raises(ValidationError):
        Segment.model_validate(data)
