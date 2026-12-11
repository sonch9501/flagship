# FLAGSHIP アーキテクチャ（Phase 0 確定版）

## 1. 全体構成
```
 FLAGSHIP Liquid (GUI)   FLAGSHIP Terminal (CLI/TUI)   外部スクリプト / MCP
          │                        │                          │
          └──────── HTTPS / REST (/api/v1) + SSE ─────────────┘
                                   │
                           FLAGSHIP Core (FastAPI)
   ┌─────────────┬──────────────┬──────────────┬──────────────┬─────────────┐
   │ Settings    │ Auth / RBAC  │ Setup        │ Diagnostics  │ (Phase 1+)  │
   │ (registry)  │ Audit        │ (one-time)   │              │ Knowledge / │
   │             │              │              │              │ Intelligence│
   └─────────────┴──────────────┴──────────────┴──────────────┴─────────────┘
                                   │
                 SQLite（FTS5 全文検索 / sqlite-vec ベクトル）/ Storage
```
- GUI と CLI は同じバックエンド・DB・設定を使い、データを別管理しない。
- CLI は DB に直接接続しない（Core API のみ）。
- 入力値検証・権限判定・監査は Core に一本化（GUI/CLI は表示と入力のみ）。

## 2. Phase 0 で確定した事項
| 項目 | 決定 | 根拠・備考 |
|---|---|---|
| 設定定義 | `shared/schemas/settings.registry.json`（JSON Schema 断片＋メタデータ） | GUIフォーム自動生成・CLI型変換・Core検証が同一定義を参照 |
| 表示文言 | `shared/locales/{ja,en}.json` | 設定名・説明・エラー文言・用語集。GUI は `frontend/locales` へ同期 |
| 適用範囲 | system < user < device | 後勝ち。ロックされた範囲より上位は上書き不可（ワークスペースは不要と決定） |
| 機密値 | レジストリの `secret: true`。読み取り時マスク、エクスポート・履歴・監査・診断から除外 | Phase 4 で暗号化保管（Vault）に移行 |
| 認証 | scrypt パスワード／不透明トークン（SHA-256 ハッシュのみ保存） | SSO/OAuth は Phase 8 |
| 初期化 | 起動時にワンタイムのセットアップ用コード（8桁）を発行、完了後は API ごと無効化 | ファイルは権限 600 |
| 排他制御 | 設定の全体バージョン（`settings_revisions.id`）＋ `base_version` | GUI と CLI の同時編集で上書き事故を防止 |
| 経路の識別 | `X-Flagship-Client: gui|cli|tui|api` を履歴・監査に記録 | |
| 端末識別 | `X-Flagship-Device`（device 範囲の設定キー） | |
| エラー形式 | `{error:{code,title,cause,resolution,retryable,request_id,detail?}}` | detail は `X-Flagship-Detail: 1` のときのみ |

## 3. データモデル（Phase 0）
| テーブル | 主な列 | 用途 |
|---|---|---|
| users | username, password_hash, role(admin/member) | 利用者 |
| api_tokens | user_id, token_hash, client, expires_at, revoked | GUI/CLI/API 共通トークン |
| setting_values | scope, scope_id, key, value(JSON), locked | 範囲ごとの設定値（unique: scope+scope_id+key） |
| settings_revisions | id(=version), actor, client, kind, scope, changes(JSON) | 設定変更履歴・差分（機密はマスク） |
| audit_log | ts, actor, client, action, target, outcome, detail | 操作監査（ログイン失敗含む） |
| system_state | key, value | 初期化状態・セットアップ用コードのハッシュ |

scope_id: system=`""` / user=ユーザーID / device=`<ユーザーID>:<端末ID>`

Phase 1 で Alembic マイグレーションを導入し、`create_all` を置き換える。

## 4. API（Phase 0 実装分）
`shared/api-contracts/openapi.json` を参照。仕様書 §12 の全エンドポイントに加え、`/auth/login|logout|me`。

| メソッド | パス | 認証 |
|---|---|---|
| GET | /api/v1/settings/schema | 要 |
| GET | /api/v1/settings?mode=&scope=&category=&q= | 要 |
| PATCH | /api/v1/settings | 要（system は管理者） |
| POST | /api/v1/settings/validate | 要（差分・影響・確認要否を返す。適用しない） |
| POST | /api/v1/settings/reset | 要 |
| GET | /api/v1/settings/history | 要（一般利用者は共有範囲＋自分の範囲のみ） |
| POST | /api/v1/settings/export / import | 要（import は dry_run 対応） |
| GET | /api/v1/system/info | 要 |
| GET | /api/v1/system/health | 不要（設定内容を返さない） |
| POST | /api/v1/system/diagnostics?format=json|text | 要 |
| GET | /api/v1/setup/status | 不要 |
| POST | /api/v1/setup/initialize | セットアップ用コード（`X-Setup-Token`） |

## 5. GUI 配信と認証（v0.2.0）
- FLAGSHIP Core が `frontend/dist`（ビルド済み GUI）を `/` で配信。API と同一オリジンのため CORS 不要。
- GUI のログインは HttpOnly + SameSite=Strict の Cookie（`flagship_session`）。トークンはブラウザの JavaScript から読めず、localStorage にも保存しない。
- Cookie 認証での更新系リクエストは `X-Flagship-Client` ヘッダー必須（CSRF 対策）。
- 画面には CSP（`default-src 'self'`）、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer` を付与。
- 起動は `127.0.0.1` のみで待ち受け（同じ Mac のブラウザからだけ開ける）。
