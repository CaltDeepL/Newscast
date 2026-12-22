"""RssFetcher を、MockTransport と手書きの合成 XML で確かめる（本物のネットワークは使わない）。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from newscast.collection.domain import CollectionSettings, FetchError, Source
from newscast.collection.infrastructure import RssFetcher, build_client

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "rss"
SETTINGS = CollectionSettings(window_hours=24, summary_max_chars=200)

HATENA = Source(
    id="hatena-it",
    name="合成はてブ",
    url="https://feeds.example.test/hatena.xml",
    metrics={"bookmarks": "hatena_bookmarkcount"},
)
ZENN = Source(id="zenn", name="合成 Zenn", url="https://feeds.example.test/zenn.xml")
PUBLICKEY = Source(id="publickey", name="合成 Publickey", url="https://feeds.example.test/pk.xml")


def serve(body: bytes, status: int = 200) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, content=body)

    return handler


def fetcher(
    handler: Callable[[httpx.Request], httpx.Response], max_bytes: int = 1_000_000
) -> RssFetcher:
    client = build_client(transport=httpx.MockTransport(handler))
    return RssFetcher(client, SETTINGS, max_bytes=max_bytes)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class TestParsing:
    def test_extracts_articles_and_metrics(self) -> None:
        """はてブ風のフィードから記事と指標を取り出す"""
        articles = fetcher(serve(fixture("hatena_it.xml"))).fetch(HATENA)

        first = articles[0]
        assert first.source_id == "hatena-it"
        assert first.title == "合成記事 1"
        assert first.url == "https://example.test/hatena/1"
        assert first.metrics == {"bookmarks": 321}
        assert first.position == 1
        assert first.published_at.isoformat() == "2026-12-21T12:00:00+00:00"

    def test_summary_is_cleaned(self) -> None:
        """要旨は html を除いて整形される"""
        articles = fetcher(serve(fixture("hatena_it.xml"))).fetch(HATENA)
        assert articles[0].summary == "要旨 1 & 続き"

    def test_body_content_is_never_read(self) -> None:
        """本文 content encoded は読まない"""
        articles = fetcher(serve(fixture("hatena_it.xml"))).fetch(HATENA)
        assert all("SECRET-BODY-TEXT" not in a.summary for a in articles)
        assert all("SECRET-BODY-TEXT" not in a.model_dump_json() for a in articles)

    def test_drops_undated_and_unsafe_entries_but_keeps_feed_positions(self) -> None:
        """公開日時のない記事と危険な url の記事は除き 順番は元のまま残す"""
        articles = fetcher(serve(fixture("hatena_it.xml"))).fetch(HATENA)
        # 3 件目（日付なし）と 4 件目（javascript:）が落ち、5 件目は元の順番 5 のまま
        assert [(a.title, a.position) for a in articles] == [
            ("合成記事 1", 1),
            ("合成記事 2（古い）", 2),
            ("合成記事 5（指標なし）", 5),
        ]

    def test_entry_without_metric_has_empty_metrics(self) -> None:
        """指標の要素がない記事は metrics が空"""
        articles = fetcher(serve(fixture("hatena_it.xml"))).fetch(HATENA)
        assert articles[-1].metrics == {}

    def test_source_without_metrics_has_empty_metrics(self) -> None:
        """指標を持たない情報源は metrics が空"""
        articles = fetcher(serve(fixture("zenn.xml"))).fetch(ZENN)
        assert [a.metrics for a in articles] == [{}, {}]
        assert [a.position for a in articles] == [1, 2]

    def test_rss2_dates_are_normalized_to_utc(self) -> None:
        """rss2 の日付はタイムゾーンを考えて utc にそろう"""
        articles = fetcher(serve(fixture("zenn.xml"))).fetch(ZENN)
        assert articles[0].published_at.isoformat() == "2026-12-21T11:30:00+00:00"

    def test_atom_ignores_content_and_falls_back_to_updated(self) -> None:
        """atom は content を読まず 公開日がなければ更新日を使う"""
        articles = fetcher(serve(fixture("publickey.xml"))).fetch(PUBLICKEY)
        assert [a.summary for a in articles] == ["Atom の要旨", "公開日はなく更新日だけ"]
        assert articles[1].published_at.isoformat() == "2026-12-21T10:00:00+00:00"
        assert all("SECRET-BODY-TEXT" not in a.summary for a in articles)

    def test_long_summary_is_cut_to_configured_length(self) -> None:
        """長い要旨は設定の字数に切る"""
        long_item = "あ" * 500
        xml = (
            '<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
            "<item><title>長い</title><link>https://example.test/x</link>"
            f"<description>{long_item}</description>"
            "<pubDate>Mon, 21 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>"
        ).encode()
        articles = fetcher(serve(xml)).fetch(ZENN)
        assert len(articles[0].summary) == SETTINGS.summary_max_chars

    def test_body_only_rss_item_gets_empty_summary(self) -> None:
        """description がなく content:encoded だけの item は、本文を要旨にせず空にする"""
        xml = (
            '<?xml version="1.0"?><rss version="2.0" '
            'xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><title>t</title>'
            "<item><title>本文だけ</title><link>https://example.test/x</link>"
            "<content:encoded>&lt;p&gt;SECRET-BODY-TEXT&lt;/p&gt;</content:encoded>"
            "<pubDate>Mon, 21 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>"
        ).encode()
        articles = fetcher(serve(xml)).fetch(ZENN)
        assert [a.summary for a in articles] == [""]

    def test_body_only_atom_entry_gets_empty_summary(self) -> None:
        """summary がなく content だけの Atom entry は、本文を要旨にせず空にする"""
        xml = (
            '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>t</title>'
            "<id>tag:example.test,2026:f</id><updated>2026-12-21T15:00:00Z</updated>"
            '<entry><title>本文だけ</title><link rel="alternate" href="https://example.test/x"/>'
            "<id>tag:example.test,2026:x</id><published>2026-12-21T15:00:00Z</published>"
            '<updated>2026-12-21T15:00:00Z</updated><content type="html">'
            "&lt;p&gt;SECRET-BODY-TEXT&lt;/p&gt;</content></entry></feed>"
        ).encode()
        articles = fetcher(serve(xml)).fetch(PUBLICKEY)
        assert [a.summary for a in articles] == [""]


class TestFailures:
    @pytest.mark.parametrize("status", [404, 500, 503])
    def test_http_errors_become_fetch_error(self, status: int) -> None:
        """http エラーは fetcherror"""
        with pytest.raises(FetchError):
            fetcher(serve(b"", status)).fetch(ZENN)

    def test_timeout_becomes_fetch_error(self) -> None:
        """タイムアウトは fetcherror"""

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timeout", request=request)

        with pytest.raises(FetchError):
            fetcher(handler).fetch(ZENN)

    def test_connection_error_becomes_fetch_error(self) -> None:
        """接続エラーは fetcherror"""

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        with pytest.raises(FetchError):
            fetcher(handler).fetch(ZENN)

    @pytest.mark.parametrize(
        "body", [b"<html><body>not a feed</body></html>", b"\x00\x01 not xml", b""]
    )
    def test_unparseable_response_becomes_fetch_error(self, body: bytes) -> None:
        """解析できない応答は fetcherror"""
        with pytest.raises(FetchError):
            fetcher(serve(body)).fetch(ZENN)

    def test_oversized_response_becomes_fetch_error(self) -> None:
        """サイズ上限を超えたら fetcherror"""
        with pytest.raises(FetchError):
            fetcher(serve(fixture("zenn.xml")), max_bytes=100).fetch(ZENN)

    def test_error_message_has_no_url(self) -> None:
        """エラーメッセージに url を含めない"""

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError(f"failed {request.url}", request=request)

        with pytest.raises(FetchError) as info:
            fetcher(handler).fetch(ZENN)
        assert "example.test" not in str(info.value)
        assert info.value.__cause__ is None or "example.test" not in str(info.value)


class TestClient:
    def test_client_has_generic_user_agent_and_timeout(self) -> None:
        """user agent は汎用の名前でタイムアウトが付く"""
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, content=fixture("zenn.xml"))

        fetcher(handler).fetch(ZENN)
        user_agent = seen[0].headers["user-agent"]
        assert user_agent.startswith("newscast/")
        assert "@" not in user_agent

        client = build_client()
        assert client.timeout.read is not None
        client.close()
