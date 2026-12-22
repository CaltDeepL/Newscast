"""articles.json の書き出し。

一時ファイルに書いてから置き換え、途中で落ちても壊れたファイルを残さない。
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path

from newscast.shared.article import Article


class JsonFileArticleWriter:
    """ArticleWriter の JSON ファイル実装。"""

    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, articles: Sequence[Article]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            [a.model_dump(mode="json") for a in articles], ensure_ascii=False, indent=2
        )
        fd, tmp_name = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                tmp.write(payload + "\n")
            os.replace(tmp_name, self._path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
