"""編成のエラー。"""

from __future__ import annotations


class ArticlesUnavailableError(Exception):
    """入力の articles.json を読めない。文言にパスや中身を入れない。"""
