"""rapidfuzz による見出しの類似度（実物）。"""

from __future__ import annotations

from newscast.curation.infrastructure import RapidfuzzTitleSimilarity

sim = RapidfuzzTitleSimilarity()


def test_identical_titles_score_one() -> None:
    """同じ見出しは 1.0"""
    assert sim.similarity("Claude の新機能", "Claude の新機能") == 1.0


def test_unrelated_titles_score_low() -> None:
    """無関係な見出しは低い"""
    assert sim.similarity("Claude の新機能", "日銀が政策金利を据え置き") < 0.3


def test_score_is_symmetric_and_in_range() -> None:
    """順序に依らず、0〜1 に収まる"""
    a, b = "Python 3.14 がリリース", "Python 3.14 リリース、新機能まとめ"
    assert sim.similarity(a, b) == sim.similarity(b, a)
    assert 0.0 <= sim.similarity(a, b) <= 1.0
    assert sim.similarity(a, b) > 0.6
