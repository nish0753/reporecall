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
| Cloud (Phase 7)    | Supabase (Postgres + RLS, Auth, Storage, Realtime broadcast); `httpx` to its REST APIs; `@supabase/supabase-js` in the UI | Multi-user storage, accounts and realtime |
| Remote auth        | `mcp` SDK OAuth server (`OAuthAuthorizationServerProvider`)  | OAuth 2.1 + DCR + PKCE for chatbots; manual `rr_` tokens |
| Hosting (Phase 5)  | Google Cloud Run (one Docker service, `us-central1`); Secret Manager | MCP + `/login` + viewer on one HTTPS origin |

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
- `supabase/migrations/` holds the Supabase SQL migrations (`<14-digit version>_<name>.sql`,
  created with `supabase migration new`); `supabase/config.jsonc` is the CLI project file.
- Cloud modules (Phase 4 design; Phase 5 on InsForge; Phase 7 on Supabase):
  - `storage/gateway.py`: the `VaultGateway` protocol (select, insert, upsert,
    update, delete on a table; upload, download, list in the bucket) and
    `HttpSupabaseGateway` over `/rest/v1` (PostgREST) and `/storage/v1`,
    authenticated with the secret key on the `apikey` header (Supabase refuses
    secret keys as a Bearer token). Bucket listing and usage go through the
    `vault_objects(prefix)` RPC, because Storage's list API is one level deep.
    Signed URLs last 3600 s. Tests use an in-memory fake gateway.
  - `storage/cloud.py`: `CloudStorageBackend(gateway, user_id)`, which
    implements `StorageBackend` on top of the gateway. It passes the same
    contract tests as `LocalStorageBackend`.
  - `oauth.py`: `RepoRecallOAuthProvider` (clients, codes and tokens through
    the gateway), `SupabaseIdentity` (sign-in, sign-up, email code over Supabase Auth
    REST with the publishable key), `LoginRequestSigner` (pending authorization requests as signed,
    expiring blobs, so any instance can finish a login) and the `/login` page.
  - `remote.py`: the hosted app. The SDK mounts discovery, `/register`,
    `/authorize`, `/token` and `/revoke`; its bearer middleware asks the
    provider, which returns `AccessToken(subject=user_id)`. The tools resolve
    the storage backend for each call from `get_access_token()`. It also serves
    `ui/dist` at `/` and `/api/app-config` (Supabase URL, publishable key, MCP URL),
    plus `/health/db`, a one-query probe that a daily Cloud Scheduler job pings so the
    free project isn't paused for inactivity.
    CLI: `reporecall serve`.
  - `ui/src/data/`: the UI's data sources. `local.ts` uses the FastAPI `/api`
    and SSE; `cloud.ts` uses supabase-js queries through RLS, signed asset
    URLs and the private `vault:<user id>` broadcast topic. The session lives in
    localStorage on the viewer's origin. Cloud mode turns on when the build has
    `VITE_SUPABASE_URL` or `/api/app-config` answers (the local
    viewer returns 404 there).
  - `ui/src/lib/parsing.ts`: a TypeScript port of `web/parsing.py` for cloud
    mode. Shared fixtures (`tests/fixtures/parsing/*.md` with the expected
    JSON produced by the Python parser) keep the two implementations equal.

## Storage Model

- **Vault (via `StorageBackend`)**: `<space>/<folder>/<relative path>`. Spaces
  are fixed: `projects`, `resume`, `handbooks`, `notes`. A folder is one
  repo, resume or topic. In `notes`, files sit directly under the space
  (folder `""`). Relative paths may contain subfolders (`02_workflows/x.md`,
  `diagrams/hld.png`).
  - Local: `~/.repo-vault/`, or the directory in `REPORECALL_VAULT_DIR`.
  - Cloud: Supabase tables `folders`, `documents` and
    `revision_notes`, plus the private bucket `vault-assets`. Every row
    carries `user_id`.
    - `folders`: one row per `(user_id, space, name)`. The flat `notes` space
      uses a single folder row with `name = ''`. A project's manifest is stored
      in `manifest_json`, and `repo_url` / `last_commit_sha` are copied from it.
    - `documents`: text files (`.md .txt .json .csv .html`), one row per `(folder_id, filename)`. The
      filename is the relative path and may contain subfolders
      (`02_workflows/login.md`).
    - `revision_notes`: one row per cross-question exchange. The backend renders
      `04_cross_questions.md` from these rows in the same
      `## [<UTC ISO>] <step_ref>` format, so `read_vault` and the parsers see the
      same document as locally. An append inserts one row, which makes it atomic.
    - `vault-assets`: binary files at `{user_id}/{space}/{folder or _}/{path}`
      (`diagrams/hld.png`, `attachments/paper.pdf`). The UI lists them with the
      storage API (RLS scopes the listing to the user) and reads them through signed
      URLs; `get_download_url` hands out the same signed URLs (1 hour).
- **Attachments (Phase 6)**: `attach_file_from_url` stores binaries at
  `<space>/<folder>/attachments/<name>`; in flat `notes` they sit at the top level,
  dated like notes. Allowed types are a fixed list (documents, images, audio/video,
  text, html). 25 MiB per file; the hosted server caps each user's bucket at 250 MiB.
- **Manifest**: `projects/<repo>/manifest.json`, read and written through
  `get_manifest` / `save_manifest`. It holds the repo URL, branch,
  `last_commit_sha`, entry points, and per-file symbols, imports and calls.
- **Clone cache**: `<vault>/.clones/<repo>/`. It is a local working copy used for
  parsing and `get_code_slice`. It is not vault content and not part of
  `StorageBackend`; it can be deleted, and the next ingest re-clones.

## Auth and Access Model

- Phases 1–3: single local user; the stdio server runs as that user.
- Cloud (Phase 7, Supabase): an account is a Supabase Auth user (email and password,
  confirmed with a 6-digit email code). Users create the account first, then
  connect a chatbot to it.
  - **Chatbots (OAuth 2.1):** the client discovers
    `/.well-known/oauth-protected-resource/mcp` and
    `/.well-known/oauth-authorization-server`, registers itself (DCR) and
    sends the user to `/authorize`, which redirects to `/login` with a signed,
    15-minute request blob. `/login` shows which client is asking and where it
    returns, checks the user against Supabase Auth (or signs them up and checks
    the code), then stores a single-use code (SHA-256 only, 5 minutes) and
    redirects back. `/token` checks PKCE, claims the code by deleting it, and
    issues an `rr_` access token (1 hour) and refresh token (30 days), both
    stored as hashes in `mcp_tokens` with `kind`, `client_id` and `expires_at`.
    Refresh rotates both. `/revoke` drops the client's whole grant for that
    user.
  - **Manual tokens:** `mcp_tokens` rows with `kind = 'manual'`. The UI makes
    them (32 random bytes, `rr_` prefix), stores only the SHA-256 and shows
    the token once. Users may insert only `token_hash` and `label`, so they
    can't mint OAuth-kind tokens.
  - Every MCP request carries `Authorization: Bearer rr_…`. The provider looks
    up the hash, rejects refresh and expired tokens, and returns the owner,
    which binds `CloudStorageBackend(user_id)` for that call.
  - RLS: `user_id = auth.uid()`. On `folders`, `documents` and
    `revision_notes` users have SELECT only, so the viewer stays read-only. On
    `mcp_tokens` they have SELECT, DELETE and a column-limited INSERT.
    `oauth_clients` and `oauth_codes` have no grants for users at all.
  - Tables aren't exposed to the Data API by default, so the migration revokes
    everything and grants each role exactly what it needs.
  - The server uses the Supabase secret key (service role), which bypasses RLS
    (verified live). That's why `CloudStorageBackend` and the provider scope
    every query by `user_id` themselves.
  - Storage: users can SELECT `vault-assets` objects only under their own
    `<user id>/` prefix. There is no user write policy, and Storage refuses
    uploads that no policy allows, so only the server writes.
  - Realtime: triggers (`private.notify_vault_change`, security definer) call
    `realtime.send(..., private => true)` with `{table, space, folder, filename}`
    (no content) on `vault:<user id>`. A SELECT policy on `realtime.messages`
    lets users receive only their own topic; there is no INSERT policy, so
    clients can't publish.
  - Privileged functions live in the unexposed `private` schema; the only
    public function is `vault_objects`, which is security invoker.

## Security and Data Handling

- Secrets (the Supabase secret key) come from the environment or Secret Manager
  and are never committed. MCP tokens and OAuth codes are stored only as hashes.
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
  - Every cloud ingest is a full parse. If `ls-remote` shows that the head
    still equals `last_commit_sha`, the server skips the clone.
  - The remote `get_code_slice` still lets the client check each `file:line`.
    It reads the one file at `last_commit_sha` from
    `raw.githubusercontent.com` (no clone), using the same path validation.
- The cloud accepts public GitHub repos only. A server-wide `GITHUB_TOKEN` would
  let every user read the repos that token can see, so the remote server
  ignores it. Private repos remain a local feature.
- `SUPABASE_SECRET_KEY` lives only in Secret Manager and the Cloud Run
  environment. Locally it sits in the git-ignored `.env.local`, which
  `.dockerignore` and `.gcloudignore` also exclude. The UI gets only the
  Supabase URL and publishable key; a secret key wouldn't work in a browser anyway.
- The `/login` page sends `X-Frame-Options: DENY`, a strict CSP and
  `Cache-Control: no-store`. Passwords pass through the server to Supabase Auth and
  are never stored or logged. httpx request logs are off on the server because
  their URLs carry user ids.

- Phase 6 attachments:
  - `harness/fetch_url.py` is the only fetch of a caller-chosen URL. HTTPS on 443
    only, every resolved address must be public (IPv4 embedded in IPv6 included), the
    connection is pinned to the checked IP (Host header + SNI keep TLS verification),
    redirects are re-checked per hop (max 3), env proxies are ignored, and the byte cap
    and a 60 s deadline are enforced while streaming.
  - The stored name comes from the tool's `filename` argument, never the URL or headers.
  - The viewer renders inline only png/jpg/jpeg/gif/webp/svg/pdf. Everything else,
    HTML included, is served as `application/octet-stream` + `attachment` with a
    sandboxing CSP, and the UI only offers a Download button (cloud text documents are
    saved as a Blob). Stored markup never runs on the viewer's origin.
  - `read_vault` doesn't return `.html` as text, to keep pages out of the model's context.
  - `save_document` refuses `projects/<repo>/manifest.json`; only `ingest_repo` writes it.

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
8. The viewer is read-only. Only MCP tools write to the vault. In the cloud,
   RLS enforces this: users have SELECT only on vault tables.
9. `CloudStorageBackend` scopes every query and bucket path to its
   `user_id`. No code path reads vault data without that scope.
10. `web/parsing.py` and `ui/src/lib/parsing.ts` produce the same output for
    the shared fixtures.
