"""各段のユースケースを順に呼ぶだけの入口。

newscast run --from collection --date 2026-12-22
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

logger = logging.getLogger(__name__)

_JST = timezone(timedelta(hours=9))
_STAGES = ("collection",)  # 今は収集だけ。段が増えたらここに足す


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
    run.add_argument("--from", dest="from_stage", choices=_STAGES, default=_STAGES[0])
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
    runs_root: Path = Path("runs"),
) -> int:
    """終了コードを返す。now・transport・パスはテストから差し替える。"""
    args = _build_parser().parse_args(argv)
    _configure_logging()

    started_at = now()
    run_date: date = args.date or started_at.astimezone(_JST).date()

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
            JsonFileArticleWriter(runs_root / run_date.isoformat() / "articles.json"),
            config.settings,
            started_at,
        )
    except AllSourcesFailedError:
        return 1
    finally:
        client.close()
    return 0
