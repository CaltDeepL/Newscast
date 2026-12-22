"""注目度スコア：各指標を情報源内の順位に変え、重みを掛けて平均する。

指標の値の大きさは使わない（情報源ごとに単位が桁違いのため）。
掲載順（position）も指標の 1 つとして扱う。点は 0〜1 になり、どの情報源も同じ尺度で比べられる。
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence

from newscast.shared.article import Article

POSITION = "position"
_PRECISION = 6


def attention_scores(articles: Sequence[Article], weights: Mapping[str, float]) -> list[float]:
    """記事ごとの注目度を、入力と同じ並びで返す。"""
    by_source: dict[str, list[int]] = defaultdict(list)
    for index, article in enumerate(articles):
        by_source[article.source_id].append(index)

    scores = [0.0] * len(articles)
    for indexes in by_source.values():
        metric_names = sorted({POSITION, *(m for i in indexes for m in articles[i].metrics)})
        total_weight = sum(weights.get(name, 0.0) for name in metric_names)
        if total_weight == 0:
            continue
        weighted = [0.0] * len(indexes)
        for name in metric_names:
            weight = weights.get(name, 0.0)
            if weight == 0:
                continue
            for slot, rank_score in enumerate(_rank_scores(articles, indexes, name)):
                weighted[slot] += weight * rank_score
        for slot, index in enumerate(indexes):
            scores[index] = round(weighted[slot] / total_weight, _PRECISION)
    return scores


def _rank_scores(articles: Sequence[Article], indexes: list[int], metric: str) -> list[float]:
    """情報源の記事 1 つにつき (n-順位+1)/n を返す。同じ値は同順位。指標のない記事は 0。"""
    values: list[float | None] = []
    for i in indexes:
        article = articles[i]
        if metric == POSITION:
            values.append(-float(article.position))  # 掲載順は小さいほど上位
        else:
            raw = article.metrics.get(metric)
            values.append(None if raw is None else float(raw))
    present = [v for v in values if v is not None]
    n = len(present)
    result: list[float] = []
    for value in values:
        if value is None:
            result.append(0.0)
            continue
        rank = 1 + sum(1 for other in present if other > value)
        result.append((n - rank + 1) / n)
    return result
