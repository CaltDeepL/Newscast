"""config/lineup.yaml の読み込みと、sources.yaml との整合の確認。"""

from __future__ import annotations

from pathlib import Path

import pytest

from newscast.curation.infrastructure import LineupConfigError, load_settings

ROOT = Path(__file__).resolve().parents[2]

SOURCES = """\
collection: {window_hours: 24, summary_max_chars: 200}
sources:
  - {id: hatena-it, name: A, url: "https://a.example.test/rss"}
  - {id: zenn-trend, name: B, url: "https://b.example.test/rss"}
  - {id: publickey, name: C, url: "https://c.example.test/rss"}
"""

LINEUP = """\
scoring:
  weights: {position: 1.0, bookmarks: 1.0}
  multi_source_bonus: 0.5
dedup:
  title_similarity_threshold: 0.85
corners:
  - {id: ai-dev, name: AI・開発, minutes: 5, slots: 3, source_ids: [zenn-trend, publickey]}
  - {id: it, name: IT, minutes: 25, slots: 15, source_ids: [hatena-it]}
"""


def write(tmp_path: Path, lineup: str = LINEUP, sources: str = SOURCES) -> tuple[Path, Path]:
    lineup_path = tmp_path / "lineup.yaml"
    sources_path = tmp_path / "sources.yaml"
    lineup_path.write_text(lineup, encoding="utf-8")
    sources_path.write_text(sources, encoding="utf-8")
    return lineup_path, sources_path


def test_valid_config_loads_in_written_order(tmp_path: Path) -> None:
    """正しい設定を読め、コーナーは書いた順に並ぶ"""
    settings = load_settings(*write(tmp_path))
    assert [c.id for c in settings.corners] == ["ai-dev", "it"]
    assert settings.corners[0].slots == 3
    assert settings.scoring.weights == {"position": 1.0, "bookmarks": 1.0}
    assert settings.scoring.multi_source_bonus == 0.5
    assert settings.dedup.title_similarity_threshold == 0.85


def test_unknown_source_id_stops_with_error(tmp_path: Path) -> None:
    """sources.yaml にない情報源 id を書くと、エラーで止まる"""
    bad = LINEUP.replace("publickey]", "no-such-source]")
    with pytest.raises(LineupConfigError, match="no-such-source"):
        load_settings(*write(tmp_path, lineup=bad))


@pytest.mark.parametrize(
    "bad",
    [
        LINEUP.replace("id: it,", "id: ai-dev,"),  # コーナー id の重複
        LINEUP.replace("source_ids: [hatena-it]", "source_ids: [hatena-it, zenn-trend]"),
        LINEUP.replace("slots: 3", "slots: 0"),
        LINEUP.replace("minutes: 5", "minutes: -1"),
        LINEUP.replace("minutes: 5", "minutes: 1.005"),  # 尺は小数第 2 位まで
        LINEUP.replace("threshold: 0.85", "threshold: 1.5"),
        LINEUP.replace("multi_source_bonus: 0.5", "multi_source_bonus: -1"),
        LINEUP.replace("scoring:", "unknown: 1\nscoring:"),
        "corners: []",
        "[",
    ],
)
def test_invalid_config_is_rejected(tmp_path: Path, bad: str) -> None:
    """不正な設定はエラーで止まる"""
    with pytest.raises(LineupConfigError):
        load_settings(*write(tmp_path, lineup=bad))


def test_missing_files_are_errors(tmp_path: Path) -> None:
    """設定ファイルが読めなければエラー"""
    lineup_path, sources_path = write(tmp_path)
    with pytest.raises(LineupConfigError):
        load_settings(tmp_path / "nothing.yaml", sources_path)
    with pytest.raises(LineupConfigError):
        load_settings(lineup_path, tmp_path / "nothing.yaml")


def test_malformed_sources_file_is_an_error(tmp_path: Path) -> None:
    """sources.yaml の形が想定外ならエラー"""
    with pytest.raises(LineupConfigError):
        load_settings(*write(tmp_path, sources="sources: 3"))


def test_error_message_does_not_contain_urls(tmp_path: Path) -> None:
    """エラーの文言に URL を含めない"""
    bad = LINEUP.replace("slots: 3", "slots: 0")
    with pytest.raises(LineupConfigError) as info:
        load_settings(*write(tmp_path, lineup=bad))
    assert "example.test" not in str(info.value)
    assert "https://" not in str(info.value)


def test_repository_lineup_matches_repository_sources() -> None:
    """リポジトリの config/lineup.yaml は config/sources.yaml と矛盾しない"""
    settings = load_settings(ROOT / "config" / "lineup.yaml", ROOT / "config" / "sources.yaml")
    assert [(c.id, c.slots, c.minutes) for c in settings.corners] == [
        ("ai-dev", 3, 5),
        ("it", 15, 25),
    ]
