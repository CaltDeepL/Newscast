"""全段から運用へ渡す実行ログの型。

段の成否・件数・所要時間・使用量だけを持つ。URL・パス・メールアドレスは持たない。
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Stage(StrEnum):
    """段の名前。5 つのコンテキストと同じ。"""

    COLLECTION = "collection"
    CURATION = "curation"
    SCRIPTING = "scripting"
    SYNTHESIS = "synthesis"
    PUBLISHING = "publishing"


class StageStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"


class StageLog(BaseModel):
    """段 1 つ分の実行結果。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    stage: Stage
    status: StageStatus
    duration_seconds: float = Field(ge=0)
    item_count: int = Field(ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    tts_chars: int = Field(default=0, ge=0)
    estimated_cost_jpy: float = Field(default=0, ge=0)
    failed_source_ids: list[str] = Field(
        default_factory=list, description="取得に失敗した情報源の id"
    )
    error_kind: str | None = Field(
        default=None, description="エラーの種類。メッセージや URL は入れない"
    )


class RunLog(BaseModel):
    """1 回分の実行ログ。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_date: date
    stages: list[StageLog]

    @model_validator(mode="after")
    def _stages_are_unique(self) -> RunLog:
        names = [s.stage for s in self.stages]
        if len(names) != len(set(names)):
            raise ValueError("同じ段のログが重複している")
        return self
