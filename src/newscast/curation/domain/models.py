"""編成の設定。値は config/lineup.yaml にあり、コードには書かない。"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Corner(BaseModel):
    """コーナーの定義。尺・枠・どの情報源から選ぶか。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    minutes: float = Field(gt=0, description="設定した尺（分）")
    slots: int = Field(ge=1, description="枠（選ぶトピック数の上限）")
    source_ids: list[str] = Field(min_length=1)

    @field_validator("minutes")
    @classmethod
    def _minutes_have_at_most_two_decimals(cls, value: float) -> float:
        # planned_minutes を小数第 2 位に丸めても、設定した尺を超えないようにする
        if Decimal(str(value)).as_tuple().exponent < -2:  # type: ignore[operator]
            raise ValueError("尺は小数第 2 位まで")
        return value

    @field_validator("source_ids")
    @classmethod
    def _source_ids_are_unique(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("コーナー内で情報源の id が重複している")
        return value


class ScoringSettings(BaseModel):
    """注目度の設定。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    weights: dict[str, float] = Field(
        description="指標名 → 重み。`position`（掲載順）は予約された指標名"
    )
    multi_source_bonus: float = Field(
        ge=0, description="2 つ目以降の情報源 1 つにつき、トピックに足す点"
    )

    @field_validator("weights")
    @classmethod
    def _weights_are_not_negative(cls, value: dict[str, float]) -> dict[str, float]:
        if any(w < 0 for w in value.values()):
            raise ValueError("重みは 0 以上")
        return value


class DedupSettings(BaseModel):
    """重複除去の設定。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title_similarity_threshold: float = Field(
        gt=0, le=1, description="見出しの類似度（0〜1）がこの値以上なら同じトピックにまとめる"
    )


class CurationSettings(BaseModel):
    """編成の設定全体。コーナーの並びは lineup.yaml に書いた順（同点のときの優先順）。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scoring: ScoringSettings
    dedup: DedupSettings
    corners: list[Corner] = Field(min_length=1)

    @model_validator(mode="after")
    def _corners_are_consistent(self) -> CurationSettings:
        ids = [c.id for c in self.corners]
        if len(ids) != len(set(ids)):
            raise ValueError("コーナーの id が重複している")
        source_ids = [s for c in self.corners for s in c.source_ids]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("同じ情報源が複数のコーナーに書かれている")
        return self
