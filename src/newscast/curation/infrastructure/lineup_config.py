"""config/lineup.yaml の読み込み。yaml.safe_load だけを使う。

コーナーに書かれた情報源の id が config/sources.yaml にあるかを確かめる。
収集のコードは import せず、sources.yaml からは id の一覧だけを読む。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from newscast.curation.domain import CurationSettings


class LineupConfigError(Exception):
    """設定ファイルを読めない・内容が不正。文言に URL を入れない。"""


def load_settings(lineup_path: Path, sources_path: Path) -> CurationSettings:
    raw = _read_yaml(lineup_path, "lineup.yaml")
    try:
        settings = CurationSettings.model_validate(raw)
    except ValidationError as exc:
        # 入力値は含めず、項目の位置と種類だけを残す
        problems = ", ".join(
            f"{'.'.join(str(p) for p in e['loc']) or '(全体)'}: {e['type']}" for e in exc.errors()
        )
        raise LineupConfigError(f"lineup.yaml の内容が不正: {problems}") from None

    known = _source_ids(_read_yaml(sources_path, "sources.yaml"))
    unknown = [s for c in settings.corners for s in c.source_ids if s not in known]
    if unknown:
        raise LineupConfigError(f"sources.yaml にない情報源 id がコーナーに書かれている: {unknown}")
    return settings


def _read_yaml(path: Path, label: str) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError:
        raise LineupConfigError(f"{label} を読めない") from None
    except yaml.YAMLError:
        raise LineupConfigError(f"{label} の YAML を解析できない") from None


def _source_ids(sources_yaml: Any) -> set[str]:
    sources = sources_yaml.get("sources") if isinstance(sources_yaml, dict) else None
    if not isinstance(sources, list):
        raise LineupConfigError("sources.yaml の形が想定と違う（sources の一覧がない）")
    ids: set[str] = set()
    for entry in sources:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise LineupConfigError("sources.yaml の形が想定と違う（情報源に id がない）")
        ids.add(entry["id"])
    return ids
