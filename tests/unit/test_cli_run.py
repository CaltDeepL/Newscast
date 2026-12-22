"""newscast run の通し（ネットワークは MockTransport、時刻は固定）。収集 → 編成の順に走る。"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from newscast.cli import main

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "rss"
NOW = datetime(2026, 12, 22, 0, 0, tzinfo=UTC)

CONFIG = """\
collection:
  window_hours: 24
  summary_max_chars: 200
sources:
  - id: hatena-it
    name: 合成はてブ
    url: https://hatena.feeds.example.test/it.xml
    metrics:
      bookmarks: hatena_bookmarkcount
  - id: zenn-trend
    name: 合成 Zenn
    url: https://zenn.feeds.example.test/feed.xml
  - id: publickey
    name: 合成 Publickey
    url: https://publickey.feeds.example.test/atom.xml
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

FILES = {
    "hatena.feeds.example.test": "hatena_it.xml",
    "zenn.feeds.example.test": "zenn.xml",
    "publickey.feeds.example.test": "publickey.xml",
}


def transport(failing: set[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host in failing:
            return httpx.Response(500)
        return httpx.Response(200, content=(FIXTURES / FILES[host]).read_bytes())

    return httpx.MockTransport(handler)


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    return path


def run(
    tmp_path: Path,
    config_path: Path,
    failing: set[str] | None = None,
    argv: list[str] | None = None,
    lineup: str = LINEUP,
) -> int:
    lineup_path = tmp_path / "lineup.yaml"
    lineup_path.write_text(lineup, encoding="utf-8")
    return main(
        argv or ["run", "--from", "collection", "--date", "2026-12-22"],
        now=lambda: NOW,
        transport=transport(failing or set()),
        config_path=config_path,
        lineup_config_path=lineup_path,
        runs_root=tmp_path / "runs",
    )


def articles_file(tmp_path: Path) -> Path:
    return tmp_path / "runs" / "2026-12-22" / "articles.json"


def lineup_file(tmp_path: Path) -> Path:
    return tmp_path / "runs" / "2026-12-22" / "lineup.json"


def test_success_writes_articles_json_and_returns_0(tmp_path: Path, config_path: Path) -> None:
    """成功すると runs 日付 articles json を書いて 0 を返す"""
    assert run(tmp_path, config_path) == 0

    data = json.loads(articles_file(tmp_path).read_text(encoding="utf-8"))
    titles = [a["title"] for a in data]
    # 24 時間より古い記事・日付なし・危険な URL は含まれない
    assert titles == [
        "合成記事 1",
        "合成記事 5（指標なし）",
        "合成トレンド 1",
        "合成トレンド 2",
        "合成 Atom 記事 1",
        "合成 Atom 記事 2（更新日だけ）",
    ]
    assert data[0]["metrics"] == {"bookmarks": 321}


def test_one_failure_still_returns_0(tmp_path: Path, config_path: Path) -> None:
    """1 件だけ失敗しても残りで続け 0 を返す"""
    assert run(tmp_path, config_path, failing={"zenn.feeds.example.test"}) == 0

    data = json.loads(articles_file(tmp_path).read_text(encoding="utf-8"))
    assert {a["source_id"] for a in data} == {"hatena-it", "publickey"}


def test_all_failures_return_1_and_write_nothing(tmp_path: Path, config_path: Path) -> None:
    """全件失敗なら 1 を返し articles json を書かない"""
    assert run(tmp_path, config_path, failing=set(FILES)) == 1
    assert not articles_file(tmp_path).exists()


def test_invalid_config_returns_1(tmp_path: Path) -> None:
    """設定が不正なら 1 を返す"""
    bad = tmp_path / "bad.yaml"
    bad.write_text("sources: [", encoding="utf-8")
    assert run(tmp_path, bad) == 1
    assert not articles_file(tmp_path).exists()


def test_bad_date_is_an_argument_error(tmp_path: Path, config_path: Path) -> None:
    """日付の形が不正なら引数エラーで終わる"""
    with pytest.raises(SystemExit) as info:
        run(tmp_path, config_path, argv=["run", "--from", "collection", "--date", "12/22"])
    assert info.value.code == 2


def test_unknown_stage_is_an_argument_error(tmp_path: Path, config_path: Path) -> None:
    """存在しない段は選べない"""
    with pytest.raises(SystemExit) as info:
        run(tmp_path, config_path, argv=["run", "--from", "scripting", "--date", "2026-12-22"])
    assert info.value.code == 2


def test_from_collection_also_runs_curation(tmp_path: Path, config_path: Path) -> None:
    """collection から始めると、編成まで続けて lineup.json を書く"""
    assert run(tmp_path, config_path) == 0

    data = json.loads(lineup_file(tmp_path).read_text(encoding="utf-8"))
    assert [c["id"] for c in data["corners"]] == ["ai-dev", "it"]
    assert all(len(c["topics"]) <= c["slots"] for c in data["corners"])
    assert sum(len(c["topics"]) for c in data["corners"]) > 0


def test_from_curation_uses_existing_articles_without_network(
    tmp_path: Path, config_path: Path
) -> None:
    """curation から始めると収集せず、既存の articles.json から lineup.json を作る"""
    assert run(tmp_path, config_path) == 0
    lineup_file(tmp_path).unlink()

    argv = ["run", "--from", "curation", "--date", "2026-12-22"]
    assert run(tmp_path, config_path, failing=set(FILES), argv=argv) == 0  # 全件失敗でも関係ない
    assert lineup_file(tmp_path).exists()


def test_curation_without_articles_returns_1(tmp_path: Path, config_path: Path) -> None:
    """articles.json がなければ、編成は 1 を返して lineup.json を書かない"""
    argv = ["run", "--from", "curation", "--date", "2026-12-22"]
    assert run(tmp_path, config_path, argv=argv) == 1
    assert not lineup_file(tmp_path).exists()


def test_collection_failure_stops_before_curation(tmp_path: Path, config_path: Path) -> None:
    """収集が全件失敗したら編成は走らない"""
    assert run(tmp_path, config_path, failing=set(FILES)) == 1
    assert not lineup_file(tmp_path).exists()


def test_lineup_with_unknown_source_returns_1(tmp_path: Path, config_path: Path) -> None:
    """lineup.yaml に sources.yaml にない情報源 id があると、編成は 1 を返す"""
    bad = LINEUP.replace("hatena-it]", "no-such-source]")
    assert run(tmp_path, config_path, lineup=bad) == 1
    assert not lineup_file(tmp_path).exists()


@pytest.mark.parametrize("failing", [set(), {"zenn.feeds.example.test"}, set(FILES)])
def test_no_url_in_stdout_or_logs(
    tmp_path: Path,
    config_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    failing: set[str],
) -> None:
    """標準出力とログに url が出ない"""
    with caplog.at_level(logging.DEBUG):
        run(tmp_path, config_path, failing=failing)

    output = capsys.readouterr()
    everything = output.out + output.err + caplog.text
    assert "example.test" not in everything
    assert "https://" not in everything
    assert "http://" not in everything


def test_httpx_logger_is_silent_at_info(
    tmp_path: Path, config_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """httpx のロガーは info を出さない"""
    caplog.set_level(logging.DEBUG)
    run(tmp_path, config_path)
    assert not [r for r in caplog.records if r.name.startswith(("httpx", "httpcore"))]
