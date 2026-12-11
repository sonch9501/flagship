# 設定スキーマ（CONFIGURATION_SCHEMA）

正本: `shared/schemas/settings.registry.json`（schema_version: 1）。

## 1. 項目定義
| フィールド | 意味 |
|---|---|
| key | `<category>.<name>`。カテゴリIDと先頭が一致 |
| type | JSON Schema（Draft 2020-12）断片。Core がこれで検証する |
| default | 初期値（自身の type を満たすことを起動時に検査） |
| recommended | 推奨値（GUI/CLI に「推奨」として表示） |
| mode | 表示される最小モード essential / professional / expert |
| scopes | 設定可能な適用範囲 |
| effects | `restart`（再起動要）/ `reindex`（検索データ再作成要） |
| secret | 機密。読み取り時 `********`、エクスポート・履歴・診断から除外、CLI 引数での入力不可 |
| danger.when_value_in | この値に変更する場合は明示的な確認が必要 |
| admin_only | 管理者のみ変更可 |

## 2. 適用範囲と優先順位
```
既定値 → system → user → device   （右ほど優先）
```
- 範囲 X で `locked: true` の項目は、X より右の範囲で設定できない（403 `settings.locked_by_policy`）。
- ロックは管理者のみ。管理者が設定したセキュリティポリシーを一般利用者は上書きできない。
- system 範囲への書き込みは管理者のみ。
- `unset` は指定範囲の値を削除し、左側の範囲（なければ既定値）に戻す。

| 範囲 | 誰が変更できるか | 上書きできるか |
|---|---|---|
| system | 管理者 | ロックしない限り下位で上書き可 |
| user | 本人 | device で上書き可 |
| device | 本人（端末ごと） | 最優先 |

## 3. 変更時の処理（§11）
スキーマ検証 → 権限確認 → ロック確認 → 危険な変更の確認 → 適用 → 差分を履歴に記録（version 採番）→ 監査ログ → 影響（再起動/再インデックス）を返却。
切り戻しは履歴の差分から逆パッチを作成して適用（Phase 4 で `POST /settings/rollback` を追加予定）。

## 4. 項目一覧（抜粋）
全50項目は `flagship config schema` または `GET /api/v1/settings/schema` で確認できる。

| key | 表示名 | 型 | 既定 | モード | 範囲 | 備考 |
|---|---|---|---|---|---|---|
| `general.ui_mode` | 操作モード | essential/professional/expert | "essential" | essential | system,user,device |  |
| `general.language` | 表示言語 | ja/en | "ja" | essential | system,user,device |  |
| `general.timezone` | タイムゾーン | string | "Asia/Tokyo" | essential | system,user,device |  |
| `general.startup_view` | 起動時の画面 | home/search/notes | "home" | essential | system,user,device |  |
| `appearance.theme` | テーマ | system/light/dark/oled_black | "system" | essential | system,user,device |  |
| `appearance.liquid_glass` | Liquid Glass風エフェクト | boolean | true | essential | system,user,device |  |
| `appearance.glass_opacity` | ガラスの透明度 | integer 0–100 | 65 | essential | system,user,device |  |
| `appearance.accent_color` | アクセントカラー | string | "#0A84FF" | essential | system,user,device |  |
| `display.hdr` | HDR表示 | auto/on/off | "auto" | professional | system,user,device |  |
| `display.color_space` | 色空間 | auto/srgb/display_p3 | "auto" | professional | system,user,device |  |
| `display.animation` | アニメーション | full/reduced/off | "full" | essential | system,user,device |  |
| `accessibility.text_scale` | 文字サイズ | number 0.8–2.0 | 1.0 | essential | system,user,device |  |
| `accessibility.high_contrast` | コントラストを上げる | boolean | false | essential | system,user,device |  |
| `accessibility.reduce_motion` | 視覚効果を減らす | boolean | false | essential | system,user,device |  |
| `workspace.default_category` | 既定のカテゴリ | string | "inbox" | essential | system,user |  |
| `editor.autosave` | 自動保存 | boolean | true | essential | system,user |  |
| `editor.autosave_interval_sec` | 自動保存の間隔（秒） | integer 5–600 | 15 | professional | system,user |  |
| `editor.line_numbers` | 行番号 | boolean | false | professional | system,user,device |  |
| `search.max_results` | 検索結果の件数 | integer 1–200 | 20 | professional | system,user |  |
| `search.scope` | 検索範囲 | all/notes/documents | "all" | essential | system,user |  |
| `ai_providers.enabled` | AIを使う | boolean | false | essential | system |  |
| `ai_providers.monthly_budget_usd` | 月の利用上限（USD） | ['number', 'null'] | null | professional | system |  |
| `model_routing.strategy` | AIの選び方 | balanced/quality/speed/cost/privacy | "balanced" | professional | system,user |  |
| `rag.top_k` | 参照する資料の数（Top-K） | integer 1–50 | 5 | expert | system |  |
| `rag.chunk_size` | 資料の分割サイズ | integer 128–8192 | 800 | expert | system | reindex |
| `rag.chunk_overlap` | 分割の重なり | integer 0–2048 | 100 | expert | system | reindex |
| `opencode.endpoint` | OpenCodeの接続先アドレス | ['string', 'null'] | null | expert | system |  |
| `opencode.execution_permission` | OpenCodeの実行権限 | disabled/approve_each/workspace_only | "approve_each" | expert | system | 要確認: workspace_only |
| `agents.approval_policy` | エージェントの承認方針 | always/sensitive_only | "always" | expert | system | 要確認: sensitive_only |
| `api_mcp.token_ttl_days` | APIトークンの有効期限（日） | integer 1–365 | 30 | expert | system |  |
| `automation.enabled` | 自動化 | boolean | false | professional | system |  |
| `notifications.enabled` | 通知 | boolean | true | essential | system,user,device |  |
| `storage.data_dir` | データの保存先 | string | "./data" | expert | system | restart; 管理者 |
| `backup.enabled` | 自動バックアップ | boolean | false | essential | system | 管理者 |
| `backup.frequency` | バックアップの頻度 | daily/weekly | "daily" | professional | system | 管理者 |
| `backup.retention_days` | バックアップの保存期間（日） | integer 1–3650 | 30 | professional | system | 管理者 |
| `security.session_timeout_min` | 自動ログアウト（分） | integer 5–1440 | 60 | professional | system | 管理者 |
| `security.require_mfa` | 二段階認証を必須にする | boolean | false | professional | system | 要確認: False; 管理者 |
| `privacy.external_ai_sending` | 外部AIへの送信 | disabled/ask/allowed | "ask" | essential | system,user | 要確認: allowed |
| `privacy.telemetry` | 利用状況の送信 | boolean | false | essential | system | 管理者 |
| `network.proxy_url` | プロキシ | ['string', 'null'] | null | expert | system | restart; 管理者 |
| `network.proxy_password` | プロキシのパスワード | ['string', 'null'] | null | expert | system | 機密; 管理者 |
| `network.timeout_sec` | 接続の待ち時間（秒） | integer 1–300 | 30 | professional | system | 管理者 |
| `network.tls_verify` | 通信の証明書確認（TLS） | boolean | true | expert | system | 要確認: False; 管理者 |
| `performance.cache_size_mb` | キャッシュ容量（MB） | integer 16–8192 | 256 | expert | system | restart; 管理者 |
| `performance.max_concurrency` | 同時処理数 | integer 1–64 | 4 | expert | system | restart; 管理者 |
| `cli.theme` | ターミナルのテーマ | titanium_dark/silver_light/oled_black | "titanium_dark" | essential | system,user,device |  |
| `cli.output_format` | CLIの出力形式 | rich/plain/json | "rich" | professional | system,user,device |  |
| `updates.channel` | 更新チャンネル | stable/beta | "stable" | professional | system | 管理者 |
| `updates.auto_check` | 更新の自動確認 | boolean | true | essential | system | 管理者 |
