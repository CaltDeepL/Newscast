"""コードでの重複除去：URL の正規化と、見出しの文字列類似度で同じ記事をまとめる。

「明らかな重複」だけを消す。別言語など、文字列で拾えない同じ話題のまとめは P1-4（LLM）の仕事。
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from urllib.parse import parse_qsl, urlencode, urlsplit

from newscast.curation.domain.ports import TitleSimilarity
from newscast.shared.article import Article

_TRACKING_PARAMS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid"})
_DEFAULT_PORTS = {"http": 80, "https": 443}


def normalize_url(url: str) -> str:
    """同じページを指す URL が同じ文字列になるようにそろえる。

    scheme は https に統一、ホストは小文字で先頭の www. を外す、既定のポートとフラグメントと
    末尾のスラッシュを外す、追跡用のクエリ（utm_* など）を外して残りを並べ替える。
    """
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    try:
        port = parts.port
    except ValueError:  # 不正なポート（:abc など）は無視する
        port = None
    if port is not None and port != _DEFAULT_PORTS.get(parts.scheme.lower()):
        host = f"{host}:{port}"
    query = sorted(
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    )
    path = parts.path.rstrip("/")
    suffix = f"?{urlencode(query)}" if query else ""
    return f"https://{host}{path}{suffix}"


def normalize_title(title: str) -> str:
    """全角半角・大文字小文字・空白の違いをなくす。"""
    return " ".join(unicodedata.normalize("NFKC", title).casefold().split())


def group_duplicates(
    articles: Sequence[Article], similarity: TitleSimilarity, threshold: float
) -> list[list[int]]:
    """同じ話題とみなす記事の添字をまとめる。

    正規化後に同じ URL、または見出しの類似度がしきい値以上の組は同じグループ（推移的に連結）。
    グループ内は添字の昇順、グループは先頭の添字の昇順。
    """
    parent = list(range(len(articles)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        root_i, root_j = find(i), find(j)
        if root_i != root_j:
            parent[max(root_i, root_j)] = min(root_i, root_j)

    urls = [normalize_url(a.url) for a in articles]
    titles = [normalize_title(a.title) for a in articles]
    for i in range(len(articles)):
        for j in range(i + 1, len(articles)):
            if urls[i] == urls[j] or similarity.similarity(titles[i], titles[j]) >= threshold:
                union(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(len(articles)):
        groups.setdefault(find(i), []).append(i)
    return sorted(groups.values(), key=lambda members: members[0])
