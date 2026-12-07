# Deploying RepoRecall to the cloud (free tier)

This guide puts RepoRecall on three free services:

| Piece | Service | What runs there |
| --- | --- | --- |
| Database, sign-in, files, live updates | Supabase | The tables in `supabase/migrations/001_init.sql`, the `vault-assets` bucket, email sign-in and Realtime |
| Remote MCP server | Hugging Face Spaces or Render | The `Dockerfile`, which runs `reporecall serve` |
| Web viewer | Vercel | The `ui/` app in cloud mode |

Work through the steps in order. Each step gives you a value that a later step needs.

> **Secrets.** `SUPABASE_SERVICE_ROLE_KEY` bypasses row-level security (RLS). Put it only
> in the MCP server's secret settings. Never put it in Vercel, a `VITE_*` variable, git or a
> chat. The viewer gets only the anon key, which RLS limits to the signed-in user's own rows.

## 1. Supabase

1. Create a project at [supabase.com](https://supabase.com) on the free plan. Pick the
   region closest to you.
2. Open **SQL Editor → New query**, paste all of `supabase/migrations/001_init.sql`, and click
   **Run**. It should finish without errors. Check that:
   - **Table Editor** lists `mcp_tokens`, `folders`, `documents` and `revision_notes`, each
     marked **RLS enabled**;
   - **Storage** lists a private bucket named `vault-assets`.
3. Open **Authentication → Sign In / Providers** and make sure **Email** is enabled. Leave
   "Confirm email" on, so each new account has to confirm its address.
4. Open **Project Settings → API** and note three values:
   - **Project URL**: this is `SUPABASE_URL`;
   - **anon public** key: this is `VITE_SUPABASE_ANON_KEY`, and it's safe in the browser;
   - **service_role** key: this is `SUPABASE_SERVICE_ROLE_KEY`, and it's secret.
5. (Optional) Open **Database → Publications → supabase_realtime** and confirm that `folders`,
   `documents` and `revision_notes` are listed. The migration adds them.

## 2. Remote MCP server

Pick one host. Hugging Face Spaces stays awake much longer on the free tier. Render's free
tier sleeps after about 15 idle minutes and then takes about a minute to wake.

### Option A: Hugging Face Spaces (Docker)

1. Go to **New Space**, choose the **Docker** SDK and a **Blank** template. Make the Space
   **Private** if you like. The MCP endpoint still works, because clients authenticate with
   your RepoRecall token.
2. Push this repository to the Space's git repo. The Space repo needs a `README.md` that
   starts with this front matter (add it to the Space's copy of the README):

   ```yaml
   ---
   title: RepoRecall MCP
   sdk: docker
   app_port: 7860
   ---
   ```

3. Under **Settings → Variables and secrets**, add:
   - secret `SUPABASE_URL`;
   - secret `SUPABASE_SERVICE_ROLE_KEY`;
   - variable `REPORECALL_PUBLIC_URL` set to `https://<user>-<space>.hf.space`.
4. Wait for the build to finish (it takes several minutes the first time, because of
   Chromium and mermaid-cli). Then check that
   `https://<user>-<space>.hf.space/healthz` returns `{"ok":true}`.
5. Your MCP URL is `https://<user>-<space>.hf.space/mcp`.

### Option B: Render

1. Go to **New → Web Service**, connect the repository and choose **Docker** as the runtime.
   Pick the **Free** instance type.
2. Add these environment variables: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and
   `REPORECALL_PUBLIC_URL=https://<service>.onrender.com`. Render sets `PORT` itself.
3. Set **Health Check Path** to `/healthz`.
4. Once it deploys, your MCP URL is `https://<service>.onrender.com/mcp`.

## 3. Web viewer on Vercel

1. Go to **Add New → Project** and import the repository.
2. Set **Root Directory** to `ui`. Leave "Include files outside the root directory" on,
   because the parser tests read `tests/fixtures/`. The framework preset is **Vite**, the
   build command is `npm run build` and the output directory is `dist`.
3. Add these environment variables (Production and Preview):
   - `VITE_SUPABASE_URL`: the Supabase project URL;
   - `VITE_SUPABASE_ANON_KEY`: the anon public key;
   - `VITE_REPORECALL_MCP_URL`: the MCP URL from step 2, ending in `/mcp`.
4. Deploy, and note the site URL, for example `https://reporecall.vercel.app`.
5. Back in Supabase, open **Authentication → URL Configuration**. Set **Site URL** to the
   Vercel URL and add it under **Redirect URLs**, so confirmation emails link back to the
   viewer.

## 4. Verify the deployment

Do each check, in order:

1. **Unauthenticated requests are rejected.** This should print `401`:

   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" -X POST https://<mcp-host>/mcp \
     -H 'content-type: application/json' -d '{}'
   ```

2. **Sign-up works.** Open the Vercel URL, sign up, confirm the email, then sign in. The top
   bar should show **Realtime Connected**.
3. **Token and client setup work.** Click **Connect AI**, then **Generate token**, and copy
   the token (it's shown only once). Copy the Claude Code command (or another client's
   config) and run or paste it.
4. **Ingest and live sync work.** In your AI client, say "Ingest
   https://github.com/pallets/markupsafe and build my revision vault." Check that:
   - the project appears in the viewer without a reload;
   - code pills open GitHub at the ingested commit;
   - diagrams load (they're served through signed URLs).
5. **Cross-questions update live.** Ask the client to save a practice Q&A. It should appear
   on `04_cross_questions.md` with the **Just Added via MCP** badge.
6. **Users are isolated.** Sign up a second account in a private window and generate its own
   token. Check that:
   - its vault is empty;
   - its token can't read or write the first account's project (`read_vault` lists nothing
     of the first user's);
   - in the Supabase Table Editor, every row's `user_id` matches the account that wrote it.
7. **Revocation works.** Revoke a token in **Connect AI**. The client's next call should
   fail with 401.

## Operations

- **A leaked token:** revoke it in Connect AI. Supabase stores only its SHA-256 hash.
- **A leaked service-role key:** rotate it in Supabase (**Project Settings → API**), then
  update the MCP host's secret.
- **Limits:** the cloud supports public GitHub repos only, takes resumes as text only (no
  file paths), and keeps no clone. Every ingest clones into a temporary directory, which is
  deleted afterwards.
- **Free-tier pausing:** Supabase pauses free projects after a week without activity. Resume
  the project from its dashboard.
- **Web chat clients:** claude.ai and ChatGPT connectors need OAuth and can't send a bearer
  header. Use Claude Code, Claude Desktop (through `mcp-remote`), Cursor or Gemini CLI (see
  the Open Questions in `docs/context/progress-tracker.md`).
