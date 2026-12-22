"""収集の業務ルール（24 時間の窓、要旨の整形）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from newscast.collection.domain import CollectionSettings, clean_summary, filter_recent
from newscast.shared.article import Article

NOW = datetime(2026, 12, 22, 0, 0, tzinfo=UTC)
SETTINGS = CollectionSettings(window_hours=24, summary_max_chars=200)


def article(published_at: datetime, url: str = "https://example.test/a") -> Article:
    return Article(
        source_id="src",
        title="見出し",
        summary="要旨",
        url=url,
        published_at=published_at,
        position=1,
    )


class TestCleanSummary:
    def test_strips_tags_and_unescapes_entities(self) -> None:
        """html タグを除いてエンティティを戻す"""
        assert clean_summary("<p>要旨 <b>太字</b> &amp; 続き</p>", 200) == "要旨 太字 & 続き"

    def test_drops_script_and_style_contents(self) -> None:
        """script と style の中身は捨てる"""
        raw = "前<script>alert(1)</script><style>p{color:red}</style>後"
        assert clean_summary(raw, 200) == "前後"

    def test_collapses_whitespace_and_trims(self) -> None:
        """空白は1つにまとめて前後を削る"""
        assert clean_summary("  あ\n\n い\t う  ", 200) == "あ い う"

    def test_text_at_max_length_is_kept(self) -> None:
        """最大字数ちょうどはそのまま"""
        assert clean_summary("あ" * 200, 200) == "あ" * 200

    def test_longer_text_is_cut_to_max_including_ellipsis(self) -> None:
        """最大字数を超えたら切り 省略記号を含めて最大字数に収める"""
        result = clean_summary("あ" * 500, 200)
        assert len(result) == 200
        assert result.endswith("…")

    def test_empty_stays_empty(self) -> None:
        """空文字は空文字"""
        assert clean_summary("", 200) == ""

    def test_broken_html_does_not_crash(self) -> None:
        """壊れた html でも落ちない"""
        assert "要旨" in clean_summary("<p>要旨<b", 200)


class TestFilterRecent:
    def test_only_articles_within_window_pass(self) -> None:
        """24 時間以内の記事だけ通す"""
        recent = article(NOW - timedelta(hours=23, minutes=59))
        old = article(NOW - timedelta(hours=24, seconds=1))
        assert filter_recent([recent, old], NOW, SETTINGS) == [recent]

    def test_window_edges_are_inclusive(self) -> None:
        """ちょうど 24 時間前と今は通す"""
        edge = article(NOW - timedelta(hours=24))
        now = article(NOW)
        assert filter_recent([edge, now], NOW, SETTINGS) == [edge, now]

    def test_future_articles_are_dropped(self) -> None:
        """未来の日付は通さない"""
        future = article(NOW + timedelta(seconds=1))
        assert filter_recent([future], NOW, SETTINGS) == []

    def test_timezones_are_compared_as_instants(self) -> None:
        """別のタイムゾーンでも同じ瞬間で比べる"""
        jst = timezone(timedelta(hours=9))
        inside = article((NOW - timedelta(hours=23)).astimezone(jst))
        outside = article((NOW - timedelta(hours=25)).astimezone(jst))
        assert filter_recent([inside, outside], NOW, SETTINGS) == [inside]

    def test_window_length_comes_from_settings(self) -> None:
        """窓の長さは設定で変わる"""
        short = CollectionSettings(window_hours=1, summary_max_chars=200)
        old = article(NOW - timedelta(hours=2))
        assert filter_recent([old], NOW, short) == []


class TestSettings:
    @pytest.mark.parametrize("field", ["window_hours", "summary_max_chars"])
    def test_non_positive_values_are_rejected(self, field: str) -> None:
        """0 以下は拒否する"""
        values = {"window_hours": 24, "summary_max_chars": 200} | {field: 0}
        with pytest.raises(ValidationError):
            CollectionSettings(**values)
