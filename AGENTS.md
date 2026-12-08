# AGENTS.md

Read `CLAUDE.md` and `docs/context/` before changing anything; they describe the project, its
architecture and the workflow rules.

## Supabase backend

The hosted mode runs on [Supabase](https://supabase.com) (Postgres with RLS, Auth, Storage,
Realtime). It moved off InsForge on 2026-12-08, when InsForge's cloud shut down.

- **Project:** `uajfsubnxfpisuuedmrz` (`https://uajfsubnxfpisuuedmrz.supabase.co`), used by
  RepoRecall only.
- **Skills:** `supabase` and `supabase-postgres-best-practices` are installed in
  `.claude/skills/`. Load them before touching the schema, RLS, auth, storage or realtime.
- **Schema:** `supabase/migrations/`. Never edit an applied migration; add one with
  `npx supabase migration new <name>`. New tables aren't exposed to the Data API, so grant
  each role explicitly, and enable RLS on every table.
- **Credentials:** `.env.local` (`SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`,
  `SUPABASE_SECRET_KEY`), git-ignored. The secret key is server-only (Secret Manager in
  production) and never goes in a `VITE_` variable. Never print or commit keys.

Key patterns:

- The server talks to Supabase through `storage/gateway.py` with the secret key, which
  bypasses RLS, so every query carries `user_id`.
- Secret keys go on the `apikey` header only; Supabase refuses them as a Bearer token.
- Users only read the vault tables; the server writes them. RLS policies use
  `(select auth.uid())`.
- Realtime is a private broadcast topic per user (`vault:<user id>`), fed by triggers.
