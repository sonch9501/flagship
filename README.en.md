<div align="center">

# FLAGSHIP

**Your team's engineering knowledge — searchable by meaning, private by default.**

A local-first knowledge base for engineers. Write notes, drop in PDFs and Word files,<br>
and find them again even when you can't remember the exact words.

[日本語](README.md) · [English](README.en.md)

![Version](https://img.shields.io/badge/version-0.5.0-0A84FF)
![Platform](https://img.shields.io/badge/platform-macOS-lightgrey)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/react-18-61DAFB?logo=react&logoColor=black)
![SQLite](https://img.shields.io/badge/storage-SQLite%20%2B%20sqlite--vec-003B57?logo=sqlite&logoColor=white)

<img src="docs/assets/hero.jpg" alt="FLAGSHIP welcome screen" width="900">

</div>

---

## Why FLAGSHIP?

Engineering knowledge ends up in chat threads, Word files, and someone's head. When you need the
certificate renewal steps at 2 a.m., keyword search fails because you typed *"HTTPS key expiring"*
and the note says *"SSL certificate renewal"*.

FLAGSHIP fixes that with three ideas:

- **📝 One place for everything.** Markdown notes and imported documents (`.md` `.txt` `.pdf` `.docx` `.html`) live together.
- **🔍 Search by meaning, not just words.** Hybrid search merges full-text (BM25) and vector search with RRF, so paraphrases still match.
- **🔒 AI only when you want it.** Runs on `127.0.0.1`. Embeddings can be computed **on your Mac**, via **Ollama**, or via **OpenRouter**. A privacy switch blocks all external sending.

No Docker. No database server. Double-click and it opens in your browser.

## Screenshots

| Home (light) | Home (dark) |
|---|---|
| <img src="docs/assets/home-light.jpg" alt="Home, light mode"> | <img src="docs/assets/home-dark.jpg" alt="Home, dark mode"> |
| **Search with highlights** | **Settings center (25 categories)** |
| <img src="docs/assets/search.jpg" alt="Search results"> | <img src="docs/assets/settings.jpg" alt="Settings center"> |

## Features

| | |
|---|---|
| **Knowledge** | Notes with auto-save, categories, tags, Markdown preview, trash & restore. Import files by drag & drop (up to 25 MB, Shift_JIS auto-detect). |
| **Search** | SQLite FTS5 (trigram, works for Japanese) + [sqlite-vec](https://github.com/asg017/sqlite-vec) vectors in the **same DB file**. Indexing runs in the background and only re-embeds what changed. |
| **AI providers** | OpenRouter (key tested before saving, model picker with pricing), Ollama (no API key, local), any OpenAI-compatible endpoint. |
| **GUI — FLAGSHIP Liquid** | Vite + React + TypeScript with an Apple *Liquid Glass*-style design system. Light / dark, accent color, contrast and motion settings apply instantly. |
| **CLI / TUI — FLAGSHIP Terminal** | Everything the GUI can do, scriptable. `--json` output for pipelines. |
| **Safety** | Secrets encrypted at rest, masked in UI / logs / exports. One-click backups (ZIP with checksums), restore with automatic snapshot, settings rollback. 13-point system diagnostics. |

## Quick start (macOS)

**Requirements:** [`uv`](https://docs.astral.sh/uv/) (`brew install uv`) and Node.js 20+ (only to build the GUI once).

```bash
git clone https://github.com/sonch9501/flagship.git
cd flagship
(cd frontend && npm ci && npm run build)   # build the GUI once
open FLAGSHIP.command                      # starts Core and opens http://127.0.0.1:8790
```

On first launch a setup wizard opens — the one-time setup code is filled in for you, so you only create an admin account.
Stop with `FLAGSHIP を停止.command` ("Stop FLAGSHIP").

> If macOS says the developer cannot be verified, right-click the `.command` file → **Open**.

## CLI

```bash
cd cli && uv tool install .
flagship --server http://127.0.0.1:8790 login
flagship search 証明書
```

```text
#1  サーバー証明書の更新手順  インフラ
    ## 手順 1. 新しい証明書（.pfx）を証明書ストアにインポート 2. IIS のサイトバインド…
1 件（全文）
```

```bash
flagship note add "Rotate TLS certs" -c infra -t ssl      # add a note
flagship import runbook.pdf                                # import a document
flagship provider add ollama                               # connect a local LLM (no API key)
flagship config set search.embedding_provider ollama       # turn on semantic search, locally
flagship config set search.semantic true
flagship doctor                                            # 13 health checks
flagship                                                   # full-screen TUI
```

Full list: [`docs/CLI_COMMAND_REFERENCE.md`](docs/CLI_COMMAND_REFERENCE.md)

## Architecture

```text
 FLAGSHIP Liquid (GUI)    FLAGSHIP Terminal (CLI/TUI)    scripts / MCP
          │                         │                          │
          └──────────── REST /api/v1 (+ SSE) ──────────────────┘
                                    │
                         FLAGSHIP Core (FastAPI)
      Settings registry · Auth/RBAC · Audit · Knowledge · Search · Backup · Diagnostics
                                    │
               SQLite (FTS5 full-text + sqlite-vec vectors) · file storage
```

- GUI and CLI share **one** backend, database and settings. The CLI never touches the DB directly.
- A single schema (`shared/schemas/settings.registry.json`) drives GUI forms, CLI type conversion and server validation.
- All UI strings live in `shared/locales/{ja,en}.json`.

More: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## Roadmap

- [x] Settings, auth, setup wizard, diagnostics
- [x] Liquid Glass GUI + macOS launcher
- [x] Notes, import, full-text search, OpenRouter
- [x] Backup / restore / settings rollback
- [x] Semantic search (sqlite-vec) + Ollama
- [ ] Auto-update
- [ ] Agents & MCP integrations
- [ ] Windows / Linux installers

See [`CHANGELOG.md`](CHANGELOG.md) for details.

## Development

```bash
cd backend  && uv run --python 3.12 uvicorn --factory app.main:get_app --port 8790 --reload
cd frontend && npm install && npm run dev
cd backend  && uv run pytest
```

## Contributing

Issues and pull requests are welcome. If FLAGSHIP is useful to you, a ⭐ helps others find it.

> **Notes:** The UI ships in Japanese and English (Settings → General → Display language). The Liquid Glass refraction effect needs a Chromium-based browser; Safari falls back to frosted glass.
