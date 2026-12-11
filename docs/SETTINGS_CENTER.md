# FLAGSHIP Settings Center

## 1. 構成
macOS システム設定型の2ペイン（左: 検索ボックス＋カテゴリ25件、右: 項目）。カテゴリ・項目・表示名はすべて `GET /settings/schema` から生成し、GUI にハードコードしない。

## 2. 必須機能と実装状況
| 機能（仕様 §6） | API | 状態 |
|---|---|---|
| 設定項目の全文検索 | `GET /settings?q=`（キー・表示名・説明を対象） | ✅ |
| カテゴリナビゲーション | `GET /settings?category=` | ✅ |
| 設定項目への直接リンク | `flagship://settings/<key>`、GUI ルート `/settings/<category>#<key>` | 設計済（Phase 4） |
| 推奨値表示 | `recommended` | ✅ |
| 入力値検証 | `POST /settings/validate` | ✅ |
| 変更前後の差分確認 | validate の `diff`（`effective_before` → `new`） | ✅ |
| 接続テスト | `POST /providers/{id}/test` | Phase 5 |
| リセット | `POST /settings/reset` | ✅ |
| インポート・エクスポート | `POST /settings/import|export`（dry_run） | ✅ |
| 変更履歴 | `GET /settings/history` | ✅ |
| 再起動要否 | `effects` / `restart_required` | ✅ |
| 変更結果のフィードバック | PATCH 応答の `version`, `applied`, `impacts` | ✅ |
| 機密情報のマスキング | `secret` | ✅ |
| 危険な変更の確認 | `danger` → 409 `settings.confirmation_required` | ✅ |
| 影響の事前表示 | validate の `impacts`, `requires_confirmation` | ✅ |
| GUI・CLI 間の同期 | 同一 API・同一 version | ✅（結合テストで検証） |

## 3. 画面上の振る舞い（GUI 実装指針）
- 項目ごとに「表示名／短い説明／現在値／推奨バッジ／適用元バッジ（system・workspace…）／鍵アイコン（ロック時）」。
- 変更は即時保存。ただし `requires_confirmation` を含む場合は確認ダイアログ（差分と影響を表示）。
- `restart` / `reindex` を含む変更後は画面上部にバナー（「反映には再起動が必要です」等）。
- 409 `settings.version_conflict` は「ほかの変更と重なりました」→ 最新を再読込して再適用。
- Essential では上級項目を非表示（値は有効なまま）。「詳細設定を表示」で Professional 表示へ段階展開（Progressive Disclosure）。
