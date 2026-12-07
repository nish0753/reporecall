-- RepoRecall Phase 4: multi-user vault on Supabase.
--
-- Access model (see docs/context/architecture.md):
--   * The web UI signs in with Supabase Auth and reads through RLS with the anon key.
--     Vault tables are SELECT-only for users, so the viewer stays read-only.
--   * The remote MCP server writes with the service-role key (bypasses RLS) and scopes
--     every query to the token owner's user_id itself.
--   * mcp_tokens stores only SHA-256 hex hashes; the raw token is shown once in the UI.

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------- tables

create table public.mcp_tokens (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null default auth.uid() references auth.users (id) on delete cascade,
  token_hash   text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),
  label        text not null default 'default' check (char_length(label) between 1 and 64),
  created_at   timestamptz not null default now(),
  last_used_at timestamptz
);

create table public.folders (
  id              uuid primary key default gen_random_uuid(),
  user_id         uuid not null references auth.users (id) on delete cascade,
  space           text not null check (space in ('projects', 'resume', 'handbooks', 'notes')),
  name            text not null,
  repo_url        text,
  last_commit_sha text,
  manifest_json   jsonb,
  updated_at      timestamptz not null default now(),
  -- notes is a flat space: exactly one folder row per user, named ''.
  constraint folders_notes_flat check ((space = 'notes') = (name = '')),
  constraint folders_unique_name unique (user_id, space, name),
  constraint folders_id_user unique (id, user_id)
);

create table public.documents (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null,
  folder_id  uuid not null,
  filename   text not null check (char_length(filename) between 1 and 512),
  content_md text not null,
  updated_at timestamptz not null default now(),
  constraint documents_unique_file unique (folder_id, filename),
  -- A document always belongs to a folder of the same user.
  constraint documents_folder_fk foreign key (folder_id, user_id)
    references public.folders (id, user_id) on delete cascade
);

create table public.revision_notes (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null,
  folder_id  uuid not null,
  step_ref   text not null,
  question   text not null,
  answer     text not null,
  created_at timestamptz not null default now(),
  constraint revision_notes_folder_fk foreign key (folder_id, user_id)
    references public.folders (id, user_id) on delete cascade
);

create index documents_user_idx on public.documents (user_id);
create index revision_notes_folder_idx on public.revision_notes (folder_id, created_at);
create index mcp_tokens_user_idx on public.mcp_tokens (user_id);

create or replace function public.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger folders_touch before update on public.folders
  for each row execute function public.touch_updated_at();
create trigger documents_touch before update on public.documents
  for each row execute function public.touch_updated_at();

-- ---------------------------------------------------------------- row level security

alter table public.mcp_tokens     enable row level security;
alter table public.folders        enable row level security;
alter table public.documents      enable row level security;
alter table public.revision_notes enable row level security;

-- Signed-out visitors get nothing.
revoke all on public.mcp_tokens, public.folders, public.documents, public.revision_notes from anon;

-- Vault tables: read your own rows; no write policies, so only the service role writes.
create policy folders_select_own on public.folders
  for select to authenticated using (user_id = (select auth.uid()));
create policy documents_select_own on public.documents
  for select to authenticated using (user_id = (select auth.uid()));
create policy revision_notes_select_own on public.revision_notes
  for select to authenticated using (user_id = (select auth.uid()));

-- MCP tokens: users list, create and revoke their own.
create policy mcp_tokens_select_own on public.mcp_tokens
  for select to authenticated using (user_id = (select auth.uid()));
create policy mcp_tokens_insert_own on public.mcp_tokens
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy mcp_tokens_delete_own on public.mcp_tokens
  for delete to authenticated using (user_id = (select auth.uid()));

-- Users may only set label and token_hash; user_id defaults to auth.uid().
revoke insert, update on public.mcp_tokens from authenticated;
grant insert (token_hash, label) on public.mcp_tokens to authenticated;

-- ---------------------------------------------------------------- storage

insert into storage.buckets (id, name, public)
values ('vault-assets', 'vault-assets', false)
on conflict (id) do nothing;

-- Objects live at {user_id}/{space}/{folder or _}/{path}; users read only their own prefix.
create policy vault_assets_select_own on storage.objects
  for select to authenticated
  using (bucket_id = 'vault-assets' and (storage.foldername(name))[1] = (select auth.uid())::text);

-- ---------------------------------------------------------------- realtime

alter publication supabase_realtime
  add table public.folders, public.documents, public.revision_notes;
