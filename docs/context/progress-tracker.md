# Progress Tracker

Update this file after every meaningful implementation change.

## Current Phase

- Phases 1–4 are committed and pushed to GitHub (`nish0753/reporecall`). Phase 5
  (InsForge + OAuth + Cloud Run) is built and verified live; unit 6 (connecting
  real chatbots) needs the user's own accounts.

## Current Goal

- Phase 5: the cloud backend runs on InsForge (project `reporecall`,
  ap-southeast), with an OAuth 2.1 login so any chatbot that supports remote MCP
  can connect (account first, then connect), all hosted on one Cloud Run
  service.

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

- Phase 4, units 1–4 (2026-12-07):
  - `supabase/migrations/001_init.sql`:
    - RLS on every table; vault tables are SELECT-only for users;
    - a composite `(folder_id, user_id)` FK stops cross-user rows;
    - the private `vault-assets` bucket with an owner-prefix policy;
    - Realtime publication.
  - `storage/supabase_gateway.py` (protocol plus `httpx` PostgREST/Storage
    client; the service key is scrubbed from errors) and
    `storage/supabase.py`. `StorageBackend.append_revision_note` with the
    shared formatter in `storage/revision.py`: local appends Markdown, cloud
    inserts rows, and both render the same `04_cross_questions.md`.
  - Remote MCP (`remote.py`, `reporecall serve`):
    - the SDK bearer middleware with `SupabaseTokenVerifier` (`rr_` tokens,
      SHA-256 lookup, `last_used_at` at most hourly);
    - per-call `SupabaseStorageBackend` from `get_access_token()`;
    - stateless JSON streamable-http and `/healthz`.
    `mcp_server.ServerMode` separates local from cloud: ephemeral-clone ingest
    (skipped when the remote head is unchanged), `get_code_slice` from
    `raw.githubusercontent.com` at `last_commit_sha`, and a text-only resume.
  - `Dockerfile` (python 3.11-slim, git, Debian Chromium, Node 22,
    mermaid-cli 12, uv, uid 1000, `$PORT` defaulting to 7860), `.dockerignore`
    and `docker/puppeteer.json`.
  - Tests: 146 Python. Static migration and Dockerfile checks; the storage
    contract run against both backends; user isolation and a check that every
    gateway call is user-scoped; `MockTransport` request shapes; the tool chain
    on Supabase. A real uvicorn and SDK client over HTTP prove 401s and that
    each token writes only to its owner.
  - Not verified: the migration against a real Postgres, the Docker build
    (there's no Docker here), and live Supabase. All are covered by the
    deployment checklist.

- Phase 4, units 5–7 (2026-12-07):
  - `ui/src/data/` (`DataSource`; `local.ts` is the old fetch/SSE code, `cloud.ts`
    is supabase-js).
    - Cloud tree from paged `folders`, `documents` and `revision_notes` selects.
    - `04_cross_questions.md` is rendered from rows (`renderCrossQuestions`
      mirrors `storage/revision.py`).
    - Assets use cached signed URLs (`useAssetUrl`).
    - Realtime `postgres_changes` is filtered to the user; unknown folders
      trigger a `tree_changed` reload.
  - `lib/parsing.ts`: a TypeScript port of `web/parsing.py`.
    `tests/fixtures/parsing/` (7 cases, `expected.json` from Python) is
    checked by pytest and vitest.
  - Cloud shell (lazy-loaded, so the local bundle has no supabase-js):
    - Sign-in / sign-up.
    - Connect AI modal: create, list and revoke tokens; the token is shown
      once; snippets for Claude Code, Claude Desktop (`mcp-remote`), Cursor
      and Gemini CLI.
    - TopBar shows the account and "Realtime Connected"; cloud code pills are
      GitHub links.
  - `docs/deployment.md` (Supabase → Hugging Face Spaces or Render → Vercel →
    a 7-step verification); README and CLAUDE.md updated.
  - Checks:
    - 147 Python tests and 19 vitest; `npm run build` (tsc 7) is clean.
    - The local headless-Chrome e2e on the rebuilt UI passes all 8 checks
      with no console errors (badge 4 ms after the write).
    - A cloud-mode smoke test (dummy Supabase) rendered sign-in, sign-up, the
      app shell and the Connect AI modal with no page errors.
  - **Not verified live:** Supabase queries, RLS, Realtime and signed URLs
    against a real project, plus the Docker build. Run `docs/deployment.md`
    step 4.

- Local Connect AI (2026-12-07):
  - `connect.py` and `GET /api/connect` return the stdio launch settings.
  - `LocalConnectModal` gives Claude Code, Claude Desktop, Cursor and Gemini CLI
    configs, shell-quoted.
  - `ConfigTabs` and `Modal` are shared with the cloud dialog.
  - Reason: the user expected the button in local mode too.

## Phase 5 (2026-12-07): done

Units 1–5 are complete; each ended with tests green (Python 162, vitest 24, lint clean).

1. **InsForge schema** (`migrations/20261207150520_init-vault.sql`, fixed by
   `20261207151030_fix-vault-notify.sql`):
   - tables `folders`, `documents`, `revision_notes`, `mcp_tokens` (now with
     `kind`, `client_id`, `scopes`, `expires_at`), `oauth_clients`, `oauth_codes`;
     refresh tokens are `mcp_tokens` rows, so no separate table;
   - RLS, private bucket `vault-assets` with path-scoped SELECT, and restrictive
     policies that block user writes to the bucket;
   - `vault:<user id>` realtime channel with triggers and channel RLS.

   Verified live with two throwaway users:
   - The admin key bypasses RLS.
   - Users see only their own rows.
   - Users can't write vault tables, mint OAuth-kind tokens, read OAuth tables,
     read another user's assets or plant files in another user's prefix.
2. **Gateway:** `storage/gateway.py` (`VaultGateway`, `HttpInsForgeGateway`) and
   `storage/cloud.py` (`CloudStorageBackend`). The tool chain was verified live:
   documents, cross-questions, PNG round trip (download follows the CDN
   redirect), and realtime messages published.
3. **OAuth:** `oauth.py`, wired in `remote.py`. Discovery, DCR, PKCE, a signed
   login request, `/login` with sign-in / sign-up / email code, single-use codes,
   rotating tokens and grant revocation. Verified live by running
   `reporecall serve` against InsForge: register → authorize → login → token →
   tool call; wrong password rejected; sign-up asks for the code.
4. **UI on `@insforge/sdk`:** sign-up first, email code, vault, realtime, and a
   Connect AI dialog (server URL, per-chatbot steps, connected apps with
   Disconnect, and personal tokens under a disclosure). Config comes from
   `/api/app-config` at runtime. supabase-js is removed. Verified live in
   headless Chrome: sign-in, vault, cross-questions, "Realtime Connected", and
   the connected app listed.
5. **Cloud Run:** a UI build stage in the `Dockerfile`; `.gcloudignore`
   and `.dockerignore` exclude `.insforge/` and `.env*`; the admin key is in
   Secret Manager (`insforge-api-key`). The service is `reporecall` in
   `us-central1` (`asia-southeast1` refused it: "quota exceeded"), at
   https://reporecall-782729728992.us-central1.run.app. `docs/deployment.md` is
   rewritten. Verified live on the deployed URL:
   - OAuth discovery, DCR, and login redirecting to claude.ai's callback;
   - `read_vault`, `ingest_repo` (markupsafe: 12 files, 100 symbols),
     `get_code_slice` from GitHub raw, and `render_diagram_png` (Chromium in
     the container);
   - the viewer and `/api/app-config` (public values only).
   - `/healthz` is swallowed by Cloud Run's front end, so `/health` was added.

## UI restyle (2026-12-07): done

- Asked for by the user: friendlier, more professional, light and warm, a dark mode, and
  larger type.
- Warm cream/terracotta palette with a dark twin, behind a `system → light → dark` toggle
  (`ThemeToggle`, `lib/theme.ts` with tests, no-flash script in `index.html`).
- Bundled Figtree + JetBrains Mono (fontsource). Base size is 16px; Markdown has
  line-height 1.75.
- Roomier cards, modals and the sign-in screen. The OAuth `/login` page uses the same
  palette and follows `prefers-color-scheme`.
- Checked by screenshots in both themes, local and cloud mode. See `ui-context.md`.

## Phase 6 (2026-12-08): file attachments, built (not yet committed or deployed)

Built from the user's spec (written against `6e759ba`). Units, in order, each verified on
its own:

1. **Text formats in `save_document`:** `.md .txt .json .csv .html`, a 2 MiB cap, and
   notes filenames `YYYY-MM-DD_<slug>.<ext>` for those suffixes.
2. **Viewer serving:** HTML (and every other non-inline type) is download-only; the regression
   test pins this.
3. **Tool text:** `save_document` docstring + `INSTRUCTIONS`.
4. **`harness/fetch_url.py`:** an SSRF-guarded HTTPS fetcher with a table test. No tool yet.
5. **`attach_file_from_url`** tool with per-file cap and cloud quota.
6. **`get_download_url`:** `gateway.object_url` and the tool.
7. **UI:** a download card for non-viewable files, and bucket attachments in the cloud tree.

Decisions (spec left these to the implementer):
- `read_vault` returns `.csv` as text but not `.html`: an HTML dump is stored and
  downloadable, but a stray `read_vault` won't pull 2 MiB of markup into the model's context.
- Viewer: only png/jpg/jpeg/svg/pdf render inline (as before). Everything else, `.html`
  included, is `application/octet-stream` + `Content-Disposition: attachment`, whatever
  `?download=` says. In cloud mode, HTML saved with `save_document` is a `documents` row;
  the UI downloads it as a Blob and never renders it.
- Attachments go to `<space>/<folder>/attachments/<filename>`; in the flat notes space they
  sit at the top level and must match the dated-notes pattern, because flat listings drop
  any path with a `/`.
- Attachment types are an allowlist (documents, images, audio/video, text, html); no
  archives or executables, so an injected prompt can't plant a binary for the user to run.
- `attach_file_from_url` runs in both modes with the same SSRF guard: per-file cap 25 MiB,
  and on the hosted server a 250 MiB bucket quota per user, with the headroom given in
  the error. A local vault has no quota.
- `get_download_url`: cloud bucket files get the InsForge signed CDN URL (TTL measured live
  at 1 h, stated in the tool's reply); cloud text documents and local files get the viewer
  link / local file path instead.
- Found while building (beyond the spec): allowing `.json` would have let `save_document`
  overwrite `manifest.json`, so that's refused; the cloud viewer's tree didn't list bucket
  files at all (a fifth gate), so it now lists them via the storage API.

Verification:
- Python 265 passed (incl. a 28-case SSRF table, the HTML-as-attachment regression test,
  and a hosted-server test that the metadata IP is refused), vitest 30, lint/format clean.
- Live against InsForge: a real fetch (python.org PNG) through the pinned connection,
  usage grew by exactly its size, the signed URL returned identical bytes, and a user-token
  bucket listing returned only that user's keys even without a prefix.
- Headless Chrome: local and cloud viewers list attachments, show images, show CSV
  verbatim, and save HTML/MP3 through Download without navigating or rendering.

## UI: mobile, collapsible sidebar, polish (2026-12-08): done

- Asked for by the user: mobile friendly, a way to minimise the sidebar, more polished.
- `lib/layout.ts` (+ tests) and `hooks/useSidebar.ts`: docked sidebar on ≥1024px that
  collapses to a 64px rail (top-bar toggle or ⌘/Ctrl+B, remembered in localStorage);
  below that, a slide-in drawer that closes on selection, scrim, Esc or X.
- Top bar shrinks to icon buttons on phones; dialogs become bottom sheets; tables scroll
  in their own rounded frame (wrapped in `Markdown.tsx`), code blocks scroll, long words
  wrap; roomier sidebar rows with an accent marker; chevron breadcrumbs.
- Verified in headless Chrome at 390×844 and 1366×860, both themes, local and live cloud:
  no horizontal overflow; drawer, rail, shortcut and persistence all behave.

## Landing page (2026-12-08): done

- Asked for by the user: a professional front page that explains what RepoRecall is and how
  it works, and that asks visitors to sign up or sign in before connecting.
- `cloud/Landing.tsx`: nav, hero with an HTML/CSS product illustration, four steps, eight
  features, privacy points, supported chatbots (plain text), FAQ, final CTA, footer.
  Content is factual (no invented numbers, testimonials or prices).
- `lib/authRoute.ts` (+ tests): `#/signup` / `#/signin` show the auth card (with "Home"),
  anything else the landing page; vault deep links go to sign-in and survive it.
- Connect is gated: every connect CTA leads to sign-up, the server URL appears only after
  sign-in, and a newly verified account opens Connect AI straight away. The empty vault
  also offers "Connect your AI".
- Verified live (local server on InsForge) in headless Chrome at 1366px and 390px, both
  themes: no overflow; Get started → sign-up, Home → landing, Sign in → sign-in, browser
  Back, and a deep link → sign-in → that document.

## Housekeeping (2026-12-08)

- Deleted the 4 `rr-probe-*@example.com` test accounts: their 4 bucket files by API
  first, then the users (their folders, documents, cross-questions and 7 tokens cascaded).
  1 non-probe account remains; no orphaned rows.
- The user decided not to keep RepoRecall open source for now. The landing page no longer
  claims it or suggests self-hosting (FAQ, privacy copy, footer link removed). The GitHub
  repo's visibility has to be changed by the user (no `gh` CLI here); there's no LICENSE
  file, so the code isn't licensed for reuse.

## UI polish: hover lift and sign-out confirmation (2026-12-08): built, not committed

- `.lift` cards (lift, 1.02 scale, cursor-following glow), button press, modal animation,
  all off on touch and with reduced motion; `lib/spotlight.ts` + tests.
- Sign out opens a confirmation dialog, then goes to the landing page (the vault hash is
  cleared so it doesn't land on "sign in").
- Checked live in headless Chrome against Supabase (light and dark, landing page, cancel
  keeps the session, sign-out survives a reload); 271 Python and 35 UI tests, lint clean.

## Phase 7 (planned 2026-12-08): move the cloud backend from InsForge to Supabase

Why: InsForge's cloud is winding down. Project `reporecall` was paused on 2026-12-08 and
"can no longer be restored on any plan"; only a database backup download is offered. The
hosted site (Cloud Run) still serves, but sign-in, the viewer and every MCP tool fail.
Local mode is unaffected. Decision (user): move to Supabase.

What stays the same: tool logic, `StorageBackend`, the `VaultGateway` protocol, the table
layout, RepoRecall's own OAuth server and `rr_` tokens, the viewer UI, Cloud Run.

Units, in order (each ends with tests green):

1. **Schema** `supabase/migrations/<ts>_init.sql`: port the InsForge SQL. Same tables,
   RLS and grants; storage policies use `bucket_id`/`name`; the private bucket is
   created in SQL; realtime uses `realtime.send(..., private => true)` with a SELECT
   policy on `realtime.messages` for `realtime.topic() = 'vault:' || auth.uid()`;
   `vault_objects(prefix)` RPC (key + size, recursive) because Storage's list API is one
   level deep. Remove `migrations/` (InsForge-only; kept in git history).
2. **Gateway** `HttpSupabaseGateway` (`/rest/v1`, `/storage/v1`, secret key in the
   `apikey` header, scrubbed from errors): signed URLs with our own TTL, usage and listing
   through the RPC. Same contract tests as the fake.
3. **Identity** `SupabaseIdentity` (GoTrue `/auth/v1`: password grant, signup, `verify`
   with the 6-digit code). `/login` page unchanged.
4. **Viewer** on `@supabase/supabase-js`: same queries, bucket listing via the RPC, a
   private broadcast channel per user, `verifyOtp` for the sign-up code. Sessions live in
   localStorage, which also closes the third-party-cookie open question.
5. **Server + deploy:** env `SUPABASE_URL`, `SUPABASE_SECRET_KEY` (Secret Manager),
   `SUPABASE_PUBLISHABLE_KEY`; a `/health/db` endpoint and a daily Cloud Scheduler ping so
   the free project isn't paused for inactivity; redeploy; `docs/deployment.md`.
6. **Data:** recreate the one real account by signing up again, then import its folders,
   documents and cross-questions from the InsForge backup, remapped to the new user id.
   Tokens and connected chatbots are not migrated (reconnect once). Bucket files
   (diagram PNGs, attachments) are probably not in the backup.
7. **Docs:** architecture, project overview, CLAUDE.md, code standards, landing copy if
   it names the backend.

Live verification at the end (as in Phase 5): two throwaway users for isolation (rows,
bucket, realtime), the OAuth chain from a real client, then delete them.

## In Progress

- Phase 7, built offline so far (271 tests, lint clean); live checks wait for project access:
  - Unit 1: `supabase/migrations/20261208072537_init_vault.sql` (CLI-created; `supabase/`
    from `supabase init`). Explicit grants (new projects don't expose tables to the Data
    API), trigger/helper functions in a `private` schema, `vault_objects` RPC (security
    invoker), private `vault:<uid>` broadcast topic. `migrations/` (InsForge) removed;
    `tests/test_migration.py` retargeted.
  - Unit 2: `HttpSupabaseGateway` (`apikey` header only; Storage 400/`not_found` is
    "missing"; signed URLs 3600 s; listing and usage through the RPC).
    `tests/test_supabase.py` (was `test_insforge.py`).
  - Unit 3: `SupabaseIdentity` (`/auth/v1/token`, `/signup`, `/verify` type `email`; an
    already-registered email is refused instead of waiting for a code that never comes).
  - Unit 5 (server half): `SUPABASE_URL` / `SUPABASE_SECRET_KEY` /
    `SUPABASE_PUBLISHABLE_KEY`, app-config keys `supabaseUrl` / `supabasePublishableKey`,
    `/health/db` for the keep-alive.
  - Applied live (2026-12-08) through the dashboard SQL Editor on project
    `uajfsubnxfpisuuedmrz` (Americas). Not yet recorded in the CLI's migration history:
    run `supabase migration repair --status applied 20261208072537` after `supabase link`.
  - Verified live: 27/27 isolation checks with two throwaway users (rows, writes, tokens,
    OAuth tables, bucket read/sign/upload, RPC) and 14/14 with RepoRecall's own gateway +
    identity (sign-in, wrong password, existing email, documents, cross-questions, PNG
    round trip, usage, signed URL, missing objects). Probe users deleted; no rows left.
  - Unit 4: viewer on `@supabase/supabase-js` 2.120.0 (pinned; `@insforge/sdk` removed).
    Config keys `supabaseUrl` / `supabasePublishableKey` (`VITE_SUPABASE_*` for builds);
    session from `getSession` + `onAuthStateChange`; sign-up switches to the code step when
    no session comes back and refuses an already-registered email; `verifyOtp` type
    `email`; bucket listing via the RPC; realtime on a private channel after
    `realtime.setAuth()`. Verified live in headless Chrome against `reporecall serve` on
    Supabase: sign-in, document, "Realtime Connected", a server-side cross-question shown
    about 1 s later with "Just Added", session kept across reload, image from a signed URL,
    Connect AI with the server URL, no app errors (only the old favicon 404).
  - Unit 7: docs (architecture, overview, code standards, workflow rules, CLAUDE.md,
    README, `docs/deployment.md` rewritten for Supabase).
  - Unit 5 (2026-12-08): committed `ee02845`, pushed, deployed `reporecall-00006` with
    `SUPABASE_*` env and secret `supabase-secret-key` (InsForge env/secret removed from the
    service; the `insforge-api-key` secret itself is still in Secret Manager, unused).
    Verified: `/health`, `/health/db`, 401 on `/mcp`, OAuth discovery, app-config holds no
    secret. Cloud Scheduler `reporecall-keepalive` (06:17 UTC daily) → `/health/db`; a manual
    run reached the service with 200.
  - Unit 6: the user's account (confirmed through the email link before the template was
    fixed) received 4 folders and 18 documents from the InsForge backup; 0 cross-questions
    existed. Diagram PNGs are gone (backup had metadata only).
  - Auth email: SMTP was already Gmail; set by the user in the dashboard: Site URL = the
    Cloud Run URL, OTP length 6 (new projects default to 8), subject "Confirm your
    RepoRecall account" (no code in the subject, the user's call), body from
    `supabase/templates/confirm_signup.html` (app palette, code box, no link). A test
    sign-up delivered a 6-digit code; test accounts deleted.

## Next Up

- **Unit 6 (needs the user):** connect claude.ai (custom connector), ChatGPT
  (developer mode) and Gemini CLI to the deployed URL, ingest a repo, and watch
  it in the viewer. Record the results here.
- Later: Q&A on notes (open question).

## Open Questions

- Phase 7: the 18 diagram PNGs referenced by the restored documents are gone (user knows;
  they can ask a chatbot to re-render) (the InsForge
  backup has their metadata, not their bytes, and the documents hold no Mermaid source).
  Leave the broken image links for the user's chatbot to regenerate, or strip them?

- Phase 6: a bucket upload into an existing cloud folder writes no table row, so the
  `vault:<user>` realtime channel doesn't announce it; the cloud viewer shows a new
  attachment after a reload. A trigger can't watch the storage table from here; the
  server could bump the folder row (e.g. an `updated_at`) after `save_binary` if this
  matters.

- Phase 5: which chatbots can connect?
  - claude.ai: custom connectors (OAuth + DCR).
  - ChatGPT: developer-mode connectors, on paid plans.
  - Gemini: Gemini CLI. The Gemini web app has no confirmed custom remote MCP
    support.
  - z.ai chat: no custom connector found; API-level MCP only.

  Re-check these at unit 6. Note: the SDK's `/revoke` form requires a
  `client_secret` field even for public clients, so some clients may get a 400
  when revoking. Disconnecting in the viewer always works.
- ~~Viewer sessions and third-party cookies~~: resolved by Phase 7 (supabase-js keeps the
  session in localStorage on the viewer's origin).
- InsForge's own OAuth server is platform-level ("Sign in with InsForge", with
  pre-registered clients). That's why RepoRecall runs its own MCP
  authorization server and uses InsForge only for identity.

- `save_revision_note` currently refuses the flat `notes` space. Should notes
  support appended Q&A?

## Resolved Decisions (2026-12-08, Phase 7)

- **Backend: Supabase** (user), replacing InsForge, whose cloud shut down. Project ref
  `uajfsubnxfpisuuedmrz` (its own project; `xxoxrxzjhtgopmrngstr` belongs to another app), linked through the Supabase MCP server (project scope).
- **Sign-up email: custom SMTP through the user's Gmail** (app password, entered by the
  user in the Supabase dashboard, never in the repo or chat). Supabase's default mailer
  only reaches organization members.
- **Keep-alive: yes** (user). A daily Cloud Scheduler ping to a DB-touching health
  endpoint so the free project isn't paused for inactivity.
- **Data:** the InsForge backup (`pg_dump` text, `.sql.gz`) holds 4 folders, 18 documents,
  0 cross-questions for the one real account. Import those rows only, remapped to the new
  Supabase user id; tokens, OAuth rows and InsForge system tables are skipped.

## Resolved Decisions (2026-12-07)

- **Backend: InsForge** (user). It replaces Supabase for the database, auth,
  storage and realtime. Supabase code and migration removed.
- **Hosting: Google Cloud Run** (user), one service in `us-central1`, because the
  project's `asia-southeast1` quota refused it.
- **Account first, then connect** (user). Chatbots sign in through RepoRecall's
  own OAuth server (InsForge identity underneath); InsForge's own OAuth is
  platform-level only.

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
- **Cloud UI reads Supabase directly** (user, Phase 4 planning). There's no
  Python API in the cloud, so a sleeping container never delays the viewer.
  The parsers are ported to TypeScript and kept equal to the Python ones by
  shared fixtures.
- **Phase 4 verification is offline for now** (user). There's no Docker or
  Supabase CLI here. Everything is tested against an in-memory gateway and
  `httpx.MockTransport`; live checks happen at deployment, following the
  checklist.
- **Cloud is public repos only.** The remote server ignores `GITHUB_TOKEN` so
  one user can't reach another user's private repos.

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
