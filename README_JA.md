# katsuo 🐟

[![Tests](https://github.com/aakashkavuru101/Katsuo/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/aakashkavuru101/Katsuo/actions/workflows/test.yml)
![Live E2E](https://img.shields.io/badge/live%20E2E-Claude%20Code%20%2B%20Codex%20passed-2ea44f)
![Version](https://img.shields.io/badge/version-0.3.0-2563eb)
![License](https://img.shields.io/badge/license-MIT-2ea44f)
[![Release](https://img.shields.io/github/v/release/aakashkavuru101/Katsuo)](https://github.com/aakashkavuru101/Katsuo/releases)
![Claude Code](https://img.shields.io/badge/Claude%20Code-plugin-d97757)
![Codex](https://img.shields.io/badge/Codex-plugin-111827)

[English](README.md) | **日本語**

好奇心旺盛な、あなたのAI開発パートナー。
かつお節の出汁のように、ひとつの素材から豊かな価値を引き出します。

```text
/katsuo メールによるパスワードリセットを追加
```

仕様策定 → テスト駆動開発 → 独立レビュー → Pull Request。そして次回のために学びます。これだけです。

## Katsuoの考え方

Katsuoは好奇心旺盛な魚です。行動する前に必要な情報を集め、あなたの代わりではなく、あなたと一緒に判断します。判断にあなたの意思が必要なときは質問します。あなたが迷っているときは選択肢を調べ、難しい言葉を使わずにおすすめを説明します。

あなたとKatsuoはチームです。プライバシーとセキュリティを最優先にします。変更が小さいか大きいかを一緒に判断し、全体を一度に完成させようとせず、役に立つ機能を一つずつ完成させます。すべての変更を分かりやすい手順で進め、プロジェクトに合わせて調整し、きちんと動く最小限の形に保ちます。専門知識がなくても、誰でも簡単に使えることを大切にしています。学んだことを覚えているので、使うたびに少しずつうまくなります。

## 原則

- **好奇心:** 判断する前にプロジェクトを確認し、根拠を集めます。
- **一緒に判断:** 結果やリスクが変わる判断には、あなたの意思を反映します。
- **分かりやすく:** 初めての内容も、やさしい言葉で説明します。
- **プライバシーとセキュリティ:** データ、秘密情報、アクセス権、ユーザーの主導権を標準で守ります。
- **明確な手順:** 仕様 → 実装 → レビュー → PRの流れで進めます。
- **適切な規模:** 変更が小さいか大きいか、その理由と最初に取り組む範囲を説明し、あなたと合意します。
- **機能単位:** 一つの役に立つ機能を完成させてから、次へ進みます。
- **最小限で高機能:** 必要なことを満たす、最も小さな解決策を作ります。
- **高い適応力:** プロジェクトのツール、環境、ユーザーの経験に合わせます。
- **毎日うまくなる:** プロジェクトごとの教訓や判断を記憶し、次の作業に活かします。

## できること

| ステップ | Katsuoがすること | あなたが決めること |
|---|---|---|
| 規模確認 | 変更が小さいか大きいかを判断し、最小の役に立つ機能を提案 | 取り組む範囲に合意 |
| 初期設定（初回のみ） | プロジェクトを理解し、いくつか質問して、適切なガードレールを設定 | 方針を確認 |
| 仕様 | 受け入れ条件とタスクの関係を作成 | 計画を承認 |
| 実装 | タスクごとにRed → Green → Refactor。試行は最大3回 | タスク単位または機能単位で承認 |
| レビュー | 新しい読み取り専用レビュアーが仕様、テスト、セキュリティ、シンプルさを確認 | 残った問題への対応を判断 |
| PR | 機能ブランチをpushし、Pull Requestを作成 | マージを判断 |
| 学習 | 変更後に振り返り、プロジェクトの記憶へ教訓を記録して、次の作業を賢くする | 何を覚えるか |

フックによるハードガード（指示ではなく、実際にブロックします）:

- `main`/`master`へのpush、force-push、`gh pr merge`の禁止。
- 秘密情報（鍵やトークン）を含むコミット・pushの禁止。
- `docs/specs/<slug>.md`のない`feat/<slug>`ブランチのpushの禁止。

エージェントはこれらを実行できません。フックがブロックします。あなた自身は実行できます。

## PR の受け入れ条件とテスト結果

PR で仕様書を追加・変更すると、GitHub Actions の実行サマリーに受け入れ条件ごとのテスト結果と、テスト対象のコミットが表示されます。テストが失敗した場合や 1 件も実行されなかった場合は CI が失敗します。根拠が不足している受け入れ条件は、確認が必要な項目として表示されます。

PR レポートの冒頭に、Katsuo の推奨判断が表示されます。**Would proceed** は、作業ツリーに未コミットの変更がなく、テストスイートと条件に紐づくテストがすべて通過し、追加の確認が必要な変更もない場合に表示されます。**Needs author action** は、失敗したテストがあるか、テストが 1 件も実行されなかった場合に表示されます。**Needs your decision** では、根拠が不足している条件や、CI・Git フック・根拠集計の処理に対する変更、仕様書やテストファイルの削除など、確認が必要な箇所を示します。承認とマージはレビュアーが行います。

既存の仕様書を変更した場合は、Katsuo が変更前後のコミットに含まれる仕様書を比較します。残りのテストが通過していても、削除された受け入れ条件、テストとの紐づけ、レビュー時の確認事項を表示します。

既存の Python テストファイルを変更した場合、通過した `unittest` のテストメソッドで検出可能なアサーションが減っていれば、確認を求めます。

作成者の対応が必要なときは、失敗したテスト、紐づく受け入れ条件、ローカルで再実行するコマンドをレポートに表示します。失敗の詳細は CI のテストログで確認できます。

未コミットの変更がない作業ツリーで `python3 rerun_failures.py --report /tmp/katsuo-decision.json` を実行すると、CI と同じソースで失敗したテストを再現できます。Katsuo は Git ツリーを照合し、ローカルで対象テストを探します。[再現テストの仕様](docs/specs/reproduce-pr-test-failures.md)

機能ブランチで `--base main` を指定すると PR レポートを事前に確認できます。作業ツリーにある仕様書のテスト結果だけを確認する場合は `--spec` を指定します。

```bash
python3 quality.py --spec docs/specs/pr-acceptance-evidence.md
```

エージェントやスクリプトから利用する場合は `--json-report /tmp/katsuo-decision.json` を追加します。GitHub Actions では、テストが失敗した場合も PR の実行結果から `katsuo-decision` アーティファクトをダウンロードできます。[JSON の形式](docs/specs/pr-decision-json.md#report-format)を参照してください。

GitHub CLI でログインした状態で、作業リポジトリからオープン中の PR の判定を取得できます。

```bash
python3 pr_status.py 123
```

PR の先端、テスト用マージコミット、ベースコミット、ワークフローの実行回を照合してからレポートを返します。CI が実行中、レポートが古い、または取得できない場合は、理由を JSON で出力して異常終了します。

`--watch` を指定すると、CI が完了するか現在のレポートを取得できるまで待機し、最後に JSON を 1 件出力します。既定では 5 秒ごとに確認し、300 秒で打ち切ります。上限と間隔は `--timeout` と `--interval` で秒単位に指定できます。タイムアウト時は、最後に確認した状態と理由も出力します。

次の対応は最上位の `decision` で判断します。失敗またはキャンセルされた GitHub チェックがあれば、`blocking_checks` に表示して作成者に対応を求めます。実行中のチェックがあれば判断を保留します。成功またはスキップされたチェックは Katsuo の判定に影響しません。`report` には Katsuo のテスト結果が入り、最上位の `review_questions_markdown` には現時点で人の判断が必要な質問が入ります。

仕様書に `## テストの根拠` を追加し、`unittest` が表示するテスト ID を記入します。1 つの条件に複数のテストを対応づける場合は、同じ条件 ID を別々の行に記入します。

```markdown
## テストの根拠

- AC1: `test_pricing.PricingTest.test_rounds_down`
```

テスト結果からその条件を満たしていると判断できるかは、レビュアーが確認します。

人の判断が必要な条件には、`## レビュー時の確認事項` に条件ごとの質問を 1 つ記入します。紐づくテストがすべて通過しても、質問はレポートに表示されます。テストが失敗した場合は、まず作成者が対応します。

```markdown
## レビュー時の確認事項

- AC2: 返金にも購入時と同じ丸め方を適用しますか？
```

## リリース時のソース確認

信頼できる CI のレポートを使い、`python3 release_evidence.py --report /tmp/katsuo-decision.json --commit HEAD` でリリース対象のソースがテスト済みのソースと一致するか確認できます。[仕様](docs/specs/release-source-evidence.md)を参照してください。

`--artifact PATH` を追加すると成果物ファイルのダイジェストを記録できます。配信ジョブでは `--build-record PATH` を指定し、取得したファイルとリリースのコミットを信頼できるビルド記録と照合できます。[成果物の仕様](docs/specs/release-artifact-evidence.md)を参照してください。

Katsuo の GitHub ワークフローでは、リリース用のツールやワークフローを変更する PR でこの受け渡しを確認します。別のジョブがソースアーカイブとビルド記録をダウンロードし、PR の根拠と照合します。[CI の仕様](docs/specs/ci-release-handoff.md)を参照してください。

GitHub でマージしたあとは、認証済みの `gh` を使って `python3 release_evidence.py --merged-pr --commit HEAD` を実行できます。元の PR のテスト結果を取得し、マージ後のソースと照合します。[マージ後の仕様](docs/specs/merged-release-evidence.md)

## ローカルコードレビュー

承認済みの UTF-8 仕様書と Git の差分を照合する読み取り専用のレビュー機能です。日本語の仕様書を使えます。Python 3、Git、Ollama にインストール済みのモデルが必要です。Katsuo は MIT ライセンスです。モデルはそれぞれのライセンスに従って別途取得します。

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

レビュー対象のリポジトリで、`ollama list` に表示されるモデルを指定して実行します。例のモデルを使う場合は、事前に `ollama pull qwen3.5:9b` で取得してください。

```bash
python3 /path/to/Katsuo/review.py --spec docs/specs/feature.md --model qwen3.5:9b
```

既定ではステージ済みの変更を確認します。`--base main` を指定すると、`main` との分岐点から `HEAD` までの変更を確認します。仕様書と差分を送信する前に、ローカルの `/api/status` で Ollama のクラウド機能が無効になっていることを確認します。動作確認には Ollama 0.32.4 を使用しました。

`--context src/caller.py` で呼び出し元や補助コードをレビューに含められます。複数指定でき、JSON にした合計は 3,000 バイト以内です。補助ファイルは Git のインデックスまたはレビュー対象のコミットから読み込みます。指摘の位置は差分内の変更行に限られます。

`--auto-context` を指定すると、変更した Python ファイルから直接インポートされるローカルモジュールを Git から探します。コードの読み込みには Git を使い、モジュールは実行しません。容量に余裕がない場合は、明示的に指定したファイルが優先されます。

ローカルモデルの結果を PR の判断に含めるには、Ollama をローカルで起動し、未コミットの変更がないブランチで `python3 quality.py --base main --local-review-model qwen3.5:9b` を実行します。指摘がある場合やレビューが完了しない場合は、人の確認を求めます。テストが失敗した場合はモデルを呼ばず、作成者に対応を求めます。GitHub Actions では、ランナーに Ollama とモデルを用意したうえで、リポジトリ変数 `KATSUO_LOCAL_REVIEW_MODEL` を設定します。

レビューの精度を測るには、Git 履歴を含むチェックアウトで `python3 benchmark_review.py benchmarks/katsuo-history.json --model qwen3.5:9b` を実行します。最初の評価ケースには、Katsuo で実際に発生した不具合とその修正を使用しています。[評価方法](docs/specs/local-review-benchmark.md#historical-cases)を参照してください。

結果は、要件の引用、該当する変更行、モデルによる影響の説明を含む JSON です。指摘の妥当性は人が確認してください。大きな差分は Git のハンク単位で最大 12 回のローカルリクエストに分割します。各リクエストに仕様書全体を含め、JSON にした入力は UTF-8 で 12,000 バイト以内です。仕様書と 1 ハンクで上限を超える場合は、変更を小さく分けてください。日本語の仕様を使った動作確認には `python3 tests/e2e_local_review.py --model qwen3.5:9b` を実行してください。

## インストール

**Claude Code**

```bash
claude plugin marketplace add aakashkavuru101/katsuo && claude plugin install katsuo@katsuo
```

**Codex**

```bash
codex plugin marketplace add aakashkavuru101/katsuo && codex plugin add katsuo@katsuo
```

次にCodexで`/hooks`を開き、Katsuoのフックを信頼してください。

Claude Codeでは`/katsuo`、Codexでは`$katsuo`で実行します。

フックの実行には、`PATH`上の`python3`が必要です。Pull Requestの作成には`gh` CLIを推奨します。

**更新:** `claude plugin marketplace update katsuo` · **削除:** `claude plugin uninstall katsuo@katsuo` / `codex plugin remove katsuo`

## 動作証明

```bash
python3 tests/e2e_smoke.py
python3 tests/e2e_smoke.py --live
```

最初のコマンドは、パッケージの整合性とマニフェストから実際のフックまでの経路を証明します。Claude Codeがあればパッケージを検証し、CodexがあればKatsuoが有効かも確認します。`--live`は、認証済みの両方のホストからKatsuoを実行して応答を確認します。Claudeのツールは無効にし、Codexは読み取り専用サンドボックスで実行します。認証情報は各CLI内に留まり、テストには保存されません。

**2026-11-09 検証済み:** 33件のテストが合格（パッケージ整合性、Gitガード、フック接続）。

| 根拠 | 証明すること |
|---|---|
| CIテスト | パッケージの整合性、参照ファイル、ガードの動作、フックの接続 |
| Claude検証 | Claude Codeがプラグインを受け付けること |
| Codex検出 | CodexでKatsuoがインストール済み・有効であること |
| ライブスモーク | 合格: 両方のホストがKatsuoを読み込み実行できること |

テスト合格が証明するのは、確認した経路です。将来のすべてのモデル判断が常に同じになることまでは保証しません。

## ファイル構成

```text
skills/katsuo/SKILL.md  コマンドと作業プロセス
agents/reviewer.md      独立レビュアー（読み取り専用）
review.py               ローカルコードレビュー
hooks/guard_git.py      PR運用を守るGitガード
tests/e2e_smoke.py      決定的テストとライブ動作証明
CHANGELOG.md            変更履歴
LICENSE                 MIT
```

作者: Aakash
