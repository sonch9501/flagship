# TUI デザインシステム

- 方針: Liquid Glass をターミナルで再現しない。色・余白・タイポグラフィ・情報階層で表現する。
- レイアウト: 上部ステータスバー（接続状態・バージョン・接続先・ユーザー）／左サイドバー（01〜06）／メイン／下部プロンプト＋キーヒント。
- テーマ: `titanium_dark`（既定）/ `silver_light` / `oled_black`。色は `shared/design-tokens/tokens.json`。設定 `cli.theme` で切替。
- 色深度: True Color → 256色 → 16色は Textual/Rich の自動ダウンサンプルに委ねる。`--plain` は ASCII 記号。
- キーバインド: Ctrl+K 検索 / Ctrl+P コマンドパレット / Ctrl+N 新規メモ / Ctrl+S 保存 / Ctrl+C 実行中処理の中止 / Tab 移動 / Esc 戻る / ? ヘルプ / Ctrl+Q 終了。
  - Ctrl+C は「終了」ではなく「中止」に割り当て（仕様通り）。終了は Ctrl+Q。
  - キーバインド変更機能は Phase 6（設定 `cli.keybindings` を追加予定）。
- 性能: API 呼び出しはワーカースレッドで実行し UI をブロックしない。画面単位で `exclusive` ワーカーにし、古い要求を破棄。
- 状態表示: 正常=緑 / 注意=黄 / 異常=赤 / 未設定=グレー。色だけに依存せず必ず文字ラベルを併記。
