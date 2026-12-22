"""articles.json の読み込みと lineup.json の書き出し。

書き出しは一時ファイルに書いてから置き換え、途中で落ちても壊れたファイルを残さない。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from newscast.curation.domain import ArticlesUnavailableError
from newscast.shared.article import Article
from newscast.shared.lineup import Lineup

_ARTICLES = TypeAdapter(list[Article])


class JsonFileArticleReader:
    """ArticleReader の JSON ファイル実装。"""

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> list[Article]:
        try:
            return _ARTICLES.validate_json(self._path.read_bytes())
        except OSError:
            raise ArticlesUnavailableError("articles.json を読めない") from None
        except ValidationError:
            raise ArticlesUnavailableError("articles.json の内容が不正") from None


class JsonFileLineupWriter:
    """LineupWriter の JSON ファイル実装。"""

    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, lineup: Lineup) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = lineup.model_dump_json(indent=2)
        fd, tmp_name = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                tmp.write(payload + "\n")
            os.replace(tmp_name, self._path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
