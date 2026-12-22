"""収集のドメイン層。標準ライブラリと pydantic だけに依存する。"""

from newscast.collection.domain.errors import AllSourcesFailedError, FetchError
from newscast.collection.domain.models import CollectionSettings, FetchResult, Source
from newscast.collection.domain.ports import ArticleFetcher
from newscast.collection.domain.rules import clean_summary, filter_recent

__all__ = [
    "AllSourcesFailedError",
    "ArticleFetcher",
    "CollectionSettings",
    "FetchError",
    "FetchResult",
    "Source",
    "clean_summary",
    "filter_recent",
]
