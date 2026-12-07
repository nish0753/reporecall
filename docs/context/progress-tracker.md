# Progress Tracker

Update this file after every meaningful implementation change.

## Current Phase

- Phases 1 and 2 are complete. Phase 3 has not started.

## Current Goal

- Phase 3: a real-time vault viewer (FastAPI + watchdog SSE + React/Vite/Tailwind).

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

## In Progress

- None.

## Next Up

- Phase 3, unit 1: `web_server.py` read-only API (`/api/vault/tree`,
  `/api/vault/file` with workflow step parsing, `/api/vault/assets/...`) and
  `reporecall ui`.
- Phase 3, unit 2: watchdog → SSE `/api/events` (target ≤200 ms).
- Phase 3, unit 3: the `ui/` React app (shell, tree, Markdown, step cards, Q&A
  cards, 5-Min Revise).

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
