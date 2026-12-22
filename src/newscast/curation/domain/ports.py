"""外部ライブラリへのポート。実装は infrastructure に置く。"""

from __future__ import annotations

from typing import Protocol


class TitleSimilarity(Protocol):
    def similarity(self, left: str, right: str) -> float:
        """2 つの見出しの似ている度合いを 0.0〜1.0 で返す（1.0 が完全一致）。"""
        ...
