"""収集から編成へ渡す記事の型。本文は持たない（見出し・要旨・URL・指標だけ）。"""

from __future__ import annotations

from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

_ALLOWED_SCHEMES = frozenset({"http", "https"})


def validate_http_url(value: str) -> str:
    """http / https で、ホストを持つ URL だけを通す。"""
    parts = urlsplit(value)
    if parts.scheme.lower() not in _ALLOWED_SCHEMES or not parts.hostname:
        raise ValueError("URL は http または https で、ホストを含むこと")
    return value


class Article(BaseModel):
    """情報源から取得した記事 1 件。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    summary: str
    url: str
    published_at: AwareDatetime
    position: int = Field(ge=1, description="情報源内の掲載順（1 始まり）")
    metrics: dict[str, int] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def _url_is_http(cls, value: str) -> str:
        return validate_http_url(value)
