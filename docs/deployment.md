# Deploying RepoRecall (InsForge + Google Cloud Run)

The hosted setup has two parts:

- **InsForge** (backend): accounts (email + password with a 6-digit email code), the vault
  tables with row-level security, the private `vault-assets` bucket, and realtime change
  events.
- **One Cloud Run service** (`reporecall serve`): the MCP endpoint `/mcp`, the OAuth 2.1
  endpoints and `/login` page that chatbots use, and the web viewer at `/`. All of it is on one
  HTTPS origin.

Users create an account first (on the viewer or on the login page a chatbot opens), then
connect their chatbot with the server URL. Chatbots that support remote MCP with OAuth, such as
claude.ai, ChatGPT developer mode, Claude Code and Gemini CLI, sign in through `/login`. Clients
that can only send a header use a personal `rr_` token from **Connect AI**.

## 1. InsForge

Link the project once (`npx -y @insforge/cli login`, then `create` or `link`). That writes
`.insforge/project.json`, which is git-ignored because it holds the project admin key.

```bash
npx -y @insforge/cli storage create-bucket vault-assets --private
npx -y @insforge/cli db migrations up --all          # applies migrations/*.sql in order
```

The migrations create `folders`, `documents`, `revision_notes`, `mcp_tokens`,
`oauth_clients` and `oauth_codes`. They also add the RLS policies, the storage policies on
`vault-assets` (users read only `<their id>/…`, and only the server writes), and the
`vault:<user id>` realtime channel with its triggers. Never edit an applied migration; add a new
one (`db migrations new <name>`).

Auth settings live in `insforge.toml` (`config export` / `config plan` / `config apply`). By
default sign-up needs email verification by code, and that's what the login page and viewer
expect.

## 2. Cloud Run

Live service: `https://reporecall-782729728992.us-central1.run.app` (project
`cohesive-photon-506109-r9`). `asia-southeast1` refused new services on this project
("quota exceeded"), so it runs in `us-central1`; the source build's image still lives in the
`asia-southeast1` Artifact Registry.

Create the admin key secret once. This pipes it from the local file, so it is never printed:

```bash
python3 -c "import json,sys;sys.stdout.write(json.load(open('.insforge/project.json'))['api_key'])" \
  | gcloud secrets create insforge-api-key --replication-policy=automatic --data-file=-
gcloud secrets add-iam-policy-binding insforge-api-key \
  --member="serviceAccount:<PROJECT_NUMBER>-compute@developer.gserviceaccount.com" \
  --role=roles/secretmanager.secretAccessor
```

Deploy from source. Cloud Build builds the `Dockerfile`, and `.gcloudignore` keeps `.env*` and
`.insforge/` out of the upload:

```bash
gcloud run deploy reporecall --source . --region us-central1 --allow-unauthenticated \
  --memory 2Gi --cpu 1 --min-instances 0 --max-instances 3 --timeout 300 \
  --set-env-vars "INSFORGE_URL=<oss_host>,INSFORGE_ANON_KEY=<anon key>,REPORECALL_PUBLIC_URL=https://reporecall-<PROJECT_NUMBER>.us-central1.run.app" \
  --set-secrets "INSFORGE_API_KEY=insforge-api-key:latest"
```

| Variable | Secret? | Purpose |
|---|---|---|
| `INSFORGE_URL` | no | The project's API base (`oss_host`) |
| `INSFORGE_ANON_KEY` | no (public) | Sign-up and sign-in from `/login`; handed to the viewer at `/api/app-config` |
| `INSFORGE_API_KEY` | **yes** (Secret Manager) | Admin key for vault reads and writes; bypasses RLS, so the server scopes every query to the token owner |
| `REPORECALL_PUBLIC_URL` | no | The public HTTPS origin: the OAuth issuer, and the base of `/mcp` and `/login` |
| `REPORECALL_LOGIN_SECRET` | optional | Signs pending login requests; derived from the admin key when unset |

`REPORECALL_UI_DIST` is set in the image. The viewer gets its InsForge URL and anon key at
runtime, so the image holds no keys.

Mermaid diagrams render with Chromium inside the container, which is why the service has 2 GiB
of memory. Ingest clones go to `/tmp`, which is in-memory on Cloud Run, and are deleted after
every ingest.

## 3. Verify

1. `GET /health` returns `{"ok": true}` (Cloud Run's front end intercepts `/healthz`), and `POST /mcp` without a token returns 401 with a
   `WWW-Authenticate` header that names the resource metadata.
2. `GET /.well-known/oauth-authorization-server` lists the `registration_endpoint` and `S256`.
3. Open `/` and create an account. Confirm the emailed code. The (empty) vault appears, and the
   status pill reads **Realtime connected**.
4. claude.ai → Settings → Connectors → Add custom connector → paste `<url>/mcp` → Connect →
   sign in. Ask Claude to ingest a small public repo. Files appear in the viewer live.
5. The connector shows up in **Connect AI → Connected apps**. Disconnecting it there revokes its
   tokens, and the next tool call returns 401.
6. A second account sees none of the first account's files, assets or realtime events.

## Operations

- **Logs:** `gcloud run services logs read reporecall --region us-central1`. httpx request
  logs are off because their URLs carry user ids.
- **Rotate the admin key:** `npx -y @insforge/cli secrets rotate api-key`, then
  `gcloud secrets versions add insforge-api-key --data-file=-` (piped as above), then redeploy.
  Rotating it also expires pending login pages unless `REPORECALL_LOGIN_SECRET` is set.
- **Cost:** Cloud Run scales to zero; expect a cold start of a few seconds after idle periods.
  The InsForge free tier pauses a project after a week of inactivity.
- **Sessions in the viewer:** the InsForge SDK keeps the refresh token in an httpOnly cookie
  on the InsForge domain. Browsers that block third-party cookies make users sign in again
  after a reload. Chatbot connections aren't affected, because they use RepoRecall's own tokens.
