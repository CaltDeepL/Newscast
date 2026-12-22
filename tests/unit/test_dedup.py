"""コードでの重複除去：URL の正規化と、見出しの類似度による分類。"""

from __future__ import annotations

import pytest

from newscast.curation.domain import group_duplicates, normalize_title, normalize_url
from tests.factories import make_article
from tests.fakes.title_similarity import FakeTitleSimilarity


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("https://Example.TEST/a", "https://example.test/a"),
        ("http://example.test/a", "https://example.test/a"),
        ("https://www.example.test/a", "https://example.test/a"),
        ("https://example.test/a/", "https://example.test/a"),
        ("https://example.test/a#section", "https://example.test/a"),
        ("https://example.test:443/a", "https://example.test/a"),
        ("https://example.test/a?utm_source=x&utm_medium=y", "https://example.test/a"),
        ("https://example.test/a?fbclid=1", "https://example.test/a"),
        ("https://example.test/a?b=2&a=1", "https://example.test/a?a=1&b=2"),
    ],
)
def test_urls_that_point_to_same_page_normalize_equal(left: str, right: str) -> None:
    """同じページを指す URL は、正規化すると同じになる"""
    assert normalize_url(left) == normalize_url(right)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("https://example.test/a", "https://example.test/b"),
        ("https://example.test/a?id=1", "https://example.test/a?id=2"),
        ("https://example.test/a", "https://other.test/a"),
    ],
)
def test_different_pages_stay_different(left: str, right: str) -> None:
    """別のページは区別される"""
    assert normalize_url(left) != normalize_url(right)


@pytest.mark.parametrize("url", ["https://example.test:abc/a", "https://example.test:99999/a"])
def test_invalid_port_does_not_raise(url: str) -> None:
    """ポートが不正な URL でも落ちず、ポートを無視して正規化する"""
    assert normalize_url(url) == "https://example.test/a"


def test_normalize_title_unifies_width_case_and_spaces() -> None:
    """見出しは全角半角・大文字小文字・空白をそろえる"""
    assert normalize_title("　ＡＩ  Ｎｅｗｓ\u3000です ") == "ai news です"


def test_same_url_after_normalization_is_one_group() -> None:
    """正規化後に同じ URL の記事は 1 つにまとまる"""
    articles = [
        make_article("hatena-it", 1, title="見出し A", url="https://example.test/x?utm_source=a"),
        make_article("publickey", 1, title="全く別の見出し", url="https://www.example.test/x/"),
        make_article("hatena-it", 2, title="別の話題", url="https://example.test/y"),
    ]
    assert group_duplicates(articles, FakeTitleSimilarity(), 0.85) == [[0, 1], [2]]


def test_similar_titles_at_or_above_threshold_are_grouped() -> None:
    """見出しがしきい値以上に似た記事は 1 つにまとまる（境目を含む）"""
    articles = [
        make_article("hatena-it", 1, title="Alpha"),
        make_article("publickey", 1, title="Beta"),
        make_article("zenn-trend", 1, title="Gamma"),
    ]
    sim = FakeTitleSimilarity({("alpha", "beta"): 0.85, ("alpha", "gamma"): 0.849})
    assert group_duplicates(articles, sim, 0.85) == [[0, 1], [2]]


def test_threshold_is_a_parameter() -> None:
    """しきい値を上げると、まとまらなくなる"""
    articles = [make_article("hatena-it", 1, title="A"), make_article("publickey", 1, title="B")]
    sim = FakeTitleSimilarity({("a", "b"): 0.9})
    assert group_duplicates(articles, sim, 0.85) == [[0, 1]]
    assert group_duplicates(articles, sim, 0.95) == [[0], [1]]


def test_grouping_is_transitive() -> None:
    """A≈B、B≈C なら 3 件とも 1 つにまとまる"""
    articles = [make_article("hatena-it", n, title=t) for n, t in enumerate(["a", "b", "c"], 1)]
    sim = FakeTitleSimilarity({("a", "b"): 0.9, ("b", "c"): 0.9})
    assert group_duplicates(articles, sim, 0.85) == [[0, 1, 2]]


def test_no_articles_gives_no_groups() -> None:
    """記事がなければグループもない"""
    assert group_duplicates([], FakeTitleSimilarity(), 0.85) == []
