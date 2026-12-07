# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Read first

This project is spec-driven. Before implementing anything, read `docs/context/`
(`project-overview.md`, `architecture.md`, `code-standards.md`,
`progress-tracker.md`, and `ui-context.md` for UI work) and follow
`docs/context/ai-workflow-rules.md`. After each completed unit, update
`progress-tracker.md`. Phases run in order (1 → 4); check the tracker for the
current phase.

## Commands

```bash
uv sync                                                # install
uv run pytest                                          # all tests (offline)
uv run pytest tests/test_e2e.py::test_full_chain -q    # single test
uv run pytest -m mmdc                                  # opt-in: real mermaid-cli render
uv run pytest -m network                               # opt-in: tests needing internet
uv run ruff check . && uv run ruff format --check .    # lint / format
uv run python -m reporecall.cli mcp                    # stdio MCP server
uv run python -m reporecall.cli ui                     # viewer on :8765 (serves ui/dist)
cd ui && npm run build                                 # typecheck (tsc 7) + build UI
cd ui && npm test                                      # vitest (pure helpers in src/lib)
cd ui && npm run dev                                   # :5173, proxies /api to :8765
```

## Architecture in brief

RepoRecall is an MCP server whose tools are deterministic. The connected client
(Claude, Cursor and so on) is the only LLM, and the backend must never call an
LLM API.

- `storage/`: `StorageBackend` is the only gateway to vault content, addressed
  as `(space, folder, relative path)`. Spaces are fixed: `projects`, `resume`,
  `handbooks`, `notes` (flat, folder `""`). `paths.py` validates every
  coordinate. `LocalStorageBackend` uses `~/.repo-vault` or
  `$REPORECALL_VAULT_DIR`; a Supabase backend arrives in Phase 4.
- `harness/`: `cloner.py` (depth-1 clone or fetch, then
  `git diff --no-renames last_sha..HEAD` for incremental re-syncs),
  `python_parser.py` (`ast`), `js_parser.py` (regex over comment- and
  string-masked source), `parser.py` (walk, then a full or incremental manifest
  and call-edge resolution), `summary.py` (compact symbol map for the client).
  The harness never imports `storage/`.
- `harness/diagrams.py`: Mermaid → PNG via local `mmdc` (`-t default -b white
  -s 2`). The Kroki fallback runs only when `REPORECALL_ALLOW_KROKI_FALLBACK` is
  truthy. `harness/resume.py`: pypdf extraction.
- `knowledge.py`: Phase 2 tool logic (`render_diagram_png`, `ingest_resume`).
- `vault.py`: Phase 1 tool logic as plain functions over a `StorageBackend`. Tests
  call these directly.
- `mcp_server.py`: thin adapter. `build_server(storage, clones_root)` registers
  the tools and maps `VaultError`/`HarnessError` to `ToolError`. It uses the
  `mcp` 2.x `MCPServer` (FastMCP was renamed in 2.x).
- `GITHUB_TOKEN` reaches git only through `cloner.git_env()` (an env-scoped
  extraheader) and is scrubbed from errors by `cloner.scrub()`. Never put it in
  a URL. `ingest_repo` with no branch detects the remote HEAD via
  `ls-remote --symref`.
- `prompts/vault_contract.md` / `resume_contract.md`: returned by `ingest_repo` /
  `ingest_resume`; placeholders are filled by `vault.load_prompt`. The vault contract defines the formats
  the Phase 3 UI parses (`## Step N: <Title>`, `**Code:** \`path:line\``, and
  cross-question entries `## [<UTC ISO>] <step_ref>`). Don't change these
  formats casually. Notes filenames are enforced as `YYYY-MM-DD_<slug>.md`.
- `web_server.py`: `create_app(storage, clones_root=, watch_root=, ui_dist=)` is a
  read-only FastAPI app: `/api/vault/tree`, `/api/vault/file?parse=true` (structured
  workflow / Q&A / cross-question data from `web/parsing.py`), `/api/vault/assets/...`
  (the flat notes folder is `_` in URLs), `/api/vault/code`, and `/api/events` (SSE, from
  `web/watcher.py`, which bridges the watchdog thread to asyncio queues). It's
  localhost-only via `TrustedHostMiddleware`.
- `ui/`: React 19 + Vite 8 + Tailwind 4 (tokens in `src/index.css`, from
  `ui-context.md`). Selection lives in the URL hash (`#/<space>/<folder|_>/<path>`); SSE
  events bump per-file `ticks`, which make the open document refetch. Pure logic
  (routing, labels, "Just Added" tracking, `protectDunders`) lives in `src/lib/vault.ts`
  with tests.
- The clone cache `<vault>/.clones/<repo>` is local working state, not vault
  content. `get_code_slice` reads only from it.

## Gotchas

- The repo lives in `~/Desktop`, where macOS flags `.venv` `.pth` files as
  hidden and Python skips them, so `import reporecall` can fail under `uv run`.
  pytest sets `pythonpath`; for ad-hoc runs, set `PYTHONPATH=src`.
- Headless-browser checks: don't wait for `networkidle0`, because the SSE stream
  never goes idle. Use `networkidle2` or selectors.
- Tests must stay offline. They build local git repos in `tmp_path` (see
  `tests/conftest.py`) and call `vault.ingest_ref` with a `file://` `RepoRef`.
  The `ingest_repo` tool itself accepts only GitHub URLs.
