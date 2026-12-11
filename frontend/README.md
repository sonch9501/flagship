# FLAGSHIP Liquid（GUI）

Vite + React + TypeScript。UI ライブラリは使わず、Apple の Liquid Glass 設計指針に沿った自作デザインシステム。

```
frontend/
├── app/            エントリ・状態・API クライアント・外観適用・シェル
├── design-system/  tokens.css / glass.css / controls.css / Glass.tsx（屈折）/ liquid.ts（変位マップ生成）/ Icon
├── components/     Backdrop・ErrorPanel
├── features/       onboarding（セットアップ・ログイン）/ home / settings（設定センター）/ diagnostics / knowledge
├── locales/        UI 文言（ja / en）。設定名・説明・選択肢は shared/locales から API 経由で取得
└── dist/           ビルド成果物（Core が / で配信。配布物に同梱）
```

## Liquid Glass 実装
- 角丸矩形の符号付き距離場から変位マップを生成し、縁のベゼル部分で背景を法線方向に曲げる（凸型スクワークル断面）。
- R/G/B を異なる強さで屈折させ、縁にわずかな色収差を出す。
- 上辺が明るい縁取り（リム）と、ポインターを追う鏡面ハイライト。
- 押下時にコントロール（スイッチのノブ、セグメントの選択子、スライダーのつまみ）がレンズ化してバネで膨らむ。
- ガラスはナビゲーション・コントロール層だけに使い、コンテンツは不透明なグループ面に置く（Apple の階層ルール）。
- Chromium 系は屈折あり。Safari 等は blur + saturate のすりガラスに自動フォールバック。
- 「視覚効果を減らす」「コントラストを上げる」「透明度を下げる」（OS 設定・FLAGSHIP 設定の両方）を尊重。

## 開発
```bash
npm install
npm run dev     # http://localhost:5173 （/api は 127.0.0.1:8790 の Core にプロキシ）
npm run build   # dist/ を更新
```
