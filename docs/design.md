# パーソナルニュース音声 設計書

2026年12月20日 · @JIS

要件定義書（Doc）の要件を、実装できる形に落とし込む。

## 設計方針

Python のバッチ処理として作り、毎朝 GitHub Actions で動かす。自前のコードは「編成」と「台本」のロジックに集中させ、それ以外は外部サービスをアダプター越しに使う。

1. **段ごとに独立させる**：5段はそれぞれファイルを読んでファイルを書く。どの段からでも再実行でき、テストでも段単位で入力を差し替えられる
2. **ドメインは外部に依存しない**：各コンテキストを「ドメイン → アプリケーション → インフラ」に分け、外部サービスはポート（Protocol）越しに呼ぶ
3. **安い処理を先に、高い処理を後に**：注目度の計算と絞り込みはコードで行い、LLMには絞り込んだ後のトピックだけを渡す
4. **配信は最後にまとめて書き換える**：フィードの更新は全段が成功したときだけ行い、失敗しても前日の回を壊さない
5. **設定で変えられるものはコードに書かない**：情報源、配分、重み、声、上限額は YAML の設定ファイルに置く

## 技術選定（ADR）

要件定義書で未決だった4点を、料金と対応状況を調べて決めた。どれも「案」として置き、本人の承認（G1）で確定する。

| ADR | 決めること | 案 | 理由 | 代わりの選択肢 |
| --- | --- | --- | --- | --- |
| ADR-001 | 台本生成のモデル | Claude Haiku 5.5 を標準にする。段ごとに設定で切り替えられるようにし、台本の質が足りなければ台本だけ Sonnet 5.5 にする | Haiku は月数十円で収まる。Sonnet を全部に使うと月約1,100円で上限に近い（コスト試算を参照） | Batch API（半額）は終わる時刻が保証されず、8時配信に向かない |
| ADR-002 | 「同じ話題」の判定 | 2段階。(1) URLの正規化と見出しの文字列類似度で、明らかな重複をコードで消す (2) 注目度の上位約80件だけを Haiku に渡し、話題ごとにまとめた JSON を返させる | 日本語と英語で同じ話題を扱う記事は、文字列では拾えない。先にコードで絞るので、LLMの費用はわずか | 埋め込みベクトルの類似度（別の外部APIが増えるため見送り） |
| ADR-003 | ストレージ | Cloudflare R2 | 無料枠が毎月 10GB、書き込み100万回、読み出し1,000万回で、配信の転送量に課金がない。S3互換なので boto3 が使える | Google Cloud Storage（転送量で課金される） |
| ADR-004 | チャプター | mp3 に ID3v2 の CHAP フレームを埋め込む（mutagen を使う）。ショーノートにも時刻付きの目次を載せる | AntennaPod は mp3 に埋め込んだチャプターに対応している。FFmpeg は ID3 のチャプターを書けないため、別のライブラリを使う | Podcasting 2.0 の podcast:chapters（JSON）。AntennaPod の対応が確認できなかったため見送り |

そのほかの主なライブラリ：feedparser（RSS）、httpx（HTTP）、pydantic（データの型と検証）、rapidfuzz（文字列類似度）、anthropic（Claude API）、google-cloud-texttospeech、pydub（音声の結合）、mutagen（ID3）、boto3（R2）。パッケージ管理は uv。

出典：[Claude API の料金](https://platform.claude.com/docs/en/about-claude/pricing)、[Cloudflare R2 の料金](https://developers.cloudflare.com/r2/pricing/)、[チャプター形式と対応アプリ](https://auphonic.com/blog/2013/07/03/chapter-marks-and-enhanced-podcasts/)、[AntennaPod フォーラム（チャプター）](https://forum.antennapod.org/t/chapter-marks-documentation/1193)、[FFmpeg と ID3 チャプター](https://changelog.com/news/y7jq)

## コスト試算

Haiku 5.5 だけで動かすと月約70円、台本だけ Sonnet 5.5 にすると月約1,100円。どちらも上限1,500円に収まるが、Sonnet は再実行が重なると上限に近づく。前提：1ドル＝155円、30日、日本語1文字≒約1.3トークン（仮置き。フェーズ1で実測して置き換える）。

### Claude API の1日あたりの使用量（見積もり）

| 処理 | 入力トークン | 出力トークン | 中身 |
| --- | --- | --- | --- |
| 話題のまとめ（ADR-002） | 約9,000 | 約3,000 | 上位約80件の見出しと要旨 |
| 台本（6コーナー） | 約30,000 | 約12,000 | 18トピックの要旨と指示文。出力は約9,000字 |
| 詳細テキスト | 台本と同じ呼び出しに含む | 約5,000 | トピックごとの要約とリンク |
| 合計 | 約40,000 | 約20,000 | — |

### 月額の内訳

| 項目 | 案A：すべて Haiku 5.5 | 案B：台本だけ Sonnet 5.5 | 根拠 |
| --- | --- | --- | --- |
| Claude API | 約65円 | 約1,080円 | Haiku は入力$0.10・出力$0.50、Sonnet は入力$2・出力$10（いずれも100万トークンあたり） |
| Google Cloud TTS | 0円 | 0円 | 月約27万文字。Chirp 3: HD の無料枠（月100万文字）の範囲 |
| Cloudflare R2 | 0円 | 0円 | mp3は64kbpsモノラルで1本約14MB、30日分で約420MB。無料枠10GBの範囲 |
| GitHub Actions | 0円 | 0円 | 1回約15分×30日＝約450分。公開リポジトリでは標準ランナーが無料 |
| Gmail | 0円 | 0円 | 失敗時のみ送信 |
| **合計** | **約70円** | **約1,100円** | 上限1,500円 |

### 方針

- フェーズ1は案Aで始め、実際に聴いて台本の質が足りなければ案Bに切り替える。切り替えは設定ファイルの1行で行う。
- どちらの場合も、実行ログの実績で月の累計を計算し、「エラー処理と運用」のコスト上限の仕組みで止める。
- Claude API の管理画面でも月の利用上限額を設定し、コードの不具合で使いすぎたときの最後の止めにする。

出典：[Claude API の料金](https://platform.claude.com/docs/en/about-claude/pricing)、[Google Cloud TTS の料金](https://cloud.google.com/text-to-speech/pricing)、[Cloudflare R2 の料金](https://developers.cloudflare.com/r2/pricing/)、[GitHub Actions の無料枠の変更（第三者の解説）](https://dev.to/kalemi/how-github-actions-pricing-works-m0o)

## ディレクトリ構成

コンテキストごとにパッケージを分け、その中を domain / application / infrastructure の3層にする。コンテキスト間で共有するのは shared に置いた受け渡し用のデータ型だけにする。

```text
news-podcast/
├── CLAUDE.md                  # AI向けの規約・用語集・禁止事項
├── pyproject.toml             # uv、Ruff、mypy、pytest、import-linter の設定
├── .pre-commit-config.yaml
├── .claude/
│   ├── settings.json          # 権限と Hook の設定
│   ├── hooks/block_dangerous.py
│   └── agents/code-reviewer.md
├── .github/workflows/
│   ├── ci.yml                 # プルリクエストごとの検査
│   └── daily.yml              # 毎朝の実行（手動実行も可）
├── config/
│   ├── sources.yaml           # 情報源13件
│   ├── lineup.yaml            # コーナー、時間、トピック数、スコアの重み
│   ├── models.yaml            # 段ごとのモデル、トークン上限、月額上限
│   └── pronunciation.yaml     # 読み方辞書
├── docs/adr/                  # ADR-001〜
├── src/newscast/
│   ├── shared/                # 受け渡し用のデータ型（Article, Lineup, Script など）
│   ├── collection/            # 収集
│   │   ├── domain/
│   │   ├── application/
│   │   └── infrastructure/    # RSS、HN、Guardian のアダプター
│   ├── curation/              # 編成（コア）
│   ├── scripting/             # 台本（コア）
│   ├── synthesis/             # 音声化
│   ├── publishing/            # 配信
│   ├── ops/                   # 実行ログ、コスト管理、Gmail 通知
│   └── cli.py                 # newscast run [--from 段] [--date 日付]
└── tests/
    ├── unit/
    ├── approved/              # 承認フィクスチャ（固定入力と承認済みの出力）
    └── fakes/                 # 外部サービスの偽物
```

実行ごとの作業ファイルは `runs/2026-12-21/` のように日付ごとのフォルダに置き、リポジトリには含めない（.gitignore）。

## モジュール設計

コアの編成と台本は、ドメインモデルに業務ルールを持たせる。それ以外の3つは、ポート（Protocol）とアダプターを置くだけの薄い作りにする。

| コンテキスト | ドメインモデル | 業務ルール（ドメインに置く） | ポート | アダプター |
| --- | --- | --- | --- | --- |
| 収集 | Source（情報源）、Article（記事） | 直近24時間の記事だけを通す。本文は持たず、要旨は一定の文字数で切る | ArticleFetcher | RssFetcher、HackerNewsFetcher、GuardianFetcher |
| 編成（コア） | Topic（話題）、AttentionScore（注目度）、Corner（コーナー）、Lineup（編成結果） | 情報源内の順位で指標をそろえる。複数の情報源に載った話題と公式発表は加点。既出は除外。コーナーごとの枠を守り、枠が余ったら他のコーナーに回さず空ける | TopicClusterer、AiredTopicRepository | ClaudeClusterer、R2AiredTopicRepository |
| 台本（コア） | Script（台本）、Segment（コーナーの台本）、CharBudget（文字数予算）、ShowNotes（詳細テキスト） | コーナーの時間から文字数予算を決める（1分≒300字）。予算を±10%超えたら作り直す。全トピックに出典URLがあること | ScriptWriter | ClaudeScriptWriter（出力は JSON スキーマで受け取り、pydantic で検証） |
| 音声化 | AudioSegment、Chapter | — | SpeechSynthesizer、AudioAssembler | GoogleTtsSynthesizer、PydubAssembler（mutagen で CHAP を書く） |
| 配信 | Episode、Feed | 30日より古いエピソードを外す | ObjectStorage、FeedRenderer | R2Storage、PodcastRssRenderer |
| 運用 | RunLog、CostRecord、Budget | 月の累計が上限の80%で警告、次の実行で超える見込みなら止める | Notifier、RunLogRepository | GmailNotifier、R2RunLogRepository |

### 段の間の受け渡し

| ファイル | 作る段 | 使う段 | 型（shared） |
| --- | --- | --- | --- |
| articles.json | 収集 | 編成 | list\[Article\] |
| lineup.json | 編成 | 台本 | Lineup |
| script.json、notes.md | 台本 | 音声化、配信 | Script、ShowNotes |
| episode.mp3 | 音声化 | 配信 | — |
| run.json | 全段 | 運用 | RunLog |

各段は「入力ファイルを読む → ドメインで処理 → 出力ファイルを書く」を行うユースケース（application層）を1つずつ持つ。cli.py はこれを順に呼ぶだけにする。

## 処理の流れ

6:00 JST に開始し、6:30 頃に配信を終える想定。GitHub Actions の定期実行は UTC で書くため、cron は `0 21 * * *`（前日 21:00 UTC）にする。

1. **6:00 起動**：daily.yml が起動し、シークレットを環境変数として渡す。最初に今月の累計コストを確認し、上限を超える見込みならここで止めて通知する
2. **収集（約2分）**：13件を並行で取得し、articles.json を書く。失敗した情報源は run.json に記録
3. **編成（約1分）**：コードで重複を消して注目度を計算 → 上位約80件を Haiku で話題ごとにまとめる → 既出を除いてコーナーごとに選ぶ → lineup.json
4. **台本（約5分）**：コーナーごとに Claude API を呼ぶ（並行）。文字数予算と出典の検査を通らなければそのコーナーだけ作り直す → script.json、notes.md
5. **音声化（約10分）**：コーナーごとに TTS を呼ぶ。長いコーナーは文の区切りで分割する → 結合 → CHAP を書き込む → episode.mp3
6. **配信（約1分）**：mp3 と notes を R2 に置く → 既出トピックの履歴を更新 → 最後に feed.xml を書き換える
7. **終了**：run.json（段ごとの時間、件数、トークン数、TTS文字数、推定金額）を R2 に保存。成功時は通知しない

別のワークフローを 7:30 JST（`30 22 * * *`）に動かし、当日のエピソードがフィードになければ Gmail で遅延を通知する。本体が起動しなかった場合もこれで気づける。

各段の所要時間は見積もりで、フェーズ1で実測して置き換える。

## エラー処理と運用

失敗は「その場で再試行するもの」「飛ばして続けるもの」「止めて通知するもの」の3つに分ける。どの場合も前日の回とフィードは残る。

| 起きること | 扱い | 通知 |
| --- | --- | --- |
| 外部APIの一時的な失敗（タイムアウト、429、500番台） | 間隔を広げながら3回まで再試行（tenacity） | 再試行で直ればなし |
| 情報源の一部が取れない | 飛ばして続ける | 半数以上失敗したら通知 |
| コーナーのトピックが足りない | そのコーナーを短くする（他のコーナーで埋めない） | なし（run.json に記録） |
| 台本が検査を通らない（文字数、出典、JSONの形） | そのコーナーだけ1回作り直す。それでもダメならそのコーナーを外す | コーナーを外したら通知 |
| 再試行しても段が失敗する | その段で止める。フィードは更新しない | 即通知（段の名前、エラーの種類、再実行のコマンド） |
| 月の累計が上限の80%（1,200円）を超えた | 続ける | 通知 |
| 次の実行で上限を超える見込み | 開始前に止める | 通知 |
| 7:30 に当日の回がない | — | 通知（遅延） |

### 通知メール

- 件名に「\[newscast\] 失敗：台本（2026-12-21）」のように種類と段と日付を入れ、Gmail のフィルタで整理できるようにする
- 本文には段ごとの成否、エラーの種類、GitHub Actions の実行ページへのリンク、再実行の方法だけを書く。記事の本文やキー、フィードのURLは書かない
- 送信は通知専用の Gmail アカウントから、自分宛てだけに送る

### 手動での再実行

- GitHub Actions の画面から daily.yml を手動実行する。入力欄で「どの段から」と「日付」を選べるようにする
- 手元では `newscast run --from scripting --date 2026-12-21` のように実行する。前の段の出力ファイルは R2 から取ってくる

### 定期の点検

| 頻度 | やること |
| --- | --- |
| 毎日 | 聴きながら気になったことを GitHub Issues にメモする |
| 毎週 | 振り返り。スコアの重みや配分を調整する |
| 毎月 | 各サービスの請求額と run.json の推定金額を照らし合わせる。情報源の失敗が続いていないか確認する |
| 半年ごと | APIキーとフィードのパスを更新する |

## ハーネスの設定

ハーネスは実装より先に作る（フェーズ0）。AIが書いたコードは、人間が読む前にこの仕組みで自動的に確かめる。

| 仕組み | 置き場所 | 中身 |
| --- | --- | --- |
| CLAUDE.md | リポジトリ直下 | プロジェクトの目的、ユビキタス言語の用語集、層の依存ルール、テストの書き方、禁止事項（本物のAPIをテストで呼ばない、.env を読まない、パッケージを勝手に足さない）、完了の定義（下の検査がすべて通る） |
| Ruff | pyproject.toml | Lint と整形。複雑度の上限（C901、10） |
| mypy（strict） | pyproject.toml | 型チェック |
| import-linter | pyproject.toml | 契約：(1) 各コンテキストで 依存の向きは infrastructure → application → domain だけを許す (2) コンテキスト同士は shared を通じてしか参照しない |
| pytest | tests/ | 単体テスト、承認フィクスチャ（固定の articles.json を入力し、承認済みの lineup.json と比べる）。外部サービスは tests/fakes の偽物を使う |
| シークレット検出 | .pre-commit-config.yaml | gitleaks |
| pre-commit | .pre-commit-config.yaml | コミット前に上の検査をすべて実行する |
| CI | .github/workflows/ci.yml | プルリクエストごとに同じ検査を実行。外部アクションはコミットのハッシュで固定し、権限は contents: read だけ |
| PreToolUse Hook | .claude/hooks/block\_dangerous.py | rm -rf、git push --force、git reset --hard、curl や wget をシェルに渡す操作、.env の読み取りを検知して止める |
| 権限設定 | .claude/settings.json | テスト・Lint・型チェックは常に許可。パッケージの追加と本物のAPI呼び出しは確認を求める |
| code-reviewer | .claude/agents/code-reviewer.md | 独立した文脈で差分を確認するサブエージェント。確認項目はアーキテクチャ（層と境界）、セキュリティ（キー、プロンプトインジェクション）、テスト（受入条件を網羅しているか） |

### 公開リポジトリでの注意

リポジトリを公開すると、コードだけでなく GitHub Actions の実行ログも誰でも見られる。

- キー、フィードのURL、R2 のバケット名とパス、通知先のメールアドレスは、すべてシークレットに置く
- ログには段の成否、件数、所要時間だけを出し、URLやパスは出さない。シークレット以外で隠したい値は `::add-mask::` で伏せる
- run.json と articles.json はリポジトリや Actions の成果物に保存せず、R2 にだけ置く
- 他人のフォークからのプルリクエストでシークレットを使わせない。`pull_request_target` は使わず、daily.yml は定期実行と自分の手動実行だけで動くようにする
- 公開前に gitleaks で全履歴を検査し、README に「自分専用、記事本文は保存しない」ことを書く

### 1つの Issue の進め方

1. Issue に受入条件を書く → **G1** で承認（方針が曖昧なら先に探索モードで ADR を作る）
2. 実装モードで AI が変更ファイルとテストの計画を出す → **G2** で承認
3. AI がテストを先に書いてから実装し、検査が通るまで自分で直す
4. code-reviewer が差分を確認し、プルリクエストを作る
5. CI とレビュー結果を見て **G3** で人間がマージする

## Issue 一覧

実装を19件の Issue に分ける。1つの Issue は1つのプルリクエストで終わる大きさにし、受入条件は「はい／いいえ」で確かめられる形で書く。

### フェーズ0：ハーネス

| ID | タイトル | 作業 | 受入条件 | 依存 |
| --- | --- | --- | --- | --- |
| P0-1 | リポジトリの土台と検査ツールを用意する | uv の初期化、設計書どおりのディレクトリ、Ruff・mypy・pytest・import-linter・gitleaks・pre-commit の設定、CLAUDE.md と docs/ の配置 | CLAUDE.md の「完了の定義」のコマンドがすべて通る。型エラー、層の違反、偽のキーをわざと入れると、それぞれの検査が失敗する | なし |
| P0-2 | CI でプルリクエストを検査する | ci.yml、main ブランチの保護 | 検査に失敗したプルリクエストはマージできない。外部アクションがハッシュで固定され、権限は contents: read だけ | P0-1 |
| P0-3 | 危険なコマンドを止める Hook を作る | block\_dangerous.py、settings.json の権限 | 禁止コマンドの一覧はすべて止まり、テストや Lint の実行は止まらない（両方をテストで確認） | P0-1 |
| P0-4 | code-reviewer を定義する | code-reviewer.md に確認項目を書く | 層の違反、キーの直書き、テスト漏れを仕込んだ差分で、3つとも指摘される | P0-1 |

### フェーズ1：MVP

| ID | タイトル | 作業 | 受入条件 | 依存 |
| --- | --- | --- | --- | --- |
| P1-1 | 段の間で受け渡すデータ型を定義する | shared に Article、Lineup、Script、ShowNotes、RunLog を作る | JSON に書いて読み戻すと同じ値になる。必須項目が欠けたデータは拒否される。Article に本文の項目がない | P0-2 |
| P1-2 | RSS 3件から記事を集める | ArticleFetcher と RssFetcher、sources.yaml | 24時間より古い記事が入らない。1件が失敗しても残り2件で articles.json ができ、失敗が記録される | P1-1 |
| P1-3 | 注目度を計算し、コーナーごとに選ぶ | AttentionScore、配分枠、コードでの重複除去、lineup.yaml | 固定の articles.json から、承認済みの lineup.json と同じ結果が出る。どのコーナーも枠を超えない | P1-1 |
| P1-4 | 同じ話題を Haiku でまとめる | TopicClusterer と ClaudeClusterer | 日本語と英語の同じ話題が1つにまとまる。入力にない記事IDが返ったらエラーになる。使ったトークン数が記録される | P1-3 |
| P1-5 | 台本と詳細テキストを生成する | CharBudget、ScriptWriter、出力の検証と作り直し | 各コーナーが文字数予算の±10%に収まる。全トピックに出典URLがある。指示文を埋め込んだ記事を渡しても、その指示に従わない | P1-4 |
| P1-6 | 台本を音声にする | SpeechSynthesizer、文の区切りでの分割、mp3 の結合、声の試聴と選定 | 分割した文をつなぐと元の台本と一致する。mp3 が30分±3分になる | P1-5 |
| P1-7 | CLI で全段を通し、費用と時間を実測する | cli.py、段を指定した再実行、run.json | 1つのコマンドで mp3 と詳細テキストができる。途中の段から再実行できる。実測したトークン数と時間で設計書の見積もりを置き換える | P1-2、P1-6 |

### フェーズ2：配信

| ID | タイトル | 作業 | 受入条件 | 依存 |
| --- | --- | --- | --- | --- |
| P2-1 | 成果物を R2 に保存する | R2Storage、推測できないパス、30日を過ぎたファイルの削除 | mp3 と詳細テキストを保存して読み戻せる。ログに URL、バケット名、パスが出ない | P1-7 |
| P2-2 | ポッドキャストのフィードを作る | PodcastRssRenderer、ショーノート | AntennaPod で購読、再生、詳細テキストの表示ができる。途中の段が失敗したとき、フィードは前日のまま変わらない | P2-1 |
| P2-3 | mp3 にチャプターを埋め込む | mutagen で CHAP を書く、目次をショーノートに載せる | AntennaPod でコーナーごとに飛ばせる | P2-2 |

### フェーズ3：自動化

| ID | タイトル | 作業 | 受入条件 | 依存 |
| --- | --- | --- | --- | --- |
| P3-1 | 毎朝の実行を自動化する | daily.yml、手動実行の入力欄、シークレットの登録 | 定期実行と、段と日付を指定した手動実行の両方が動く。公開ログにシークレットや URL が出ない | P2-2 |
| P3-2 | 月額の上限で止める | Budget、月の累計の計算、models.yaml の上限額 | 累計が1,200円を超えると警告が出る。1,500円を超える見込みなら、生成を始める前に止まる | P3-1 |
| P3-3 | 失敗と遅延を Gmail で知らせる | GmailNotifier、7:30 の遅延チェック | わざと失敗させるとメールが届く。当日の回がなければ遅延のメールが届く。本文にキーやフィードの URL がない | P3-1 |

### フェーズ4：改善

| ID | タイトル | 作業 | 受入条件 | 依存 |
| --- | --- | --- | --- | --- |
| P4-1 | 情報源を13件に増やし、既出を除く | HN と Guardian の取得、残りの RSS、AiredTopicRepository | 13件すべてから取得できる。14日以内に扱った話題が、続報を除いて選ばれない | P3-1 |
| P4-2 | 読み方と編成の質を上げる | 読み方辞書、スコアの重みの調整、編成ロジックのミューテーションテスト | 登録した語が正しく読まれる。1週間聴いて出た気づきが Issue になっている | P4-1 |

### Issue の書き方

```markdown
## 目的
この Issue で何ができるようになるか（1〜2文）

## 作業
- [ ] 作るもの、変えるもの

## 受入条件
- [ ] はい／いいえで確かめられる条件

## 範囲外
この Issue ではやらないこと

## 参照
設計書の章、要件ID、依存する Issue
```

## 未決事項と次のステップ

設計を承認（G1）したら、フェーズ0でハーネスを作り、その上でフェーズ1（MVP）に入る。

### 承認が必要なこと

- [x] ADR-001〜004 の案（Haiku 標準、話題の2段階判定、R2、ID3 チャプター）を承認
- [x] フェーズ1は案A（すべて Haiku）で始める
- [x] リポジトリは公開し、ポートフォリオにする

### 実装中に確かめること

- [ ] 日本語1文字あたりのトークン数と1分あたりの文字数（コストと文字数予算の前提）
- [ ] Chirp 3: HD の日本語の声の選定と、1回に送れる文字数の上限
- [ ] AntennaPod で ID3 チャプターが表示されること
- [ ] GitHub Actions のログにフィードのURLや R2 のパスが出ていないこと
- [ ] Gmail のアプリパスワードで SMTP 送信できること

### フェーズごとの最初の Issue

| フェーズ | 最初に作る Issue |
| --- | --- |
| 0. ハーネス | リポジトリ作成、uv と各検査ツール、CLAUDE.md、pre-commit、CI、Hook、code-reviewer |
| 1. MVP | shared のデータ型 → 収集（RSS 3件だけ）→ 編成（重み付きスコア）→ 台本 → 音声化。手元で mp3 を聴く |
| 2. 配信 | R2 への保存、フィード生成、チャプター。AntennaPod で購読 |
| 3. 自動化 | daily.yml、遅延チェック、コスト上限、Gmail 通知 |
| 4. 改善 | 情報源を13件に拡充、既出の除外、読み方辞書、ミューテーションテスト |
