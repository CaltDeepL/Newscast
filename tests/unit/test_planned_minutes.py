"""コーナーの尺を縮める規則：設定した尺 × 選ばれた数 ÷ 枠（小数第 2 位に四捨五入）。"""

from __future__ import annotations

import pytest

from newscast.curation.domain import planned_minutes


@pytest.mark.parametrize(
    ("minutes", "selected", "slots", "expected"),
    [
        (5, 3, 3, 5.0),
        (5, 2, 3, 3.33),
        (5, 1, 3, 1.67),
        (5, 0, 3, 0.0),
        (25, 14, 15, 23.33),
        (5, 1, 8, 0.63),  # 0.625 は切り上げ（銀行丸めにしない）
        (2.5, 1, 3, 0.83),
    ],
)
def test_planned_minutes(minutes: float, selected: int, slots: int, expected: float) -> None:
    """尺 × 選ばれた数 ÷ 枠を、小数第 2 位に丸める"""
    assert planned_minutes(minutes, selected, slots) == expected


def test_planned_minutes_never_exceeds_configured_minutes() -> None:
    """丸めても、設定した尺を超えない（尺は小数第 2 位まで）"""
    assert planned_minutes(1.01, 3, 3) == 1.01
