"""台本から音声化・配信へ渡す台本の型。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Segment(BaseModel):
    """コーナー 1 つ分の台本。

    Segment はコーナーそのものではなく、コーナーに属する台本なので、コーナーを
    参照する名前（corner_id・corner_name）を使う。コーナー自身を表す型
    （LineupCorner・ShowNotesCorner）は id・name を使う。
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    corner_id: str = Field(min_length=1)
    corner_name: str = Field(min_length=1)
    text: str = Field(min_length=1, description="読み上げ原稿")

    @field_validator("text")
    @classmethod
    def _text_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("原稿が空白だけになっている")
        return value


class Script(BaseModel):
    """1 回分の読み上げ原稿全体。セグメントの並びが放送順。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    segments: list[Segment]

    @model_validator(mode="after")
    def _corner_ids_are_unique(self) -> Script:
        ids = [s.corner_id for s in self.segments]
        if len(ids) != len(set(ids)):
            raise ValueError("セグメントの corner_id が重複している")
        return self
