# newscast（パーソナルニュース音声）

毎朝 8:00 JST までに、興味のある分野の注目ニュースを 30 分の日本語音声（ポッドキャスト）と詳細テキストにして届ける、**自分専用**のバッチシステム。

> **注意**: 個人利用が前提で、配信は非公開です。**記事の本文は保存・転載せず**、見出し・要旨・リンクと、自分で生成した台本・音声だけを扱います。

## 現在の状態

- フェーズ 0（ハーネス）完了：[Task #1](https://github.com/CaltDeepL/Newscast/issues/1)（2026-12-20）
- フェーズ 1（MVP）進行中：収集（RSS 3 件）完了：[Task #2](https://github.com/CaltDeepL/Newscast/issues/6)（2026-12-22）、編成（注目度の計算とコーナーごとの選定）完了：[Task #3](https://github.com/CaltDeepL/Newscast/issues/9)（2026-12-22）、段の間のデータ型（`Article`・`Lineup`・`Script`・`ShowNotes`・`RunLog`）完了：[Task #4](https://github.com/CaltDeepL/Newscast/issues/15)（2026-12-22）
- 次：同じ話題のまとめ（Haiku）。入力は `lineup.json`（`Lineup`）
- 動くもの：検査の仕組みと CI、収集、編成。`uv run newscast run --from collection --date YYYY-MM-DD` で、はてブ・Zenn・Publickey の直近 24 時間の記事を `runs/<日付>/articles.json` に書き、続けて `runs/<日付>/lineup.json` を書く。`--from curation` なら編成だけを実行する。台本以降と音声化はまだ

## ロードマップ

| フェーズ | 内容 | 完了の目安 | 状態 |
| --- | --- | --- | --- |
| 0. ハーネス | リポジトリ、uv と検査ツール、pre-commit、CI、Hook、code-reviewer | 検査がすべて通り、CI が動く | 完了 |
| 1. MVP | 収集（RSS 3 件）→ 編成 → 台本 → 音声化 | 手元で 30 分の mp3 を聴ける | 進行中（収集・編成まで完了） |
| 2. 配信 | R2 への保存、フィード生成、チャプター | Android アプリで購読して再生できる | 未着手 |
| 3. 自動化 | GitHub Actions で毎朝実行、失敗通知、コスト上限 | 1 週間、毎朝 8 時までに届く | 未着手 |
| 4. 改善 | 情報源を 13 件に拡充、既出の除外、読み方辞書 | 「毎日聴きたい」と思える品質 | 未着手 |

## しくみ

収集 → 編成 → 台本 → 音声化 → 配信の 5 段。各段はファイル（JSON・mp3）を読んでファイルを書き、単独で再実行できる。

- 言語・管理: Python 3.12、uv
- 外部サービス: Claude API、Google Cloud TTS（Chirp 3: HD）、Cloudflare R2、Gmail（SMTP）、GitHub Actions
- 設計: DDD（編成と台本をコアに）。各コンテキストを domain / application / infrastructure の 3 層に分け、依存の向きを import-linter で検査する

## 開発

1 つの Issue = 1 つの PR。AI が書いたコードは、人が読む前に次の検査で確かめる。

```bash
uv sync --locked
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest
uv run pre-commit run --all-files   # gitleaks が必要（brew install gitleaks）
```

進め方（承認ゲート G1〜G3）、禁止事項、用語集は [CLAUDE.md](CLAUDE.md) にある。

## ドキュメント

- [要求定義書](docs/requirements-request.md)：何をしたいか
- [要件定義書](docs/requirements-spec.md)：満たすべき条件
- [設計書](docs/design.md)：どう作るか、ADR、ディレクトリ構成
