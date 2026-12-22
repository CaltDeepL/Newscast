"""config/sources.yaml の読み込み。yaml.safe_load だけを使う。"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from newscast.collection.domain import CollectionSettings, Source


class ConfigError(Exception):
    """設定ファイルを読めない・内容が不正。文言に設定値（URL など）を入れない。"""


class CollectionConfig(BaseModel):
    """設定ファイルの内容。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    collection: CollectionSettings
    sources: list[Source] = Field(min_length=1)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> CollectionConfig:
        ids = [s.id for s in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("情報源の id が重複している")
        return self

    @property
    def settings(self) -> CollectionSettings:
        return self.collection


def load_config(path: Path) -> CollectionConfig:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError:
        raise ConfigError("設定ファイルを読めない") from None
    except yaml.YAMLError:
        raise ConfigError("設定ファイルの YAML を解析できない") from None

    try:
        return CollectionConfig.model_validate(raw)
    except ValidationError as exc:
        # 入力値（URL など）は含めず、項目の位置と種類だけを残す
        problems = ", ".join(
            f"{'.'.join(str(p) for p in e['loc']) or '(全体)'}: {e['type']}" for e in exc.errors()
        )
        raise ConfigError(f"設定ファイルの内容が不正: {problems}") from None
