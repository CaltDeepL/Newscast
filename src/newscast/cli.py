"""各段のユースケースを順に呼ぶだけの入口。

newscast run --from collection --date 2026-12-22   # 収集 → 編成
newscast run --from curation --date 2026-12-22     # 編成だけ（articles.json が要る）
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import httpx

from newscast.collection.application import collect
from newscast.collection.domain import AllSourcesFailedError
from newscast.collection.infrastructure import (
    ConfigError,
    JsonFileArticleWriter,
    RssFetcher,
    build_client,
    load_config,
)
from newscast.curation.application import curate
from newscast.curation.domain import ArticlesUnavailableError
from newscast.curation.infrastructure import (
    JsonFileArticleReader,
    JsonFileLineupWriter,
    LineupConfigError,
    RapidfuzzTitleSimilarity,
    load_settings,
)

logger = logging.getLogger(__name__)

_JST = timezone(timedelta(hours=9))
_STAGES = ("collection", "curation")  # 実行する順。段が増えたらここに足す


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("日付は YYYY-MM-DD の形で指定する") from None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="newscast")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="段を実行する")
    run.add_argument(
        "--from",
        dest="from_stage",
        choices=_STAGES,
        default=_STAGES[0],
        help="この段から最後の段まで順に実行する",
    )
    run.add_argument("--date", type=_parse_date, help="作業フォルダの日付（既定は日本時間の今日）")
    return parser


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # httpx は INFO で「GET <URL>」を出す。URL をログに出さないため、WARNING 以上だけにする
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def main(
    argv: Sequence[str] | None = None,
    *,
    now: Callable[[], datetime] = _utc_now,
    transport: httpx.BaseTransport | None = None,
    config_path: Path = Path("config/sources.yaml"),
    lineup_config_path: Path = Path("config/lineup.yaml"),
    runs_root: Path = Path("runs"),
) -> int:
    """終了コードを返す。now・transport・パスはテストから差し替える。

    --from で指した段から最後の段まで順に実行し、途中の段が失敗したらそこで止める。
    """
    args = _build_parser().parse_args(argv)
    _configure_logging()

    started_at = now()
    run_date: date = args.date or started_at.astimezone(_JST).date()
    work_dir = runs_root / run_date.isoformat()

    for stage in _STAGES[_STAGES.index(args.from_stage) :]:
        if stage == "collection":
            code = _run_collection(config_path, work_dir, transport, started_at)
        else:
            code = _run_curation(config_path, lineup_config_path, work_dir)
        if code != 0:
            return code
    return 0


def _run_collection(
    config_path: Path,
    work_dir: Path,
    transport: httpx.BaseTransport | None,
    started_at: datetime,
) -> int:
    try:
        config = load_config(config_path)
    except ConfigError as exc:
        logger.error("収集: %s", exc)
        return 1

    client = build_client(transport)
    try:
        collect(
            config.sources,
            RssFetcher(client, config.settings),
            JsonFileArticleWriter(work_dir / "articles.json"),
            config.settings,
            started_at,
        )
    except AllSourcesFailedError:
        return 1
    finally:
        client.close()
    return 0


def _run_curation(config_path: Path, lineup_config_path: Path, work_dir: Path) -> int:
    try:
        settings = load_settings(lineup_config_path, config_path)
        curate(
            JsonFileArticleReader(work_dir / "articles.json"),
            JsonFileLineupWriter(work_dir / "lineup.json"),
            settings,
            RapidfuzzTitleSimilarity(),
        )
    except (LineupConfigError, ArticlesUnavailableError) as exc:
        logger.error("編成: %s", exc)
        return 1
    return 0
