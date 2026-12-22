"""TitleSimilarity の偽物。本物の文字列類似度（rapidfuzz）を使わない。"""

from __future__ import annotations

from collections.abc import Mapping


class FakeTitleSimilarity:
    """決めた見出しの組だけ類似度を返し、それ以外は 0.0 を返す（組の順は問わない）。"""

    def __init__(self, scores: Mapping[tuple[str, str], float] | None = None) -> None:
        self._scores = {frozenset(pair): value for pair, value in (scores or {}).items()}

    def similarity(self, left: str, right: str) -> float:
        return self._scores.get(frozenset((left, right)), 0.0)
