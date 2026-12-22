"""編成のルール：枠、不足、所属、加点、決定性。"""

from __future__ import annotations

import random
from datetime import timedelta

from newscast.curation.domain import Corner, build_lineup
from newscast.shared.article import Article
from newscast.shared.lineup import Lineup, LineupCorner
from tests.factories import BASE_TIME, make_article, make_settings
from tests.fakes.title_similarity import FakeTitleSimilarity

NO_SIMILARITY = FakeTitleSimilarity()


def corners(*, ai_slots: int = 3, it_slots: int = 15) -> list[Corner]:
    return [
        Corner(
            id="ai-dev",
            name="AI・開発",
            minutes=5,
            slots=ai_slots,
            source_ids=["zenn-trend", "publickey"],
        ),
        Corner(id="it", name="IT", minutes=25, slots=it_slots, source_ids=["hatena-it"]),
    ]


def hatena(n: int) -> list[Article]:
    """n 件の IT の記事（指標は掲載順と逆に並べ、順位が揃うようにする）。"""
    return [make_article("hatena-it", p, metrics={"bookmarks": 1000 - p}) for p in range(1, n + 1)]


def by_id(lineup: Lineup, corner_id: str) -> LineupCorner:
    return next(c for c in lineup.corners if c.id == corner_id)


def test_corner_never_exceeds_slots_and_takes_highest_scores() -> None:
    """どのコーナーも枠を超えず、点の高い順に選ぶ"""
    settings = make_settings(corners(it_slots=3))
    outcome = build_lineup(hatena(10), settings, NO_SIMILARITY)
    it = by_id(outcome.lineup, "it")
    assert [t.title for t in it.topics] == [f"hatena-it の記事 {p}" for p in (1, 2, 3)]
    assert it.planned_minutes == 25.0


def test_shortage_is_not_filled_from_other_corners() -> None:
    """記事が足りないコーナーは枠を満たさず、他のコーナーから補わない"""
    articles = [
        make_article("zenn-trend", 1),
        make_article("publickey", 1),
        *hatena(20),
    ]
    outcome = build_lineup(articles, make_settings(corners()), NO_SIMILARITY)
    ai = by_id(outcome.lineup, "ai-dev")
    it = by_id(outcome.lineup, "it")
    assert len(ai.topics) == 2
    assert ai.planned_minutes == 3.33  # 5 分 × 2 ÷ 3
    assert len(it.topics) == 15  # 余った枠を IT で埋め返さない
    assert it.planned_minutes == 25.0


def test_empty_corner_has_zero_minutes() -> None:
    """0 件のコーナーは 0 分で、空のまま残る"""
    outcome = build_lineup(hatena(3), make_settings(corners()), NO_SIMILARITY)
    ai = by_id(outcome.lineup, "ai-dev")
    assert ai.topics == []
    assert ai.planned_minutes == 0.0
    assert [c.id for c in outcome.lineup.corners] == ["ai-dev", "it"]


def test_topic_spanning_two_corners_goes_to_the_corner_of_top_contribution() -> None:
    """2 つのコーナーの情報源にまたがるトピックは、寄与が最大の記事のコーナーにだけ入る"""
    shared_url = "https://news.example.test/big-story"
    articles = [
        make_article("hatena-it", 1, url=shared_url, title="大きな話題", metrics={"bookmarks": 9}),
        make_article("hatena-it", 2, metrics={"bookmarks": 1}),
        # publickey 側は 2 件中の 2 位 → 点が低い
        make_article("publickey", 1, title="別の話題"),
        make_article("publickey", 2, url=shared_url, title="大きな話題（Publickey）"),
    ]
    lineup = build_lineup(articles, make_settings(corners()), NO_SIMILARITY).lineup
    holders = [
        c.id for c in lineup.corners for t in c.topics if shared_url in {a.url for a in t.articles}
    ]
    assert holders == ["it"]  # 2 つのコーナーには出ない
    it = by_id(lineup, "it")
    assert it.topics[0].title == "大きな話題"
    assert {a.source_id for a in it.topics[0].articles} == {"hatena-it", "publickey"}
    assert "大きな話題" not in [t.title for t in by_id(lineup, "ai-dev").topics]


def test_tie_between_corners_goes_to_the_corner_written_first() -> None:
    """寄与が同点なら、lineup.yaml で先に書いたコーナーに入る"""
    shared_url = "https://news.example.test/tie"
    articles = [
        make_article("hatena-it", 1, url=shared_url, metrics={"bookmarks": 9}),
        make_article("publickey", 1, url=shared_url),
    ]
    first_ai = build_lineup(articles, make_settings(corners()), NO_SIMILARITY).lineup
    assert len(by_id(first_ai, "ai-dev").topics) == 1
    assert by_id(first_ai, "it").topics == []

    it_first = list(reversed(corners()))
    first_it = build_lineup(articles, make_settings(it_first), NO_SIMILARITY).lineup
    assert len(by_id(first_it, "it").topics) == 1
    assert by_id(first_it, "ai-dev").topics == []


def test_multi_source_topic_gets_bonus_per_extra_source() -> None:
    """複数の情報源に載ったトピックは、設定した加点を受ける"""
    url = "https://news.example.test/shared"
    articles = [
        make_article("zenn-trend", 1, url=url),
        make_article("publickey", 1, url=url),
        make_article("publickey", 2),
    ]
    with_bonus = build_lineup(articles, make_settings(corners(), bonus=0.5), NO_SIMILARITY)
    topics = by_id(with_bonus.lineup, "ai-dev").topics
    assert [t.score for t in topics] == [1.5, 0.5]  # 1.0 + 0.5、単独の 2 位は 0.5

    no_bonus = build_lineup(articles, make_settings(corners(), bonus=0.0), NO_SIMILARITY)
    assert [t.score for t in by_id(no_bonus.lineup, "ai-dev").topics] == [1.0, 0.5]


def test_bonus_can_lift_a_topic_over_a_higher_single_source_one() -> None:
    """加点で、単独の高順位の記事を抜ける"""
    url = "https://news.example.test/shared"
    articles = [
        make_article("zenn-trend", 1, title="単独の 1 位"),
        make_article("zenn-trend", 2, url=url, title="複数載った話題"),
        make_article("publickey", 1, url=url),
        make_article("publickey", 2),
    ]
    topics = by_id(
        build_lineup(articles, make_settings(corners(), bonus=0.5), NO_SIMILARITY).lineup, "ai-dev"
    ).topics
    assert topics[0].articles[0].url == url
    assert topics[0].score == 1.5  # max(0.5, 1.0) + 0.5


def test_similar_titles_become_one_topic_with_all_sources() -> None:
    """見出しが似た記事は 1 つのトピックにまとまり、出典を全部持つ"""
    articles = [
        make_article("zenn-trend", 1, title="Claude 新機能"),
        make_article("publickey", 1, title="Claude の新機能"),
    ]
    sim = FakeTitleSimilarity({("claude 新機能", "claude の新機能"): 0.9})
    topics = by_id(build_lineup(articles, make_settings(corners()), sim).lineup, "ai-dev").topics
    assert len(topics) == 1
    assert {a.source_id for a in topics[0].articles} == {"zenn-trend", "publickey"}


def test_articles_from_sources_in_no_corner_are_ignored() -> None:
    """どのコーナーにも属さない情報源の記事は編成から外れる"""
    articles = [*hatena(2), make_article("unlisted", 1)]
    outcome = build_lineup(articles, make_settings(corners()), NO_SIMILARITY)
    titles = [t.title for c in outcome.lineup.corners for t in c.topics]
    assert "unlisted の記事 1" not in titles
    assert outcome.ignored_articles == 1
    assert outcome.topic_count == 2


def test_topic_keeps_sources_but_no_body() -> None:
    """トピックは出典の記事を持ち、代表の見出しを title にする"""
    lineup = build_lineup(hatena(1), make_settings(corners()), NO_SIMILARITY).lineup
    topic = by_id(lineup, "it").topics[0]
    assert topic.title == topic.articles[0].title
    assert topic.articles[0].url.startswith("https://")


def test_same_input_gives_same_result_including_ties_and_input_order() -> None:
    """同じ入力からは、同点の並びも含めて毎回同じ結果になる（入力の並びにも依らない）"""
    # 同点だらけの入力：順位が同じ値の記事が複数ある
    articles = [
        make_article(
            s,
            p,
            metrics={"bookmarks": 10 if p % 2 else 20},
            published_at=BASE_TIME - timedelta(hours=p % 3),
        )
        for s in ("hatena-it", "zenn-trend", "publickey")
        for p in range(1, 9)
    ]
    settings = make_settings(corners(ai_slots=4, it_slots=5))
    expected = build_lineup(articles, settings, NO_SIMILARITY).lineup
    assert build_lineup(articles, settings, NO_SIMILARITY).lineup == expected
    for seed in range(5):
        shuffled = articles[:]
        random.Random(seed).shuffle(shuffled)
        assert build_lineup(shuffled, settings, NO_SIMILARITY).lineup == expected


def test_settings_alone_change_the_result() -> None:
    """枠・尺・コーナーの情報源は設定を変えるだけで結果に反映される"""
    articles = [*hatena(4), make_article("zenn-trend", 1)]
    base = build_lineup(articles, make_settings(corners(it_slots=4)), NO_SIMILARITY).lineup
    assert len(by_id(base, "it").topics) == 4

    fewer = build_lineup(articles, make_settings(corners(it_slots=2)), NO_SIMILARITY).lineup
    assert len(by_id(fewer, "it").topics) == 2

    moved = [
        Corner(id="ai-dev", name="AI・開発", minutes=8, slots=3, source_ids=["hatena-it"]),
        Corner(id="it", name="IT", minutes=25, slots=15, source_ids=["zenn-trend"]),
    ]
    swapped = build_lineup(articles, make_settings(moved), NO_SIMILARITY).lineup
    assert len(by_id(swapped, "ai-dev").topics) == 3  # hatena の 4 件のうち枠 3
    assert by_id(swapped, "ai-dev").planned_minutes == 8.0
    assert len(by_id(swapped, "it").topics) == 1
