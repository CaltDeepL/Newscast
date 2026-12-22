"""コーナーの尺を縮める規則。"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def planned_minutes(minutes: float, selected: int, slots: int) -> float:
    """設定した尺 × 選ばれた数 ÷ 枠。小数第 2 位に四捨五入する（0.625 → 0.63）。"""
    exact = Decimal(str(minutes)) * selected / slots
    return float(exact.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
