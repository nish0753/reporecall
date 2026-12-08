# Deploying RepoRecall (Supabase + Google Cloud Run)

The hosted setup has two parts:

- **Supabase** (backend): accounts (email + password with a 6-digit email code), the vault
  tables with row-level security, the private `vault-assets` bucket, and realtime change
  events (private broadcast topics).
- **One Cloud Run service** (`reporecall serve`): the MCP endpoint `/mcp`, the OAuth 2.1
  endpoints and `/login` page that chatbots use, and the web viewer at `/`. All of it is on one
  HTTPS origin.

Users create an account first (on the viewer or on the login page a chatbot opens), then
connect their chatbot with the server URL. Chatbots that support remote MCP with OAuth, such as
claude.ai, ChatGPT developer mode, Claude Code and Gemini CLI, sign in through `/login`. Clients
that can only send a header use a personal `rr_` token from **Connect AI**.

RepoRecall ran on InsForge until 2026-12-08, when InsForge's cloud wound down. Only the
database rows could be recovered from its backup (see "Moving data in" below).

## 1. Supabase project

Use a project of its own: accounts are per project, so sharing one with another app would let
that app's users sign in here. The live project is `uajfsubnxfpisuuedmrz` (region group
Americas, close to the Cloud Run service). When creating one, keep the Data API on and RLS
enabled.

Keys (Project Settings → API Keys) go in the git-ignored `.env.local`:

```bash
SUPABASE_URL=https://<ref>.supabase.co            # the base URL, without /rest/v1
SUPABASE_PUBLISHABLE_KEY=sb_publishable_...       # public; RLS applies
SUPABASE_SECRET_KEY=sb_secret_...                 # server only; bypasses RLS
```

### Schema

`supabase/migrations/20261208072537_init_vault.sql` creates `folders`, `documents`,
`revision_notes`, `mcp_tokens`, `oauth_clients` and `oauth_codes`, plus:
- the grants: new tables aren't exposed to the Data API, so every role's access is explicit;
- the RLS policies;
- the private `vault-assets` bucket and its read-own policy (only the server writes);
- the `vault_objects` RPC;
- the per-user realtime topic and its triggers.

Apply it with the CLI:

```bash
npx supabase login
npx supabase link --project-ref <ref>      # asks for the database password
npx supabase db push
```

You can also paste the file into the dashboard's **SQL Editor**, which is how the live project
was set up. In that case, record it in the CLI's history afterwards so `db push` won't run it
again: `npx supabase migration repair --status applied 20261208072537`. Never edit an
applied migration; add a new one with `npx supabase migration new <name>`.

### Auth email

Supabase's built-in mailer only sends to members of your Supabase organization, two per
hour. Real sign-ups need custom SMTP:

- **SMTP** (Authentication → Emails → SMTP Settings):
  - host `smtp.gmail.com`, port `465`;
  - username and sender: the Gmail address;
  - password: a Google **app password** (needs 2-Step Verification), never the account
    password;
  - sender name `RepoRecall`.
- **Confirm signup template:** subject `Confirm your RepoRecall account` (keep the code out of
  the subject). Body: `supabase/templates/confirm_signup.html` without its first comment
  line. It must contain `{{ .Token }}`, the 6-digit code that the viewer and `/login` ask for,
  and no `{{ .ConfirmationURL }}`, because RepoRecall doesn't use the link. Set **Email OTP
  Length** to 6 (new projects default to 8) and the expiry to 300 s, which the email states as 5 minutes.
- **Settings:** keep email sign-up on and confirmation required (`mailer_autoconfirm` false).
  Set the Site URL (Authentication → URL Configuration) to the Cloud Run URL.

## 2. Cloud Run

Live service: `https://reporecall-782729728992.us-central1.run.app` (project
`cohesive-photon-506109-r9`, region `us-central1`; `asia-southeast1` refused new services with
"quota exceeded").

Create the secret once. This pipes it from `.env.local`, so it's never printed:

```bash
grep '^SUPABASE_SECRET_KEY=' .env.local | cut -d= -f2- | tr -d '\n' \
  | gcloud secrets create supabase-secret-key --replication-policy=automatic --data-file=-
gcloud secrets add-iam-policy-binding supabase-secret-key \
  --member="serviceAccount:<PROJECT_NUMBER>-compute@developer.gserviceaccount.com" \
  --role=roles/secretmanager.secretAccessor
```

Deploy from source. Cloud Build builds the `Dockerfile`, and `.gcloudignore` keeps `.env*`,
`.mcp.json`, `.insforge/` and `supabase/.temp` out of the upload:

```bash
gcloud run deploy reporecall --source . --region us-central1 --allow-unauthenticated \
  --memory 2Gi --cpu 1 --min-instances 0 --max-instances 3 --timeout 300 \
  --set-env-vars "SUPABASE_URL=https://<ref>.supabase.co,SUPABASE_PUBLISHABLE_KEY=<publishable key>,REPORECALL_PUBLIC_URL=https://reporecall-<PROJECT_NUMBER>.us-central1.run.app" \
  --set-secrets "SUPABASE_SECRET_KEY=supabase-secret-key:latest"
```

Switching an existing service off InsForge: also pass
`--remove-env-vars INSFORGE_URL,INSFORGE_ANON_KEY --remove-secrets INSFORGE_API_KEY`.

| Variable | Secret? | Purpose |
|---|---|---|
| `SUPABASE_URL` | no | The project's base URL |
| `SUPABASE_PUBLISHABLE_KEY` | no (public) | Sign-up and sign-in from `/login`; handed to the viewer at `/api/app-config` |
| `SUPABASE_SECRET_KEY` | **yes** (Secret Manager) | Vault reads and writes; bypasses RLS, so the server scopes every query to the token owner |
| `REPORECALL_PUBLIC_URL` | no | The public HTTPS origin: the OAuth issuer, and the base of `/mcp` and `/login` |
| `REPORECALL_LOGIN_SECRET` | optional | Signs pending login requests; derived from the secret key when unset |

`REPORECALL_UI_DIST` is set in the image. The viewer gets its Supabase URL and publishable key
at runtime, so the image holds no keys.

Mermaid diagrams render with Chromium inside the container, which is why the service has 2 GiB
of memory. Ingest clones go to `/tmp`, which is in-memory on Cloud Run, and are deleted after
every ingest.

### Keep-alive

Free Supabase projects are paused after about a week of low database activity. A daily
Cloud Scheduler job hits `/health/db`, which runs one tiny query. The free tier includes 3 jobs:

```bash
gcloud scheduler jobs create http reporecall-keepalive --location us-central1 \
  --schedule "17 6 * * *" --time-zone "Etc/UTC" --http-method GET \
  --uri "https://reporecall-<PROJECT_NUMBER>.us-central1.run.app/health/db"
```

## 3. Verify

1. `GET /health` and `GET /health/db` return `{"ok": true}` (Cloud Run's front end intercepts
   `/healthz`). `POST /mcp` without a token returns 401 with a `WWW-Authenticate` header that
   names the resource metadata.
2. `GET /.well-known/oauth-authorization-server` lists the `registration_endpoint` and `S256`.
3. Open `/` and create an account. The emailed code arrives from the Gmail sender. Enter it,
   and the (empty) vault appears with the status pill reading **Realtime Connected**.
4. claude.ai → Settings → Connectors → Add custom connector → paste `<url>/mcp` → Connect →
   sign in. Ask Claude to ingest a small public repo. Files appear in the viewer live.
5. The connector shows up in **Connect AI → Connected apps**. Disconnecting it there revokes its
   tokens, and the next tool call returns 401.
6. A second account sees none of the first account's files, assets or realtime events.

## Moving data in

The InsForge backup (`pg_dump` text, `.sql.gz`) can't be restored as a whole: it recreates
InsForge's own schemas, and its `\restrict` line only works in `psql`. Import the
`public.folders`, `public.documents` and `public.revision_notes` rows instead, rewriting
`user_id` to the account's new Supabase id. Tokens and OAuth rows don't carry over, so reconnect
each chatbot once. Bucket files weren't in the backup, so diagrams have to be re-rendered.

## Operations

- **Logs:** `gcloud run services logs read reporecall --region us-central1`. httpx request
  logs are off because their URLs carry user ids.
- **Rotate the secret key:** create a new secret key in Supabase, then
  `gcloud secrets versions add supabase-secret-key --data-file=-` (piped as above), then
  redeploy, then delete the old key in Supabase. Rotating it also expires pending login pages
  unless `REPORECALL_LOGIN_SECRET` is set.
- **Cost:** Cloud Run scales to zero; expect a cold start of a few seconds after idle periods.
  Supabase's free tier gives 500 MB of database and 1 GB of storage per project.
- **Sessions in the viewer:** supabase-js keeps the session in localStorage on the viewer's
  origin, so reloads stay signed in, even in browsers that block third-party cookies.
