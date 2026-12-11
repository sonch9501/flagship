FLAGSHIPの要求仕様に「非エンジニアでも導入・設定・運用できるユーザビリティ」と「先進的なCLIインターフェース」を追加する。

設計思想は、内部構造は高度に、操作は直感的にすること。技術力の高いユーザーには詳細な設定とCLIを提供し、非エンジニアには専門知識を要求しないGUIを提供する。

1. FLAGSHIPの製品構成

FLAGSHIP

Engineering Knowledge, Reimagined.
FLAGSHIP Liquid

直感的なGUI・Apple-first UI
FLAGSHIP CLI

高速操作・TUI・自動化
FLAGSHIP Core

共通REST API・認証・設定管理
Knowledge Engine

LLM Gateway

RAG Engine

OpenCode Bridge

Automation Hub

Security Core

PostgreSQL / pgvector / Storage
GUIとCLIは同じバックエンド・データベース・設定情報を使用する。別々のアプリケーションとしてデータを管理しない。

2. 非エンジニア向けUX設計

操作モードを3段階に分ける。ただし、どのモードでも同じデータと機能を利用できる設計とする。

モード

対象

操作方式

Essential

非エンジニア・初心者

推奨設定・ガイド付き操作

Professional

一般エンジニア

詳細設定・技術情報表示

Expert

上級エンジニア

API・CLI・高度なパラメーター制御

初期状態はEssentialとし、利用者が必要に応じて詳細設定を展開できるProgressive Disclosure方式を採用する。

AppleのHIGでも、操作の単純化、システム設定の尊重、不要な設定項目の削減が推奨されている。

Apple Developer Documentation+1
UI上の言葉遣い

技術用語

Essentialモードでの表示

RAG

保存した資料を使ってAIに質問

Embedding

AI検索用のデータ変換

LLM Provider

利用するAIサービス

API Key

AIサービスの接続キー

Endpoint

接続先アドレス

Temperature

回答の創造性

Context Window

AIが一度に理解できる情報量

Token Limit

AIの回答量

Reindex

検索データを作り直す

Fallback

接続できない場合の代替AI

Ingestion

資料の取り込み

Agent

作業を支援するAI

Backup

データのバックアップ

RBAC

利用者ごとのアクセス権限

Audit Log

操作履歴

HTTP 401

接続情報を確認してください

エラー画面では、原因・解決方法・再試行ボタンをセットで表示する。Expertモードでは元のエラーコードや技術的詳細も確認可能とする。

3. 初期セットアップウィザード

Docker、PostgreSQL、環境変数などを利用者が直接操作する必要のない導入体験を目指す。

Welcome to FLAGSHIP

初期セットアップ・画面設計サンプル
1/5
知識を、もっと自由に。

FLAGSHIPは、仕事のメモや資料を整理し、AIを活用して必要な情報を見つけるためのワークスペースです。
記録

検索

AI活用

戻る
続ける
4. FLAGSHIP Settings — 充実した統合設定画面

macOSのシステム設定を参考に、検索可能な設定センターを実装する。

設定機能はFLAGSHIPの主要コンポーネントとして扱い、開発終盤に付け足す設計は禁止する。

設定カテゴリ

カテゴリ

設定項目

一般

言語、タイムゾーン、起動時の画面

外観

Liquid Glass、テーマ、透明度、アクセントカラー

ディスプレイ

HDR、P3、描画品質、アニメーション

アクセシビリティ

文字サイズ、コントラスト、視覚効果の軽減

ワークスペース

保存先、カテゴリ、初期画面

エディター

Markdown、自動保存、フォント、行番号

検索

全文検索、検索範囲、検索結果数

AIサービス

APIキー、モデル、接続テスト

AIルーティング

性能・速度・料金・プライバシー優先

RAG

参照資料、Embedding、チャンク、Top-K

OpenCode

接続先、セッション、実行権限

エージェント

ツール権限、承認ポリシー

API・MCP

APIトークン、外部サービス接続

自動化

定期実行、トリガー、通知

データ管理

容量確認、インポート、エクスポート

バックアップ

実行頻度、保存期間、復元

セキュリティ

認証、アクセス制御、セッション

プライバシー

外部AI送信、テレメトリー

ネットワーク

プロキシ、タイムアウト、TLS

パフォーマンス

キャッシュ、描画負荷、同時処理

CLI

テーマ、出力形式、キーバインド

システム診断

DB、API、ストレージ、接続状況

アップデート

現在のバージョン、更新確認

FLAGSHIPについて

バージョン、ライセンス、ビルド情報

設定画面の操作イメージ

FLAGSHIP Settings

Preview

一般外観ディスプレイワークスペースAIサービス検索・RAGOpenCode自動化セキュリティデータ管理バックアップシステム診断
外観

FLAGSHIPの見た目をカスタマイズする。
ライト
ダーク
OLED Black
システムに合わせる
Liquid Glass風エフェクト
ナビゲーションに透明感と奥行きを加える。
ガラスの透明度

65%
滑らかなアニメーション
操作可能な設計サンプル。実システムの設定は変更されない。
設定画面の必須機能

設定項目の横断検索

各設定の分かりやすい説明

推奨値の表示

初期値へのリセット

接続テストとトラブル診断

設定変更の履歴

設定ファイルのインポート・エクスポート

機密情報のマスキング

危険な変更に対する確認ダイアログ

設定変更による影響の事前表示

GUIとCLI間の設定同期

5. FLAGSHIP CLI / TUI

通常のCLIに加え、OpenCodeやClaude Codeのような対話型ターミナルインターフェース（TUI）を制作する。

技術スタック

コンポーネント

採用技術

CLIフレームワーク

Typer

TUIフレームワーク

Textual

ターミナル描画

Rich

APIクライアント

HTTPX

設定管理

Pydantic Settings

ストリーミング

SSE

パッケージ管理

uv

配布

PyPI・Homebrew・実行ファイル

認証情報

OS Keychain等の安全な保管機構

Typerはコマンド引数・ヘルプ・補完機能、Textualは対話型画面、Richはターミナルの視覚表現を担当する構成とする。

Typer+1
TUIデザインコンセプト

flagship — zsh

● Core connected

v0.1.0

Knowledge

1,284

AI Providers

5

System

Healthy

WORKSPACE

01

Search Knowledge

02

AI Chat / RAG

Selected

03

OpenCode Agent

04

Import Documents

05

System Settings

06

Diagnostics

❯ Ask your knowledge base...

Claude / Hybrid RAG
Enter ↵
Ctrl+K Search
Ctrl+P Commands
? Help
TUIのデザイン案。表示数値はダミーデータ。
CLIコマンド体系

コマンド

機能

flagship

対話型TUIの起動

flagship setup

初期セットアップ

flagship login

ログイン

flagship status

システム稼働状況

flagship doctor

システム診断

flagship search

ナレッジ検索

flagship note add

メモ登録

flagship note list

メモ一覧

flagship chat

AIチャット

flagship ask

RAGによる質問

flagship model list

利用可能なAIモデル

flagship provider add

AIサービス追加

flagship provider test

接続テスト

flagship agent run

OpenCodeエージェント実行

flagship import

資料取り込み

flagship export

データエクスポート

flagship config

設定管理

flagship backup

バックアップ

flagship restore

データ復元

flagship update

更新確認・更新

使用例：

flagship search "AWS IAM エラー"
flagship ask "過去の証明書更新作業の手順を教えて"
flagship chat --provider anthropic
flagship doctor --json
flagship config set ui.theme titanium-dark
コマンド名は今回の設計案であり、まだ実装されていない。

6. Claude Codeに追加で渡すプロンプト・仕様書

前回のマスタープロンプトに以下を追記することで、既存要件を維持したまま開発スコープを拡張できる。

FLAGSHIP — UX, Settings & CLI Extension Specification

Version: 3.0

本仕様は既存のFLAGSHIP Master Development PromptおよびSystem Requirements Specificationを拡張する。

既存のRAG、LLM Gateway、OpenCode、MCP、Liquid Glass、HDR、高リフレッシュレート、Appleデバイス対応に関する要求事項は維持すること。

1. Product Philosophy

Advanced Inside. Effortless Outside.

内部構造は高度かつ拡張可能に設計しながら、利用者には直感的で分かりやすい操作体験を提供する。

エンジニアだけでなく、事務職、営業職、管理者、教育担当者、IT初心者でも利用可能とする。

技術的な複雑さを利用者に押し付けないこと。

2. User Experience Modes

以下の3種類の操作モードを実装する。

Essential Mode

非エンジニア向け

初期設定として採用

推奨設定を自動選択

専門用語を極力使用しない

操作ガイドを表示

高度な設定は初期状態で非表示

エラーの解決方法を平易な言葉で説明

Professional Mode

一般エンジニア向け

詳細設定を表示

技術情報を確認可能

AIモデルと検索設定を調整可能

API利用状況を表示

Expert Mode

上級エンジニア向け

高度なRAGパラメーター

LLMルーティング設定

API・MCP・OpenCode設定

JSON・YAML形式の設定管理

デバッグ情報

詳細なログ

システム診断

操作モードによってセキュリティ制御を弱めないこと。

3. Easy Installation

非エンジニアがターミナルや設定ファイルを操作せず導入できるインストール方式を提供する。

対象環境：

macOS

Windows

Linux

Docker対応サーバー

利用方式：

Local Mode

Remote Server Mode

Self-hosted Mode

Team Workspace Mode

インストーラーまたはセットアップランチャーによって以下を支援する。

動作環境の確認

必要な依存関係の確認

保存先の選択

データベース初期化

サービス起動

管理者アカウント作成

接続テスト

ブラウザ起動

Dockerが必要な構成では、インストール状況を自動検出し、未導入の場合は分かりやすく案内する。

管理者権限を必要とする変更は利用者の承認を取得すること。

コンテナの削除や既存データの上書きを無断で実行しないこと。

インストール失敗時は原因、解決方法、診断ログの取得方法を表示する。

iPadおよびiPhoneではサーバーのインストールを要求せず、既存サーバーへ接続して利用できる設計とする。

4. Initial Setup Wizard

以下のステップを提供する。

Welcome

利用目的の選択

操作モードの選択

保存先またはサーバーの選択

AIサービスの選択

接続情報の入力

接続テスト

プライバシー設定

設定内容の確認

セットアップ完了

AIサービスの設定はスキップ可能とする。

セットアップ後、サンプルナレッジによるチュートリアルを提供する。

5. Plain Language Requirements

画面上の言葉遣いは、利用者の技術知識を前提としないこと。

表示言語は日本語と英語に対応する。

翻訳用の文字列をソースコード内に分散させず、i18n基盤で管理する。

各機能には以下を提供する。

分かりやすい機能名称

短い説明

設定変更による効果

推奨設定

必要に応じた詳細説明

公式資料へのリンク

エラー表示は以下の構成とする。

何が起きたか

なぜ発生した可能性があるか

どうすれば解決できるか

再試行方法

詳細な技術情報の表示

内部スタックトレース、認証情報、機密情報を一般利用者向けエラー画面へ露出しないこと。

6. FLAGSHIP Settings Center

macOSのシステム設定を参考にした統合設定センターを実装する。

設定画面を独立した主要機能として設計する。

Settings Categories

General

Appearance

Display

Accessibility

Workspace

Editor

Search

AI Providers

Model Routing

RAG

OpenCode

Agents

API & MCP

Automation

Notifications

Storage

Backup & Restore

Security

Privacy

Network

Performance

CLI & Terminal

Diagnostics

Updates

About FLAGSHIP

Mandatory Settings Features

設定項目の全文検索

設定カテゴリのナビゲーション

設定項目への直接リンク

推奨値表示

入力値検証

設定変更前後の差分確認

接続テスト

設定のリセット

設定のインポート・エクスポート

設定変更履歴

再起動要否の表示

設定変更結果のフィードバック

設定には適用範囲を持たせる。

System Settings

Workspace Settings

User Settings

Device Settings

設定値の優先順位と上書き可否を文書化すること。

管理者が設定したセキュリティポリシーを一般利用者が上書きできないこと。

7. AI Provider Configuration

非エンジニアでも画面上からAIサービスを追加できるようにする。

対応対象：

OpenAI

Anthropic

Google Gemini

OpenRouter

Azure OpenAI

Amazon Bedrock

Ollama

OpenCode

Custom OpenAI-compatible Endpoint

各プロバイダーには以下を提供する。

接続設定ウィザード

APIキー取得方法の案内

接続先の入力補助

API接続テスト

モデル一覧の取得

推奨モデル表示

利用料金に関する説明

トークン使用量

予算上限

接続エラーの診断

APIキーを設定エクスポート、ログ、ブラウザの永続ストレージに含めないこと。

サブスクリプション認証やOAuthは各サービスが正式に提供する方式のみ使用する。

8. FLAGSHIP CLI

GUIとは別に、独立したCLIクライアントを実装する。

CLIはGUIと共通のFLAGSHIP Core APIを使用する。

データベースへの直接接続は禁止する。

Technology Stack

Python

Typer

Rich

Textual

HTTPX

Pydantic

SSE

技術選定は実装時点の公式ドキュメントと互換性を確認すること。

Operating Modes

Interactive TUI Mode

Standard CLI Mode

Non-interactive Automation Mode

引数なしで起動した場合はTUIを表示する。

Command Groups

flagship setup

flagship login

flagship logout

flagship status

flagship doctor

flagship search

flagship note

flagship chat

flagship ask

flagship provider

flagship model

flagship agent

flagship import

flagship export

flagship config

flagship backup

flagship restore

flagship update

flagship version

Global Options

--help

--version

--json

--plain

--quiet

--verbose

--no-color

--profile

--server

--timeout

機械処理用のJSON出力と通常の表示出力を分離する。

JSONモードでは装飾や進捗バーを標準出力へ混在させないこと。

標準エラー出力、終了コード、タイムアウト、キャンセル処理を適切に実装する。

非対話モードで暗黙の承認を行わないこと。

9. FLAGSHIP TUI Design

OpenCode、Claude Code、現代的な開発者向けターミナルツールの操作性を参考にしながら、FLAGSHIP独自のデザインを構築する。

Visual Requirements

ミニマルなASCIIロゴ

Titanium Darkテーマ

Silver Lightテーマ

OLED Blackテーマ

True Color対応

256色・16色フォールバック

UnicodeおよびASCIIフォールバック

パネルレイアウト

サイドバー

ステータスバー

コマンドパレット

検索ボックス

AI回答ストリーミング

コードハイライト

Markdown表示

テーブル表示

プログレスバー

スピナー

診断結果表示

ターミナルサイズへの動的対応

GUIのLiquid Glassをターミナル上で無理に再現しないこと。

色、余白、タイポグラフィ、情報階層によって洗練された表示を実現する。

Key Bindings

Ctrl+K: Global Search

Ctrl+P: Command Palette

Ctrl+N: New Note

Ctrl+S: Save

Ctrl+C: Cancel Operation

Tab: Focus Navigation

Esc: Back / Close

?: Help

ターミナルやOSの標準操作との競合を確認し、キーバインド変更機能を提供する。

Performance

非同期API通信

ブロッキング処理の回避

必要な領域のみ再描画

ストリーミング応答

大量データのページネーション

高速起動

メモリ使用量の抑制

10. CLI Security

OS Keychain等による認証情報管理

サーバーとのTLS通信

GUIと共通の認証・認可

APIトークンの最小権限

シークレットのマスキング

危険な操作の承認

操作監査ログ

コマンドインジェクション対策

外部AIへの情報送信制御

APIキーをコマンドライン引数として入力させる方式は原則採用しない。

シェル履歴やプロセス一覧に認証情報を露出させないこと。

CLIからの操作もGUIと同様のセキュリティポリシーに従う。

11. Shared Configuration Architecture

GUIおよびCLIの設定管理を統合する。

FLAGSHIP Coreがシステム設定の正本を管理する。

クライアント固有の外観設定などはローカル保存を許容する。

共通設定は認可されたSettings APIを通じて取得・変更する。

設定スキーマを一元化し、GUIとCLIで異なる入力値検証を実装しないこと。

設定変更時には以下を実施する。

スキーマ検証

権限確認

変更差分の記録

設定のバージョン管理

必要なサービスへの反映

反映結果の確認

必要に応じた切り戻し

12. Additional API Requirements

GET /api/v1/settings/schema

GET /api/v1/settings

PATCH /api/v1/settings

POST /api/v1/settings/validate

POST /api/v1/settings/reset

GET /api/v1/settings/history

POST /api/v1/settings/export

POST /api/v1/settings/import

GET /api/v1/system/info

GET /api/v1/system/health

POST /api/v1/system/diagnostics

GET /api/v1/setup/status

POST /api/v1/setup/initialize

初期化APIはセットアップ専用の認証機構で保護し、初期化完了後は無効化すること。

13. System Diagnostics

GUIおよびCLIから以下の状態を確認できるようにする。

FLAGSHIP Core

Database

Storage

Search Engine

RAG Index

LLM Gateway

External AI Providers

OpenCode Server

MCP Connections

Backup Status

Disk Usage

Network Connectivity

Application Version

診断情報には正常、注意、異常、未設定の状態を持たせる。

異常時は原因候補と修復手順を表示する。

診断レポートはJSONおよび人間が読める形式でエクスポートできること。

認証情報や機密データを診断レポートから除外すること。

14. Additional Deliverables

docs/UX_SPECIFICATION.md

docs/SETUP_WIZARD.md

docs/INSTALLATION.md

docs/SETTINGS_CENTER.md

docs/CONFIGURATION_SCHEMA.md

docs/CLI_SPECIFICATION.md

docs/TUI_DESIGN_SYSTEM.md

docs/CLI_COMMAND_REFERENCE.md

docs/ACCESSIBILITY.md

docs/LOCALIZATION.md

docs/USER_GUIDE.md

docs/ADMIN_GUIDE.md

docs/DIAGNOSTICS.md

CLI automated tests

TUI automated tests

Installer tests

GUI / CLI integration tests

15. Acceptance Criteria

以下の条件を満たすこと。

非エンジニアがGUIから初期設定を完了できる。

AIサービスを接続しなくても基本機能が利用できる。

GUIからAIサービスの追加と接続テストができる。

Essentialモードでは専門知識を要求しない。

Expertモードでは詳細な設定が可能である。

設定画面から必要な項目を検索できる。

GUIとCLIから同じナレッジを操作できる。

GUIで変更した共通設定がCLIにも反映される。

CLIのJSON出力を外部スクリプトで処理できる。

TUIでナレッジ検索とAIチャットが利用できる。

TUIでOpenCodeを安全に操作できる。

設定変更が監査ログに記録される。

APIキーがログや設定エクスポートへ露出しない。

macOS、Windows、Linuxの主要ターミナルで動作する。

インストール、設定、更新、復元に関する利用者向け説明が整備されている。

16. Implementation Instructions

既存のFLAGSHIP設計を確認し、本仕様との差分を分析すること。

既存の機能を削除せず、必要なアーキテクチャ変更を設計する。

設定スキーマと共通APIを早期に確定すること。

GUIとCLIでビジネスロジックを重複実装しないこと。

最初に設計書、データモデル、API仕様、UI設計、CLIコマンド体系、テスト計画を更新すること。

その後、MVPの実装計画を提示し、レビューを受けること。

操作の簡単さ、デザインの美しさ、応答性能、セキュリティを同時に満たすことを製品品質の基準とする。

7. 改訂ディレクトリ構成

flagship/
├── CLAUDE.md
├── README.md
├── CHANGELOG.md
├── docker-compose.yml
├── frontend/
│   ├── app/
│   ├── design-system/
│   ├── components/
│   ├── features/
│   │   ├── onboarding/
│   │   ├── settings/
│   │   ├── knowledge/
│   │   ├── intelligence/
│   │   └── diagnostics/
│   └── locales/
│       ├── ja/
│       └── en/
├── backend/
│   ├── app/
│   │   ├── core/
│   │   ├── api/
│   │   ├── knowledge/
│   │   ├── intelligence/
│   │   ├── configuration/
│   │   ├── diagnostics/
│   │   ├── security/
│   │   └── integrations/
│   └── tests/
├── cli/
│   ├── pyproject.toml
│   ├── flagship/
│   │   ├── main.py
│   │   ├── commands/
│   │   ├── client/
│   │   ├── config/
│   │   ├── security/
│   │   └── tui/
│   │       ├── screens/
│   │       ├── widgets/
│   │       ├── themes/
│   │       └── styles/
│   └── tests/
├── shared/
│   ├── schemas/
│   ├── api-contracts/
│   └── design-tokens/
├── installer/
│   ├── macos/
│   ├── windows/
│   └── linux/
├── infrastructure/
├── scripts/
└── docs/
8. 改訂開発ロードマップ

Phase

名称

実装範囲

0

Architecture

共通API・設定スキーマ・設計

1

Foundation

DB・認証・メモ・検索

2

Liquid Experience

Liquid Glass風UI・Apple対応

3

Effortless Setup

インストーラー・初期設定

4

Settings Center

統合設定・接続管理・診断

5

Intelligence

LLM Gateway・RAG

6

Terminal Experience

CLI・TUI・自動化

7

Agent Infrastructure

OpenCode・MCP

8

Enterprise

AWS・組織管理・SSO

Settings APIとCLIの基本構造はPhase 0から設計し、後から追加した際に大規模なリファクタリングが発生しないようにする。

9. FLAGSHIPの製品品質基準

機能性

要求仕様
RAG・マルチLLM・エージェント
導入容易性

要求仕様
非エンジニアでもセットアップ可能
設定自由度

要求仕様
初心者から上級者まで対応
視覚品質

要求仕様
Apple Liquid Glassの設計思想
応答性能

要求仕様
HDR・高リフレッシュレート環境への最適化
操作自由度

要求仕様
GUI・CLI・TUI・API・MCP
信頼性

要求仕様
共通設定・セキュリティ・バックアップ
可搬性

要求仕様
macOS・Windows・Linux・iOS・iPadOS
10. 製品ブランド体系

ブランド名

役割

FLAGSHIP Core

共通バックエンド

FLAGSHIP Liquid

GUI・Webインターフェース

FLAGSHIP Terminal

CLI・TUI

FLAGSHIP Intelligence

RAG・LLM基盤

FLAGSHIP Gateway

AIプロバイダー統合

FLAGSHIP Agent

OpenCode・MCP連携

FLAGSHIP Settings

統合設定センター

FLAGSHIP Setup

インストール・初期設定

FLAGSHIP Diagnostics

システム診断

FLAGSHIP Vault

データ・セキュリティ管理

今回の拡張により、FLAGSHIPはエンジニア専用の高機能ツールから、一般利用者にも開放されたAIネイティブ型ナレッジプラットフォームへ進化する。

製品スローガンは以下の2つを採用する。

Engineering Knowledge, Reimagined.

Advanced Inside. Effortless Outside.

なお、インストーラー、CLIフレームワーク、ブランド体系は今回の追加設計案。実装・動作検証は未実施であり、特にAppleデバイスの完全対応や高リフレッシュレート描画は実機試験を完了してから判定する。