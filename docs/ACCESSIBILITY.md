# アクセシビリティ
- 設定: `accessibility.text_scale`（0.8–2.0）、`accessibility.high_contrast`、`accessibility.reduce_motion`、`display.animation`。OS の設定（視差効果を減らす・コントラストを上げる）を既定で尊重。
- 状態表示は色だけに依存しない（GUI・TUI・CLI とも文字ラベル併記）。
- CLI: `--plain` / `--no-color` / `NO_COLOR` でスクリーンリーダー・ログ収集に適した出力。
- GUI（Phase 2）: WCAG 2.1 AA、キーボード操作完結、フォーカス可視化、VoiceOver/NVDA ラベル。
