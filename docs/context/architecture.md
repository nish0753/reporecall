# Architecture Context

## Stack

| Layer              | Technology                                         | Role                                                        |
| ------------------ | -------------------------------------------------- | ----------------------------------------------------------- |
| Language / runtime | Python 3.11+, managed with `uv`                    | Backend, MCP server, harness                                |
| MCP framework      | Official `mcp` SDK 2.x (`MCPServer`)               | Exposes tools over stdio (Phase 1) and streamable-http (Phase 4) |
| Models             | Pydantic 2                                         | Manifest schema and tool input validation                   |
| Git                | GitPython (system `git`)                           | Shallow clone, fetch, incremental diff                      |
| Parsing            | Python `ast`; regex for JS/TS                      | Symbols, entry points, imports, call edges                  |
| Diagrams           | `mmdc` (mermaid-cli); opt-in Kroki fallback (`httpx`) | Mermaid → PNG                                          |
| PDF                | `pypdf`                                            | Resume text extraction                                      |
| Web API (Phase 3)  | FastAPI + `watchdog` + SSE                         | Vault viewer API and live events                            |
| UI (Phase 3)       | React + Vite + Tailwind CSS                        | Vault viewer                                                |
| Cloud (Phase 4)    | Supabase (Postgres, Auth, Storage, Realtime)       | Multi-user storage, auth and realtime                       |
| Hosting (Phase 4)  | Vercel (UI), Render or HF Spaces (remote MCP, Docker) | Free-tier deployment                                     |

## System Boundaries

- `src/reporecall/storage/` owns all vault reads and writes and path validation.
  Nothing else touches vault files directly.
- `src/reporecall/harness/` holds the deterministic work: cloning and diffing
  (`cloner.py`), source parsing and the manifest model (`parser.py`,
  `models.py`), and diagram rendering (Phase 2). It never writes to the vault
  itself; callers persist its results through `StorageBackend`.
- `src/reporecall/knowledge.py` holds the Phase 2 tool logic (`render_diagram_png`,
  `ingest_resume`) over a `StorageBackend`. `harness/diagrams.py` and
  `harness/resume.py` do the deterministic rendering and extraction.
- `src/reporecall/vault.py` holds tool logic as plain functions over a
  `StorageBackend`, independent of any transport. This is what tests call.
- `src/reporecall/mcp_server.py` only wires MCP: it registers tools, turns domain
  errors into `ToolError`, and picks the transport.
- `src/reporecall/prompts/` holds the contracts returned to the MCP client
  (`vault_contract.md`, `resume_contract.md`). Handbook and notes conventions
  are in the server `INSTRUCTIONS` (`mcp_server.py`).
- `src/reporecall/web_server.py` is the read-only HTTP and SSE API over
  `StorageBackend`. `web/parsing.py` turns vault Markdown into structured
  steps, Q&A and cross-question entries. `web/watcher.py` (local only) maps
  watchdog events to `{event, space, folder, filename, timestamp}` and fans
  them out to SSE clients. The CLI is `reporecall ui`.
- `ui/` is the React frontend. It never writes; all data comes from the API.
- `supabase/` (Phase 4) holds SQL migrations.

## Storage Model

- **Vault (via `StorageBackend`)**: `<space>/<folder>/<relative path>`. Spaces
  are fixed: `projects`, `resume`, `handbooks`, `notes`. A folder is one
  repo, resume or topic. In `notes`, files sit directly under the space
  (folder `""`). Relative paths may contain subfolders (`02_workflows/x.md`,
  `diagrams/hld.png`).
  - Local: `~/.repo-vault/`, or the directory in `REPORECALL_VAULT_DIR`.
  - Cloud (Phase 4): Supabase tables `folders`, `documents` and
    `revision_notes`, plus the private bucket `vault-assets`.
- **Manifest**: `projects/<repo>/manifest.json`, read and written through
  `get_manifest` / `save_manifest`. It holds the repo URL, branch,
  `last_commit_sha`, entry points, and per-file symbols, imports and calls.
- **Clone cache**: `<vault>/.clones/<repo>/`. It is a local working copy used for
  parsing and `get_code_slice`. It is not vault content and not part of
  `StorageBackend`; it can be deleted, and the next ingest re-clones.

## Auth and Access Model

- Phases 1–3: single local user; the stdio server runs as that user.
- Phase 4: Supabase email auth. Each MCP request carries
  `Authorization: Bearer <token>`. The server looks up the token's hash in
  `mcp_tokens`, resolves `user_id`, and binds `SupabaseStorageBackend(user_id)`.
  Every table has RLS `user_id = auth.uid()`.

## Security and Data Handling

- Secrets (Supabase keys, Phase 4) come from environment variables and are never
  committed. MCP tokens are stored only as hashes.
- Vault paths are validated: no absolute paths, no `..`, no null bytes, and only
  the 4 known spaces. `get_code_slice` can only read files inside the named
  repo's clone.
- Resumes contain personal data. They stay in the user's vault, and nothing is
  sent to third parties except as noted below.
- `GITHUB_TOKEN` (optional) is passed to git only as env-scoped config
  (`GIT_CONFIG_*` → `http.https://github.com/.extraheader`). It never appears
  in clone URLs, argv, `.git/config`, `manifest.json` or logs, and it is
  scrubbed from error messages. Git credential prompts are always disabled.
- The viewer binds to `127.0.0.1` and rejects foreign `Host` headers
  (DNS-rebinding protection). `--host` other than localhost prints a warning
  and disables the host check.
- Diagram source leaves the machine only when `mmdc` is missing **and**
  `REPORECALL_ALLOW_KROKI_FALLBACK=true`. Otherwise rendering fails with
  install instructions.
- `ingest_resume` reads local PDF paths. That's acceptable for the local stdio
  server only; the Phase 4 remote server must disable path mode (text only).
- Resumes are never uploaded through RepoRecall. The user shares the resume
  in their AI client, which passes the text to `ingest_resume`. Resume notes
  and practice Q&A reach the vault only with the user's consent, as the resume
  contract's Consent section requires.
- Phase 4 cloud keeps no clone cache. Ingest clones into a temporary
  directory, analyses the repo, writes notes and the manifest, then deletes
  the clone. Code refs in the cloud UI are GitHub links pinned to
  `last_commit_sha`, with no inline snippets.

## Invariants

1. The backend never calls an LLM API.
2. All vault reads and writes go through `StorageBackend`. No tool or server
   module opens vault paths directly.
3. Code context returned to the client comes from deterministic parsing or exact
   source lines, never from guesses. Line numbers are 1-based and match the
   clone at `last_commit_sha`.
4. Tool logic (`vault.py`) does not depend on the transport, so the same
   functions serve stdio, HTTP and tests.
5. `harness/` modules don't import `storage/`. Persisting results is the
   caller's job.
6. Secrets (`GITHUB_TOKEN`) are never written to the vault, the clone cache or
   any message returned to the client.
7. No vault content goes to a third-party service unless the user opted in
   (currently only the Kroki fallback).
8. The viewer is read-only. Only MCP tools write to the vault.
