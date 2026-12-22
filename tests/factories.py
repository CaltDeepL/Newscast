"""テスト用の記事・設定の作り方。"""

from __future__ import annotations

from datetime import UTC, datetime

from newscast.curation.domain import Corner, CurationSettings, DedupSettings, ScoringSettings
from newscast.shared.article import Article

BASE_TIME = datetime(2026, 12, 22, 0, 0, tzinfo=UTC)


def make_article(
    source_id: str = "hatena-it",
    position: int = 1,
    *,
    title: str | None = None,
    url: str | None = None,
    metrics: dict[str, int] | None = None,
    published_at: datetime = BASE_TIME,
) -> Article:
    return Article(
        source_id=source_id,
        title=title or f"{source_id} の記事 {position}",
        summary="要旨",
        url=url or f"https://{source_id}.example.test/{position}",
        published_at=published_at,
        position=position,
        metrics=metrics or {},
    )


def make_settings(
    corners: list[Corner] | None = None,
    *,
    weights: dict[str, float] | None = None,
    bonus: float = 0.5,
    threshold: float = 0.85,
) -> CurationSettings:
    return CurationSettings(
        scoring=ScoringSettings(
            weights=weights if weights is not None else {"position": 1.0, "bookmarks": 1.0},
            multi_source_bonus=bonus,
        ),
        dedup=DedupSettings(title_similarity_threshold=threshold),
        corners=corners
        or [
            Corner(
                id="ai-dev",
                name="AI・開発",
                minutes=5,
                slots=3,
                source_ids=["zenn-trend", "publickey"],
            ),
            Corner(id="it", name="IT", minutes=25, slots=15, source_ids=["hatena-it"]),
        ],
    )
