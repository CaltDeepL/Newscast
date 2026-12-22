"""台本から配信へ渡す詳細テキストの型。全トピックが出典 URL を持つ。"""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from newscast.shared.article import validate_http_url

HttpUrl = Annotated[str, AfterValidator(validate_http_url)]


class ShowNotesTopic(BaseModel):
    """トピック 1 つ分の要約と出典リンク。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    source_urls: list[HttpUrl] = Field(min_length=1, description="出典。1 件以上必須")


class ShowNotesCorner(BaseModel):
    """コーナー 1 つ分の詳細テキスト。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    corner_id: str = Field(min_length=1)
    corner_name: str = Field(min_length=1)
    topics: list[ShowNotesTopic]


class ShowNotes(BaseModel):
    """詳細テキスト。コーナーの並びは放送順。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    corners: list[ShowNotesCorner]

    @model_validator(mode="after")
    def _corner_ids_are_unique(self) -> ShowNotes:
        ids = [c.corner_id for c in self.corners]
        if len(ids) != len(set(ids)):
            raise ValueError("コーナーの corner_id が重複している")
        return self
