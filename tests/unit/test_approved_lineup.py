"""編成の承認フィクスチャ：固定の articles.json から、承認済みの lineup.json と同じ結果が出る。

tests/approved/lineup.json を書き換えるときは、人間の承認を得ること。
入力は tests/approved/articles.json（合成データ）、設定は tests/approved/lineup.yaml。
フィクスチャが確かめていること：
- ai-dev の候補が枠（3）より少ない（Claude 5 の 2 件が 1 トピックにまとまり、2 トピック → 3.33 分）
- it は候補 7 件のうち枠（5）だけを選ぶ
- 同じ URL（utm 付き・www 付き）と、見出しの似た記事が 1 トピックにまとまる
- 2 つのコーナーの情報源にまたがる話題は、点の高い it にだけ入る
- どのコーナーにも属さない情報源の記事は編成から外れる
"""

from __future__ import annotations

import json
from pathlib import Path

from newscast.curation.application import curate
from newscast.curation.infrastructure import (
    JsonFileArticleReader,
    JsonFileLineupWriter,
    RapidfuzzTitleSimilarity,
    load_settings,
)

APPROVED = Path(__file__).resolve().parents[1] / "approved"
SOURCES = Path(__file__).resolve().parents[2] / "config" / "sources.yaml"


def run_curation(tmp_path: Path) -> dict[str, object]:
    settings = load_settings(APPROVED / "lineup.yaml", SOURCES)
    out = tmp_path / "lineup.json"
    curate(
        JsonFileArticleReader(APPROVED / "articles.json"),
        JsonFileLineupWriter(out),
        settings,
        RapidfuzzTitleSimilarity(),
    )
    return json.loads(out.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_matches_approved_lineup(tmp_path: Path) -> None:
    """固定の articles.json から、承認済みの lineup.json と同じ結果が出る"""
    approved = json.loads((APPROVED / "lineup.json").read_text(encoding="utf-8"))
    assert run_curation(tmp_path) == approved


def test_approved_lineup_shows_shortage_and_cap(tmp_path: Path) -> None:
    """承認済みの結果に、不足と枠の上限が現れている（フィクスチャの意図の確認）"""
    corners = {c["id"]: c for c in run_curation(tmp_path)["corners"]}  # type: ignore[attr-defined]
    assert (len(corners["ai-dev"]["topics"]), corners["ai-dev"]["planned_minutes"]) == (2, 3.33)
    assert (len(corners["it"]["topics"]), corners["it"]["planned_minutes"]) == (5, 25.0)
    urls = [a["url"] for c in corners.values() for t in c["topics"] for a in t["articles"]]
    assert "https://other.example.test/x" not in urls


def test_same_result_every_time(tmp_path: Path) -> None:
    """同じ入力から、毎回同じ結果が出る"""
    first = run_curation(tmp_path)
    for _ in range(3):
        assert run_curation(tmp_path) == first
