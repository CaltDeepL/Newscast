"""shared の RunLog（StageLog）の検査。"""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from newscast.shared.run_log import RunLog, Stage, StageLog, StageStatus


def stage_log(stage: Stage = Stage.COLLECTION, **overrides: object) -> StageLog:
    base: dict[str, object] = {
        "stage": stage,
        "status": StageStatus.OK,
        "duration_seconds": 12.5,
        "item_count": 40,
    }
    return StageLog.model_validate(base | overrides)


def test_optional_measurements_default_to_zero_or_empty() -> None:
    """トークン数、TTS 文字数、金額、失敗した情報源の既定は 0 か空"""
    log = stage_log()
    assert (log.input_tokens, log.output_tokens, log.tts_chars) == (0, 0, 0)
    assert log.estimated_cost_jpy == 0
    assert log.failed_source_ids == []
    assert log.error_kind is None


def test_stage_names_follow_the_five_contexts() -> None:
    """段の名前は 5 つのコンテキストと同じ"""
    assert [s.value for s in Stage] == [
        "collection",
        "curation",
        "scripting",
        "synthesis",
        "publishing",
    ]


def test_unknown_stage_is_rejected() -> None:
    """列挙にない段の名前は拒否する"""
    with pytest.raises(ValidationError):
        stage_log(stage="collecton")


@pytest.mark.parametrize(
    "field",
    [
        "duration_seconds",
        "item_count",
        "input_tokens",
        "output_tokens",
        "tts_chars",
        "estimated_cost_jpy",
    ],
)
def test_negative_measurements_are_rejected(field: str) -> None:
    """負の計測値は拒否する"""
    with pytest.raises(ValidationError):
        stage_log(**{field: -1})


def test_duplicate_stages_are_rejected() -> None:
    """同じ段のログが 2 つあると拒否する"""
    with pytest.raises(ValidationError):
        RunLog(run_date=date(2026, 12, 22), stages=[stage_log(), stage_log()])


def test_unknown_field_is_rejected() -> None:
    """未知の項目は拒否する（URL やパスを入れる口を作らない）"""
    with pytest.raises(ValidationError):
        stage_log(feed_url="https://example.test/feed")
