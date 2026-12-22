"""収集の例外。メッセージに URL や設定値を入れない（ログに出てもよい文言だけにする）。"""

from __future__ import annotations


class FetchError(Exception):
    """1 つの情報源の取得に失敗した（タイムアウト、HTTP エラー、解析不能など）。"""


class AllSourcesFailedError(Exception):
    """すべての情報源の取得に失敗した。"""
