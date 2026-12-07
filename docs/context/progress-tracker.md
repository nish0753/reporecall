# Progress Tracker

Update this file after every meaningful implementation change.

## Current Phase

- Phases 1–3 are complete. Phase 4 has not started.

## Current Goal

- Phase 4: cloud deployment (Supabase auth/DB/storage/realtime, remote MCP over
  streamable-http, Docker, deployment checklist).

## Completed

- Context docs in `docs/context/` (2026-12-07).
- Phase 1 (2026-12-07, commit `a475f1c`): `StorageBackend` + local backend, the
  clone/diff harness, Python `ast` and regex JS/TS parsers, the manifest, the 5
  MCP tools on `mcp` 2.x over stdio, and the vault contract.
- Resolved decisions implemented (2026-12-07):
  - `GITHUB_TOKEN` support through env-scoped git config, scrubbed from errors,
    with tests proving it's absent from `.git/config`, `manifest.json` and tool
    output.
  - Default-branch auto-detection (`ls-remote --symref`); `branch` is optional.
    Verified live: markupsafe → `main`, git/git → `master`.
- Phase 2 committed as `266dcca` (2026-12-07), together with the resolved
  decisions.
- Phase 2 (2026-12-07):
  - `harness/diagrams.py`: `mmdc` (`-t default -b white -s 2`) plus the opt-in
    Kroki fallback (`REPORECALL_ALLOW_KROKI_FALLBACK`). With neither available
    it fails with install instructions.
  - `render_diagram_png` tool: saves `diagrams/<name>.png` and returns the
    Markdown embed (root-relative and `../` forms).
  - `ingest_resume` tool: text or an absolute PDF path (pypdf; copy saved as
    `resume.pdf`); returns the text plus `resume_contract.md`, listing the
    existing projects for the recall map.
  - Handbook and notes conventions in the server `INSTRUCTIONS`; note
    filenames enforced as `YYYY-MM-DD_<slug>.md`.
  - The vault contract now asks for an HLD and an LLD through
    `render_diagram_png`.
  - Tests: 80 offline (fake `mmdc`, local Kroki stub, generated PDF/PNG) plus
    opt-in `-m mmdc` and `-m network`.
  - Live checks: real `mmdc` 12.2.0 rendered a 1334×934 sequence diagram, and
    `-m mmdc` passes. Over stdio, a real client ran ingest → `render_diagram_png`
    → `diagrams/hld.png`, got a clear parse error for bad Mermaid, ran
    `ingest_resume` on a PDF, and was refused for a bad note filename.
  - **Not verified live:** the Kroki fallback (`-m network`). kroki.io's
    Mermaid backend hung for every client on 2026-12-07 (its Graphviz endpoint
    answered in 0.7s). The request shape is covered by the local-stub tests.

- Phase 3 (2026-12-07):
  - `web_server.py`: a read-only FastAPI app with tree, file (`parse=true` →
    workflow steps / Q&A sections / cross-question entries), assets
    (png/pdf/svg; `_` for the flat notes folder; `?download=true`), code
    snippets from the clone cache, and SSE `/api/events`. It's
    localhost-only through `TrustedHostMiddleware`. `reporecall ui
    [--port --host --no-open]` serves the built `ui/dist`.
  - `web/watcher.py`: watchdog → asyncio fan-out. It ignores `.clones` and
    atomic-write temp files. Measured SSE latency: 0–17 ms per write (spec
    target: ≤200 ms), and a test enforces the median is under 200 ms.
  - `ui/` (React 19, Vite 8, Tailwind 4, TypeScript 7):
    - top bar with active space, live pill and 5-Min Revise;
    - collapsible, searchable sidebar with flat Notes and resume reading order
      (PDF last);
    - workflow Step Cards with clickable `file:line` pills (inline source plus a
      GitHub link at the ingested sha);
    - Markdown with zoomable, downloadable diagrams;
    - Q&A cards (hidden answers in Revise mode);
    - cross-question cards with a 30 s "Just Added via MCP" badge;
    - inline resume PDF preview.
  - Tests: 100 Python (20 new for the web layer, including real uvicorn + SSE)
    and 8 vitest.
  - Headless Chrome (puppeteer) end to end on a seeded markupsafe vault: every
    view rendered with no console errors. `save_revision_note` → the badge
    appeared 15–85 ms after the write returned, on the same page without a
    reload.
  - Bugs found by the browser pass and fixed: card overflow from long code
    lines; Markdown in titles and questions rendering literally; Python
    dunders (`__html__`) rendering as bold.

## In Progress

- None.

## Next Up

- Phase 4, unit 1: `supabase/migrations/001_init.sql` (tables, RLS, the
  `vault-assets` bucket).
- Phase 4, unit 2: `SupabaseStorageBackend(user_id)` against the
  `StorageBackend` contract tests.
- Phase 4, unit 3: the remote MCP over streamable-http with bearer-token auth,
  plus the Dockerfile.
- Phase 4, unit 4: UI auth, Supabase Realtime in place of SSE, and the
  "Connect AI (MCP)" modal.

## Open Questions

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
- **Cloud code refs (Phase 4):** GitHub links only. The remote server clones a
  repo just to analyse it and create the notes, then discards the clone; it
  keeps no clone cache and never re-clones to show a snippet. The cloud UI's
  code pills link to `github.com/<repo>/blob/<last_commit_sha>/<path>#L<line>`.
- **Resumes are never uploaded to RepoRecall:** no upload UI, local or cloud.
  The user shares the resume with their AI client (Claude, ChatGPT and so on),
  and the client passes the text to `ingest_resume`. Resume notes and practice
  Q&A are saved only when the user asks or agrees. The resume contract's
  "Consent (mandatory)" section and the server instructions enforce this.
  The remote `ingest_resume` takes text only; PDF path mode stays local.

## Architecture Decisions

- **Parsing for the viewer is server-side** (`web/parsing.py`, pytest-covered),
  so Phase 4 can reuse it; the UI renders the structured data and falls back
  to Markdown.
- **SSE payload:** `{event: "file_updated"|"file_deleted", space, folder,
  filename, timestamp}` plus an initial `{event: "ready"}`. The UI bumps a
  per-file tick, the open document refetches, and the tree refetch is
  debounced (120 ms). After a reconnect, everything refetches.
- **"Just Added via MCP"** marks entries that appear after an SSE refresh,
  for 30 s. On first load, only entries whose own timestamp is under 30 s old
  are badged.
- **Clicking a code pill** shows source from the local clone (±3 lines of
  context) and links to GitHub at `last_commit_sha`. The GitHub link also
  works for the cloud.
- **`ui/dist` isn't committed;** `reporecall ui` serves it when built and
  explains how to build it otherwise.
- **Python dunders stay literal in Markdown** (`protectDunders`).
  Underscore-bold (`__x__`) is unsupported; use `**x**`.

- **Token transport:** `GIT_CONFIG_COUNT/KEY_0/VALUE_0` →
  `http.https://github.com/.extraheader: AUTHORIZATION: basic …`. This is
  env-only (nothing persisted) and scoped to github.com. The URL and argv stay
  token-free.
- **Phase 2 logic lives in `knowledge.py`**, not `vault.py`, to keep the modules
  small. Both are transport-independent.
- **Kroki is used only when `mmdc` is missing**, not when `mmdc` reports a
  syntax error. Syntax errors go back to the client to fix.
  `REPORECALL_KROKI_URL` allows a self-hosted Kroki (keeps diagrams private).
- **`REPORECALL_PUPPETEER_CONFIG`** is passed to `mmdc -p`. It's needed for
  `--no-sandbox` in the Phase 4 Docker image.
- **Resume PDFs need absolute paths** and are copied as `resume.pdf`. Phase 4
  remote mode must disable path input.
- **Note filenames are enforced** (`YYYY-MM-DD_<lowercase-slug>.md`, valid date)
  so the viewer can sort by date.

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
- `mmdc` isn't installed globally on this machine. The Phase 2 verification
  used a temporary install. To render from a real client, install it
  (`npm install -g @mermaid-js/mermaid-cli`, Node 22 via nvm) and add its bin
  directory to the MCP config's `env.PATH`.
- Git repo initialised on `main`; Phase 1 is the initial commit.
