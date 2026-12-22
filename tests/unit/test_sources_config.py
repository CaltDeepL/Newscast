"""config/sources.yaml の読み込み。"""

from __future__ import annotations

from pathlib import Path

import pytest

from newscast.collection.infrastructure import ConfigError, load_config

ROOT = Path(__file__).resolve().parents[2]

VALID = """\
collection:
  window_hours: 24
  summary_max_chars: 200
sources:
  - id: one
    name: 一つ目
    url: https://example.test/one.xml
  - id: two
    name: 二つ目
    url: https://example.test/two.xml
    metrics:
      bookmarks: hatena_bookmarkcount
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_repository_sources_yaml_has_three_unique_sources() -> None:
    """リポジトリの sources yaml は 3 件で id が重ならない"""
    config = load_config(ROOT / "config" / "sources.yaml")

    assert [s.id for s in config.sources] == ["hatena-it", "zenn-trend", "publickey"]
    assert config.settings.window_hours == 24
    assert config.settings.summary_max_chars == 200
    assert config.sources[0].metrics == {"bookmarks": "hatena_bookmarkcount"}
    assert config.sources[1].metrics == {}
    assert all(s.url.startswith("https://") for s in config.sources)


def test_adding_a_source_needs_only_yaml(tmp_path: Path) -> None:
    """情報源の追加は yaml を足すだけで済む"""
    assert len(load_config(write(tmp_path, VALID)).sources) == 2
    added = VALID + "  - id: three\n    name: 三つ目\n    url: https://example.test/three.xml\n"
    assert [s.id for s in load_config(write(tmp_path, added)).sources] == ["one", "two", "three"]


def test_metric_mapping_is_loaded(tmp_path: Path) -> None:
    """指標の対応が読まれる"""
    config = load_config(write(tmp_path, VALID))
    assert config.sources[1].metrics == {"bookmarks": "hatena_bookmarkcount"}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "sources: []\ncollection: {window_hours: 24, summary_max_chars: 200}\n",
        VALID.replace("id: two", "id: one"),
        VALID.replace("https://example.test/one.xml", "ftp://example.test/one.xml"),
        VALID.replace("window_hours: 24", "window_hours: 0"),
        VALID.replace("collection:", "unknown: 1\ncollection:"),
        VALID + "    extra: 1\n",
        "!!python/object/apply:os.system ['echo hi']\n",
        "sources: [",
    ],
)
def test_invalid_config_raises_config_error(tmp_path: Path, text: str) -> None:
    """不正な設定は configerror"""
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, text))


def test_missing_file_raises_config_error(tmp_path: Path) -> None:
    """ファイルがなければ configerror"""
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.yaml")


def test_config_error_message_has_no_values(tmp_path: Path) -> None:
    """configerror の文言に設定値を含めない"""
    text = VALID.replace("https://example.test/one.xml", "ftp://secret-host.example.test/one.xml")
    with pytest.raises(ConfigError) as info:
        load_config(write(tmp_path, text))
    assert "secret-host" not in str(info.value)
