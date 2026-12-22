"""編成：重複をまとめ、注目度を計算し、コーナーの枠で選ぶ。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from newscast.curation.domain.dedup import group_duplicates, normalize_url
from newscast.curation.domain.models import CurationSettings
from newscast.curation.domain.planning import planned_minutes
from newscast.curation.domain.ports import TitleSimilarity
from newscast.curation.domain.scoring import attention_scores
from newscast.shared.article import Article
from newscast.shared.lineup import Lineup, LineupCorner, Topic

_PRECISION = 6


class CurationOutcome(BaseModel):
    """編成結果と、ログに残す件数。"""

    model_config = ConfigDict(frozen=True)

    lineup: Lineup
    ignored_articles: int  # どのコーナーにも属さない情報源の記事
    topic_count: int  # 重複をまとめたあとのトピック数（枠で絞る前）


@dataclass(frozen=True)
class _Candidate:
    article: Article
    score: float
    corner_index: int
    url: str  # 正規化済み


def build_lineup(
    articles: Sequence[Article], settings: CurationSettings, similarity: TitleSimilarity
) -> CurationOutcome:
    """articles からコーナーごとのトピックを選ぶ。入力の並びに依らず、同じ入力は同じ結果になる。

    トピックの点 = 含む記事の最高点 + 加点 ×（異なる情報源の数 − 1）。
    所属コーナーは、最高点の記事（同点なら lineup.yaml で先のコーナー）の情報源のコーナー。
    枠が余っても他のコーナーから補わない。
    """
    corner_of_source = {
        source_id: index
        for index, corner in enumerate(settings.corners)
        for source_id in corner.source_ids
    }
    assigned = [a for a in articles if a.source_id in corner_of_source]
    scores = attention_scores(assigned, settings.scoring.weights)
    candidates = [
        _Candidate(a, s, corner_of_source[a.source_id], normalize_url(a.url))
        for a, s in zip(assigned, scores, strict=True)
    ]

    groups = group_duplicates(assigned, similarity, settings.dedup.title_similarity_threshold)
    bonus = settings.scoring.multi_source_bonus
    topics_by_corner: list[list[tuple[_Candidate, Topic]]] = [[] for _ in settings.corners]
    for members in groups:
        ordered = sorted((candidates[i] for i in members), key=_article_order)
        lead = ordered[0]
        extra_sources = len({c.article.source_id for c in ordered}) - 1
        topic = Topic(
            title=lead.article.title,
            score=round(lead.score + bonus * extra_sources, _PRECISION),
            articles=[c.article for c in ordered],
        )
        topics_by_corner[lead.corner_index].append((lead, topic))

    corners: list[LineupCorner] = []
    for corner, entries in zip(settings.corners, topics_by_corner, strict=True):
        entries.sort(key=_topic_order)
        selected = [topic for _, topic in entries[: corner.slots]]
        corners.append(
            LineupCorner(
                id=corner.id,
                name=corner.name,
                minutes=corner.minutes,
                slots=corner.slots,
                planned_minutes=planned_minutes(corner.minutes, len(selected), corner.slots),
                topics=selected,
            )
        )
    return CurationOutcome(
        lineup=Lineup(corners=corners),
        ignored_articles=len(articles) - len(assigned),
        topic_count=len(groups),
    )


def _article_order(c: _Candidate) -> tuple[float, int, float, str]:
    """記事の並び：点が高い → コーナーが先 → 公開が新しい → 正規化 URL。"""
    return (-c.score, c.corner_index, -c.article.published_at.timestamp(), c.url)


def _topic_order(entry: tuple[_Candidate, Topic]) -> tuple[float, float, str]:
    """コーナー内のトピックの並び：点が高い → 代表の公開が新しい → 代表の正規化 URL。"""
    lead, topic = entry
    return (-topic.score, -lead.article.published_at.timestamp(), lead.url)
