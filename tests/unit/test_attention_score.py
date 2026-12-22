"""注目度：指標を情報源内の順位に変え、重みで平均する。"""

from __future__ import annotations

import random

import pytest

from newscast.curation.domain import attention_scores
from tests.factories import make_article

W = {"position": 1.0, "bookmarks": 1.0}


def test_position_only_source_scores_by_rank() -> None:
    """指標のない情報源は掲載順だけで (n-順位+1)/n になる"""
    articles = [make_article("zenn-trend", p) for p in (1, 2, 3, 4)]
    assert attention_scores(articles, W) == [1.0, 0.75, 0.5, 0.25]


def test_metric_and_position_are_averaged_by_weight() -> None:
    """指標と掲載順の順位を重み付き平均する"""
    articles = [
        make_article("hatena-it", 1, metrics={"bookmarks": 10}),
        make_article("hatena-it", 2, metrics={"bookmarks": 90}),
    ]
    # 1 件目: position 1.0, bookmarks 0.5 → 0.75。2 件目: position 0.5, bookmarks 1.0 → 0.75
    assert attention_scores(articles, W) == [0.75, 0.75]
    # 重みを変えると結果が変わる（コードは直さない）
    assert attention_scores(articles, {"position": 3.0, "bookmarks": 1.0}) == [0.875, 0.625]


def test_huge_metric_source_does_not_dominate() -> None:
    """指標の値が桁違いに大きい情報源が、一方的に上位を占めない"""
    articles = [
        make_article("hatena-it", p, metrics={"bookmarks": 1_000_000 * (4 - p)}) for p in (1, 2, 3)
    ] + [make_article("publickey", p, metrics={"bookmarks": 3 * (3 - p)}) for p in (1, 2, 3)]
    scores = attention_scores(articles, W)
    # 両方の 1 位は同じ点、2 位同士も同じ点（値の大きさでなく順位で決まる）
    assert scores[0] == scores[3] == 1.0
    assert scores[1] == scores[4]
    assert scores[2] == scores[5]


def test_tied_metric_values_share_rank() -> None:
    """同じ値は同じ順位になる"""
    articles = [
        make_article("hatena-it", 1, metrics={"bookmarks": 50}),
        make_article("hatena-it", 2, metrics={"bookmarks": 50}),
    ]
    scores = attention_scores(articles, {"bookmarks": 1.0})
    assert scores == [1.0, 1.0]


def test_article_missing_the_metric_gets_zero_for_it() -> None:
    """指標のない記事は、その指標の点が 0 になる"""
    articles = [
        make_article("hatena-it", 1, metrics={"bookmarks": 10}),
        make_article("hatena-it", 2),
    ]
    assert attention_scores(articles, {"bookmarks": 1.0}) == [1.0, 0.0]


def test_metric_without_weight_is_ignored() -> None:
    """重みのない指標は点に入らない"""
    articles = [make_article("hatena-it", 1, metrics={"bookmarks": 5})]
    assert attention_scores(articles, {"position": 1.0}) == [1.0]


def test_all_zero_weights_give_zero() -> None:
    """重みの合計が 0 なら 0 点"""
    assert attention_scores([make_article("zenn-trend", 1)], {"position": 0.0}) == [0.0]


def test_result_does_not_depend_on_input_order() -> None:
    """入力を並べ替えても、記事ごとの点は変わらない"""
    articles = [
        make_article(s, p, metrics={"bookmarks": (p * 7) % 5})
        for s in ("hatena-it", "zenn-trend")
        for p in range(1, 7)
    ]
    expected = {id(a): s for a, s in zip(articles, attention_scores(articles, W), strict=True)}
    shuffled = articles[:]
    random.Random(1).shuffle(shuffled)
    got = attention_scores(shuffled, W)
    assert {id(a): s for a, s in zip(shuffled, got, strict=True)} == pytest.approx(expected)
