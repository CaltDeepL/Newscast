"""情報源・収集の設定・取得結果。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from newscast.shared.article import Article, validate_http_url


class Source(BaseModel):
    """RSS などの記事の取得元。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    url: str
    # 指標名 → フィードの項目名（例: bookmarks → hatena_bookmarkcount）。指標がなければ空
    metrics: dict[str, str] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def _url_is_http(cls, value: str) -> str:
        return validate_http_url(value)


class CollectionSettings(BaseModel):
    """収集の設定。値は config/sources.yaml にあり、コードには書かない。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    window_hours: int = Field(gt=0, description="実行時刻から遡って通す時間")
    summary_max_chars: int = Field(gt=1, description="要旨の最大文字数")


class FetchResult(BaseModel):
    """取得結果。集めた記事と、取得に失敗した情報源の id。"""

    model_config = ConfigDict(frozen=True)

    articles: list[Article]
    failed_source_ids: list[str] = Field(default_factory=list)
