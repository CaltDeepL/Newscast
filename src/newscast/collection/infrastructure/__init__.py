"""収集のインフラ層。外部ライブラリ（httpx・feedparser・yaml）はここだけで使う。"""

from newscast.collection.infrastructure.json_writer import JsonFileArticleWriter
from newscast.collection.infrastructure.rss_fetcher import RssFetcher, build_client
from newscast.collection.infrastructure.sources_config import (
    CollectionConfig,
    ConfigError,
    load_config,
)

__all__ = [
    "CollectionConfig",
    "ConfigError",
    "JsonFileArticleWriter",
    "RssFetcher",
    "build_client",
    "load_config",
]
