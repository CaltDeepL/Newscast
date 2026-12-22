"""見出しの類似度。rapidfuzz はここだけで使う。"""

from __future__ import annotations

from rapidfuzz import fuzz


class RapidfuzzTitleSimilarity:
    """TitleSimilarity の rapidfuzz 実装（文字単位の編集距離にもとづく 0.0〜1.0）。"""

    def similarity(self, left: str, right: str) -> float:
        return float(fuzz.ratio(left, right)) / 100.0
