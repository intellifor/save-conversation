# Save Conversation SKILL

[English](README.md) | [简体中文](README.zh-CN.md) | **日本語** | [한국어](README.ko.md)

> エージェントとのセッションをリポジトリに保存。会話は原文のまま、秘密情報は除去し、決定事項は文書に残します。

[![License: MIT](https://img.shields.io/badge/license-MIT-6e5aff?style=flat-square)](LICENSE)
[![Live Example](https://img.shields.io/badge/live_example-inspect_output-f59e0b?style=flat-square)](#実際の出力サンプル)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-compatible-16d3b4?style=flat-square)](https://agentskills.io)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab?style=flat-square)](#開発とテスト)
[![Dependencies: stdlib only](https://img.shields.io/badge/dependencies-stdlib_only-0a0a0c?style=flat-square)](#開発とテスト)
[![Claude Code](https://img.shields.io/badge/Claude_Code-native-d97757?style=flat-square)](#主な機能)
[![Codex](https://img.shields.io/badge/Codex-native-0a0a0c?style=flat-square)](#主な機能)
[![Antigravity](https://img.shields.io/badge/Antigravity-native-4285f4?style=flat-square)](#主な機能)
[![Follow @intellifor on X](https://img.shields.io/badge/follow-%40intellifor-0a0a0c?style=flat-square&logo=x)](https://x.com/intellifor)

<img src=".github/social-preview.png" alt="save-conversation が生成する 2 つの Markdown ファイルの例：秘密情報をマスクしてスクリプトが書き出した対話記録と、決定事項をまとめた要約ノート。" width="100%" />

<p align="center">
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md"><img src="https://img.shields.io/badge/%E5%AE%9F%E4%BE%8B%E3%82%92%E8%A6%8B%E3%82%8B_--_%E8%A6%81%E7%B4%84%E3%83%8E%E3%83%BC%E3%83%88-16d3b4?style=for-the-badge" alt="実例を見る：要約ノート" /></a>
  &nbsp;&nbsp;
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md"><img src="https://img.shields.io/badge/%E5%AE%9F%E4%BE%8B%E3%82%92%E8%A6%8B%E3%82%8B_--_%E3%82%B5%E3%83%8B%E3%82%BF%E3%82%A4%E3%82%BA%E6%B8%88%E3%81%BF%E5%AF%BE%E8%A9%B1%E8%A8%98%E9%8C%B2-6e5aff?style=for-the-badge" alt="実例を見る：サニタイズ済み対話記録" /></a>
</p>

Save Conversation SKILL は、AI コーディングエージェントとのセッションのうち画面に見える部分を取り込み、サニタイズして整理し、相互にリンクされた 2 つの Markdown ファイルを生成します。どちらも正式な文書ではなく参考資料という位置づけです。1 つは原文のまま決定的な書式で書き出される対話記録、もう 1 つは確定した決定事項、候補案、未解決のフォローアップをまとめた要約ノートです。これにより、試行錯誤の会話履歴を正式なプロジェクト文書からきちんと切り離しておけます。

対話記録はスクリプトが決定的に書き出し、2 層のサニタイズを通します。まず認証情報、鍵、ローカルパスを自動で除去し、続いてモデルが意味的な観点から該当箇所をレビューします。その過程でモデルがメッセージ本文を打ち直すことはありません。事前に専用フックを入れておく必要はなく、標準的なエージェント実行環境（Claude Code、Codex、Cursor、Windsurf、Cline、Gemini CLI、OpenCode、Antigravity など）にそのままインストールして、すぐに使えます。

オープンな [Agent Skills (agentskills.io)](https://agentskills.io) 仕様に準拠した、単体で完結するスキルリポジトリです。

> この文書は[英語版 README](README.md) の翻訳です。内容に相違がある場合は英語版を優先してください。

---

## 実際の出力サンプル

このリポジトリ自身の設計議論でも `save-conversation` を使って [`docs/notes/conversations/`](docs/notes/conversations/) に記録を保存しており、`export_dialogue.py --verify` によるバイト単位の検証を通過しています。

| 実際に生成されたファイル | 役割 | 確認できる内容 |
| :--- | :--- | :--- |
| **[2026-12-03-layer1-zero-config-redaction.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md)** | 要約ノート | `NON-AUTHORITATIVE` 表示、確定した設計判断、候補案の比較、見送った案、フォローアップ項目 |
| **[2026-12-03-layer1-zero-config-redaction-dialogue.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)** | サニタイズ済み対話記録 | `claude-code` のネイティブ抽出（`COMPLETE`）、`[REDACTED: local-path]` と `[REDACTED: credential]` の自動除去、制御行の除外、`Commentary` と `Final` の区別 |

書き出された対話記録の抜粋（[ファイル全体を開く](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)）：

```markdown
# Layer 1 Zero-Config Redaction Decision: Visible Dialogue Record

- Status: NON-AUTHORITATIVE
- Completeness: COMPLETE
- Tool: claude-code
- Date: 2026-12-03
- Summary Note: [2026-12-03-layer1-zero-config-redaction](2026-12-03-layer1-zero-config-redaction.md)
- Deterministic Filtering: embedded-control-lines: 1
- Redactions: 3
- Semantic Review: none

### User

... evaluate a design question: should we add a custom regex config flag to Layer 1
(for example loading org rules from [REDACTED: local-path] to catch internal ticket IDs
like ENG-4821 alongside secrets such as api_key=[REDACTED: credential], or keep Layer 1
strictly zero-config and handle context-dependent identifiers in Layer 2 ...
```

---

## 標準ディレクトリ構成

```text
save-conversation/
├── SKILL.md                      # ルートのスキル定義（agentskills.io の YAML frontmatter）
├── scripts/                      # 自己完結した決定的な Python スクリプト（標準ライブラリと git のみ）
│   ├── prepare_dialogue.py       # 複数ソースからの準備：自動検出 / ジャーナル / ステージ済みのターン
│   ├── export_dialogue.py        # SHA256 レビュー検証、Markdown 生成、256 KiB 分割、--verify
│   └── hooks/                    # 任意のリアルタイム取得用ヘルパー（通常の利用では不要）
│       ├── conversation_capture.py
│       └── transcript_archive.py
├── references/                   # 必要に応じて読み込むポリシー、CLI ガイド、テンプレート
├── assets/                       # 静的テンプレート（対象リポジトリの conversations README）
├── agents/                       # 任意のプラットフォーム UI メタデータ（openai.yaml）
├── tests/                        # 仕様契約テストとセキュリティ回帰テスト
└── LICENSE                       # MIT ライセンス — Copyright (c) 2026 Intellifor Lab
```

---

## 主な機能

1. **標準的な実行環境ならどこでもすぐに使える**
   - **ネイティブなトランスクリプト抽出（`transcript-captured`、フック不要）**：`prepare_dialogue.py --discover` は、作業中のリポジトリに対応する最新のローカルセッションログを自動で見つけて解析します。対象は `~/.claude/projects/`（Claude Code）、`~/.codex/sessions/`（Codex）、`~/.gemini/antigravity/brain/`（Antigravity。圧縮フィールドが切り詰められている場合は、検証済みの `transcript_full.jsonl` で補完します）です。内部の `thinking`、ツールの呼び出しと出力、システムのラッパーは、バージョン管理された許可リストによって厳密に除外されます。
   - **汎用のコンテキストステージングによるフォールバック（`context-staged`）**：ローカルディスクにトランスクリプトを残さない IDE やウェブの環境（Cursor、Windsurf、Cline など）では、画面に見えているターンを `--messages-file` で渡せます。まったく同じ決定的なフィルタリング、除去処理、意味的レビュー、バイト単位の検証を通り、`context-staged`（`PARTIAL`）と正直にラベル付けされます。
   - **任意のリアルタイム取得フック**：サンドボックスの分離が厳しいリポジトリでは、必要に応じて `scripts/hooks/conversation_capture.py` を組み込めます。
2. **対象リポジトリの設定を汚さない**
   - 既定では `<repo>/.save-conversation/` を非公開のステージングディレクトリとして使い、`.save-conversation/.gitignore` に `*` を自動で書き込みます（`pytest` や `ruff` と同じ、自分自身を無視するキャッシュ方式です）。`git status` や `git add .` にはまったく影響せず、対象プロジェクトのルートにある `.gitignore` を編集する必要もありません。リポジトリのルートに追加されうるファイルは、任意の `.save-conversation.json` だけです。これは、初回利用時の出力ディレクトリの質問に答えたときに書き込まれます。
3. **2 層のサニタイズと、バイト単位で厳密な読み取り専用の検証**
   - 第 1 層は、秘密情報の代入、Bearer トークン、秘密鍵ブロック、ローカルのホームパスを決定的に除去します。第 2 層は、モデルが作成した JSON のレビューマニフェストを、準備済みペイロードの SHA256 ダイジェストに結び付けます。マニフェストに含まれるのは 0 始まりの文字範囲 `[start, end)` だけで、メッセージ本文は複製しません。
   - `--verify` は、分割されたすべてのボリュームについて期待される出力バイト列を再計算し、`git diff --no-index --check` を実行します。ファイルや Git のインデックスは変更しません。

---

## 記録の保存先

既定では、記録は作業中のリポジトリ内の `docs/notes/conversations/` に書き込まれます。

```text
<your-repo>/
├── .save-conversation.json              # 任意。選んだ出力ディレクトリを保存します
└── docs/notes/conversations/            # 既定の出力ディレクトリ
    ├── README.md                        # 初回保存時に作成
    ├── YYYY-MM-DD-<topic>.md            # 整理された要約ノート
    └── YYYY-MM-DD-<topic>-dialogue.md   # 対話記録
```

あるリポジトリで初めてこのスキルを使うときに、別のディレクトリを選べます。エージェントが、既定のままにするか、リポジトリ相対のカスタムディレクトリを使うかを一度だけ尋ね、その答えを記憶します。あとから変更する方法は、[任意のリポジトリ設定](#任意のリポジトリ設定-save-conversationjson)を参照してください。

---

## インストールとプロジェクト間での再利用

このリポジトリは「単一スキル、ルートに `SKILL.md`」という標準に従っているため、専用のインストールスクリプトは不要です。いちばん手軽なのは、エージェントにインストールさせる方法です。**モード A**（マシン全体）と**モード B**（リポジトリ固定）を自由に組み合わせることもできます。

### クイックインストール：エージェントに頼む

リポジトリの URL をコーディングエージェントに送り、スキルのインストールを頼みます。

```text
このスキルをインストールしてください：https://github.com/intellifor/save-conversation
```

エージェントは英語版 README を読み、下記のモード A またはモード B でスキルをインストールします。希望があれば「グローバルに」または「このリポジトリに」と伝えてください。承認する前に、エージェントが提示するコマンドを確認してください。

### モード A：グローバルインストール（一度の管理で、どこでも使う）

標準の `skills` CLI を使って、ローカルの各エージェント環境にグローバルインストールします。

```bash
# GitHub からグローバルインストール（@tag でのバージョン固定に対応）
npx skills add intellifor/save-conversation -g

# または、セルフホストの Forgejo / Git URL からグローバルインストール
npx skills add ssh://git@<your-forgejo-host>/intellifor/save-conversation.git -g
```

または、ローカルにチェックアウトしたリポジトリを、標準のグローバルスキルディレクトリにシンボリックリンクします（リンク名は `save-conversation` のままにします）。

```bash
ln -s /path/to/save-conversation ~/.agents/skills/save-conversation
```

`~/.claude/skills/`、`~/.codex/skills/`、`~/.gemini/config/skills/` を読み込む環境では、同じリンクをそれらのディレクトリに置けます。

> リポジトリにプロジェクトスコープの `.agents/skills/save-conversation` もある場合、標準的な実行環境はワークスペース内のスキルを自動的に優先します。そのため、モード A とモード B は問題なく共存できます。

### モード B：リポジトリ固定のインストール（チームや CI のリポジトリ向け）

`skills` CLI で、作業中のリポジトリにインストールします。

```bash
npx skills add intellifor/save-conversation
```

または、標準の `git subtree` でリポジトリに取り込みます（Node.js に依存せず、`git clone` した直後から使えます）。

```bash
# リポジトリへの初回取り込み
git subtree add --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash

# アップストリームの更新を取得
git subtree pull --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash
```

---

## 任意のリポジトリ設定 (`.save-conversation.json`)

`output_dir` の設定も、既存の `docs/notes/conversations/` ディレクトリもないリポジトリで初めてスキルを実行すると、エージェントは既定のディレクトリを使うかカスタムディレクトリを使うかを尋ね、その答えを `.save-conversation.json` の `output_dir` として保存します。同じ質問が繰り返されることはありません。このファイルは、スキルがリポジトリのルートに追加する唯一のものです。コミットすればチームとこの選択を共有でき、無視すればローカルだけの設定になります。スキルのインストール自体はコードを一切実行しないため（`npx skills add`、シンボリックリンク、`git subtree` にはインストールフックがありません）、この質問はインストール時ではなく初回利用時に行われます。

設定を手動で指定または変更するには、シンボリックリンクではない `.save-conversation.json` ファイルをリポジトリのルートに置きます。

```json
{
  "output_dir": "docs/conversations",
  "require_captured_source": false
}
```

- `output_dir`：安全なリポジトリ相対の出力パス（シンボリックリンク、親ディレクトリへの移動、内部用のドットディレクトリは拒否されます）。
- `require_captured_source`：`true` にすると `context-staged` の入力を拒否し、`transcript-captured` のログまたは `--missing-source` だけを許可します。

---

## 開発とテスト

必要なのは Python 3.9+ の標準ライブラリと `git` CLI だけです。

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## ライセンス

[MIT ライセンス](LICENSE)のもとで公開されています。
Copyright (c) 2026 Intellifor Lab.
