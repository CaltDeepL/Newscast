"""編成から台本へ渡す編成結果の型。本文は持たない（見出し・点・出典の記事だけ）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from newscast.shared.article import Article


class Topic(BaseModel):
    """同じ出来事を扱う記事のまとまり。出典の記事を 1 件以上持つ。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str = Field(min_length=1, description="代表の見出し")
    score: float = Field(ge=0, description="注目度スコア（加点を含む）")
    articles: list[Article] = Field(min_length=1, description="出典。先頭が代表の記事")


class LineupCorner(BaseModel):
    """コーナー 1 つ分の編成結果。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    minutes: float = Field(gt=0, description="設定した尺（分）")
    slots: int = Field(ge=1, description="設定した枠（トピック数の上限）")
    planned_minutes: float = Field(ge=0, description="実際に使う尺（分）")
    topics: list[Topic] = Field(default_factory=list)

    @model_validator(mode="after")
    def _within_limits(self) -> LineupCorner:
        if len(self.topics) > self.slots:
            raise ValueError("トピックの数が枠を超えている")
        if self.planned_minutes > self.minutes:
            raise ValueError("planned_minutes が設定した尺を超えている")
        return self


class Lineup(BaseModel):
    """編成結果。コーナーの並びは lineup.yaml の順。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    corners: list[LineupCorner]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Lineup:
        ids = [c.id for c in self.corners]
        if len(ids) != len(set(ids)):
            raise ValueError("コーナーの id が重複している")
        return self
