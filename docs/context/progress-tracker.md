# Progress Tracker

Update this file after every meaningful implementation change.

## Current Phase

- Phase 1 is complete. Phase 2 has not started.

## Current Goal

- Phase 2: deterministic Mermaid → PNG renderer (`render_diagram_png`) and
  resume/handbook support (`ingest_resume`).

## Completed

- Context docs in `docs/context/` (2026-12-07).
- Phase 1 (2026-12-07):
  - `StorageBackend` interface, `LocalStorageBackend` (atomic writes, path
    validation, env override).
  - Harness: GitHub URL parsing, shallow clone and incremental fetch/diff
    (`cloner.py`), Python `ast` parser, regex JS/TS parser, manifest
    build/update, call-edge resolution, compact symbol-map rendering.
  - `vault_contract.md` and the 5 MCP tools on the `mcp` 2.x `MCPServer` over
    stdio (`reporecall mcp`).
  - 44 offline pytest tests (full chain: parse → manifest → save_document →
    save_revision_note → read_vault).
  - Live check: a real MCP stdio client ingested `pallets/markupsafe` (full
    parse, then an unchanged re-sync), read slices, appended a note, and got a
    clean bad-branch error.

## In Progress

- None.

## Next Up

- Implement the resolved decisions: `GITHUB_TOKEN` support and default-branch
  auto-detection.
- Phase 2, unit 1: `harness/diagrams.py` (`mmdc` primary, Kroki fallback) and
  the `render_diagram_png` tool, with a PNG-header test (marked `mmdc` /
  `network` where needed).
- Phase 2, unit 2: `ingest_resume` (pypdf) and the resume prompt contract.
- Phase 2, unit 3: update `vault_contract.md` to require diagrams once the tool
  exists.

## Open Questions

- Confirm the proposed UI tokens in `ui-context.md` before Phase 3.
- `save_revision_note` currently refuses the flat `notes` space. Should notes
  support appended Q&A?

## Resolved Decisions (2026-12-07)

- **Private repos:** supported through an optional `GITHUB_TOKEN` env var.
  Public repos need no config. The token must never appear in
  `manifest.json`, logs, error messages or the clone's `.git/config`.
- **Kroki fallback:** opt-in via `REPORECALL_ALLOW_KROKI_FALLBACK=true`
  (default `false`). If `mmdc` is missing and the fallback is disabled, return
  an error explaining how to install `@mermaid-js/mermaid-cli` or enable the
  fallback.
- **Default branch:** when `branch` isn't given, auto-detect the remote's
  default `HEAD` branch. An explicit `branch` still overrides it.
- **Git:** the repo is initialised with a `.gitignore`; Phase 1 is the initial
  commit.

## Architecture Decisions

- **`mcp` 2.x `MCPServer` instead of `FastMCP`.** The SDK renamed FastMCP in
  2.x; using the current API avoids pinning an old major version.
- **Tool logic lives in `vault.py`; `mcp_server.build_server(storage,
  clones_root)` is a factory.** Phase 4 can bind a per-user
  `SupabaseStorageBackend` per request, and tests call the logic without a
  transport.
- **`notes` is a flat space** (folder must be `""`), matching the spec's
  `notes/<YYYY-MM-DD>_<slug>.md`.
- **Project folder = repo name.** If a different repo already holds that name,
  the folder is `<owner>-<repo>`. The folder is stable once created, because it
  is resolved through `manifest.repo_url`.
- **Incremental sync:** depth-1 fetch, then
  `git diff --name-only --no-renames <last_sha> HEAD` (renames show as
  delete + add, so stale entries are removed). If the old commit can't be
  fetched, or the branch changed, it falls back to a full parse.
- **Entry-point lines point at the decorator** (where the route path is);
  symbol lines point at the `def`/`class` line.
- **Call edges are conservative:** they resolve only on a unique match (same
  file preferred). `self.`/`this.` calls resolve only within their own class;
  dunders never resolve. False edges would break grounding.
- **JS/TS is parsed with regex**, after a scanner that strips comments and
  masks strings, rather than tree-sitter. This avoids native deps; the results
  are approximate, but the line numbers are always real.
- **`save_document` writes only `.md`** and refuses `04_cross_questions.md`
  (append-only through `save_revision_note`). The manifest is written only by
  `ingest_repo`.
- **Cross-question entry format:** `## [<UTC ISO>] <step_ref>`, then `**Q:**`,
  `**A:**`, `---`. The Phase 3 UI parses it by its `## [` headings.

## Session Notes

- The repo is in `~/Desktop`, where macOS marks `.venv` `.pth` files hidden and
  Python skips them, so the editable install breaks. pytest uses
  `pythonpath = ["src", "."]`, and the MCP config sets `PYTHONPATH`. Moving the
  project out of `~/Desktop` (or setting `UV_PROJECT_ENVIRONMENT` outside
  iCloud) would also fix it.
- `mmdc` is not installed on this machine (it matters for Phase 2). Node 22 is
  available.
- Git repo initialised on `main`; Phase 1 is the initial commit.
