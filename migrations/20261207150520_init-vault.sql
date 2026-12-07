-- RepoRecall Phase 5: multi-user vault on InsForge.
--
-- Access model (see docs/context/architecture.md):
--   * The web UI signs in with InsForge auth and reads through RLS with the anon key.
--     Vault tables are SELECT-only for users, so the viewer stays read-only.
--   * The remote MCP server writes with the project API key (admin, bypasses RLS) and
--     scopes every query to the token owner's user_id itself.
--   * mcp_tokens stores only SHA-256 hex hashes. Manual tokens are shown once in the UI;
--     OAuth access/refresh tokens are issued by the MCP server's authorization endpoint.
--   * oauth_clients / oauth_codes are server-only: no grants to anon or authenticated.

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------- tables

create table public.oauth_clients (
  client_id   text primary key,
  client_info jsonb not null,
  created_at  timestamptz not null default now()
);

create table public.oauth_codes (
  code_hash      text primary key check (code_hash ~ '^[0-9a-f]{64}$'),
  client_id      text not null references public.oauth_clients (client_id) on delete cascade,
  user_id        uuid not null references auth.users (id) on delete cascade,
  redirect_uri   text not null,
  redirect_uri_provided_explicitly boolean not null,
  code_challenge text not null,
  scopes         text[] not null default '{}',
  resource       text,
  expires_at     timestamptz not null
);

create table public.mcp_tokens (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null default auth.uid() references auth.users (id) on delete cascade,
  token_hash   text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),
  label        text not null default 'default' check (char_length(label) between 1 and 64),
  -- manual: created in the UI. access/refresh: issued to an OAuth client (a chatbot).
  kind         text not null default 'manual' check (kind in ('manual', 'access', 'refresh')),
  client_id    text references public.oauth_clients (client_id) on delete cascade,
  scopes       text[] not null default '{}',
  expires_at   timestamptz,
  created_at   timestamptz not null default now(),
  last_used_at timestamptz,
  constraint mcp_tokens_oauth_client check ((kind = 'manual') = (client_id is null))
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
create index oauth_codes_expiry_idx on public.oauth_codes (expires_at);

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

alter table public.oauth_clients  enable row level security;
alter table public.oauth_codes    enable row level security;
alter table public.mcp_tokens     enable row level security;
alter table public.folders        enable row level security;
alter table public.documents      enable row level security;
alter table public.revision_notes enable row level security;

-- Signed-out visitors get nothing; OAuth bookkeeping is server-only.
revoke all on public.oauth_clients, public.oauth_codes from anon, authenticated;
revoke all on public.mcp_tokens, public.folders, public.documents, public.revision_notes from anon;
revoke all on public.folders, public.documents, public.revision_notes from authenticated;
grant select on public.folders, public.documents, public.revision_notes to authenticated;

-- Vault tables: read your own rows; no write policies, so only the server writes.
create policy folders_select_own on public.folders
  for select to authenticated using (user_id = (select auth.uid()));
create policy documents_select_own on public.documents
  for select to authenticated using (user_id = (select auth.uid()));
create policy revision_notes_select_own on public.revision_notes
  for select to authenticated using (user_id = (select auth.uid()));

-- MCP tokens: users list, create (manual only) and revoke their own.
create policy mcp_tokens_select_own on public.mcp_tokens
  for select to authenticated using (user_id = (select auth.uid()));
create policy mcp_tokens_insert_own on public.mcp_tokens
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy mcp_tokens_delete_own on public.mcp_tokens
  for delete to authenticated using (user_id = (select auth.uid()));

-- Users may only set label and token_hash; user_id defaults to auth.uid(), kind to manual.
revoke all on public.mcp_tokens from authenticated;
grant select, delete on public.mcp_tokens to authenticated;
grant insert (token_hash, label) on public.mcp_tokens to authenticated;

-- ---------------------------------------------------------------- storage

-- The private bucket itself is created with the CLI:
--   npx -y @insforge/cli storage create-bucket vault-assets --private
-- Objects live at {user_id}/{space}/{folder or _}/{path}; only the server writes them.

alter table storage.objects enable row level security;

create policy vault_assets_select_own on storage.objects
  for select to authenticated
  using (bucket = 'vault-assets' and (storage.foldername(key))[1] = (select auth.jwt() ->> 'sub'));

-- The default owner policies let any signed-in user write objects they upload. In
-- vault-assets that would let one user plant files under another user's prefix, so
-- user writes to this bucket are refused outright (restrictive policies AND with the rest).
create policy vault_assets_no_user_insert on storage.objects
  as restrictive for insert to authenticated with check (bucket <> 'vault-assets');
create policy vault_assets_no_user_update on storage.objects
  as restrictive for update to authenticated using (bucket <> 'vault-assets');
create policy vault_assets_no_user_delete on storage.objects
  as restrictive for delete to authenticated using (bucket <> 'vault-assets');

-- ---------------------------------------------------------------- realtime

-- One channel per user: vault:<user_id>. Events carry coordinates only, never content.
insert into realtime.channels (pattern, description, enabled)
values ('vault:%', 'Per-user vault change notifications', true)
on conflict (pattern) do update set description = excluded.description, enabled = excluded.enabled;

create or replace function public.notify_vault_change() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  rec record;
  folder_row record;
  payload jsonb;
begin
  if tg_op = 'DELETE' then rec := old; else rec := new; end if;

  if tg_table_name = 'folders' then
    payload := jsonb_build_object('space', rec.space, 'folder', rec.name, 'filename', null);
  else
    select f.space, f.name into folder_row from public.folders f where f.id = rec.folder_id;
    if not found then return null; end if;
    payload := jsonb_build_object(
      'space', folder_row.space,
      'folder', folder_row.name,
      'filename', case when tg_table_name = 'documents' then rec.filename
                       else '04_cross_questions.md' end
    );
  end if;

  perform realtime.publish(
    'vault:' || rec.user_id::text,
    lower(tg_op),
    payload || jsonb_build_object('table', tg_table_name)
  );
  return null;
end;
$$;

create trigger folders_notify after insert or update or delete on public.folders
  for each row execute function public.notify_vault_change();
create trigger documents_notify after insert or update or delete on public.documents
  for each row execute function public.notify_vault_change();
create trigger revision_notes_notify after insert on public.revision_notes
  for each row execute function public.notify_vault_change();

-- Subscribers may join only their own channel; clients may not publish.
alter table realtime.channels enable row level security;
alter table realtime.messages enable row level security;

create policy vault_channel_subscribe_own on realtime.channels
  for select to authenticated
  using (pattern = 'vault:%' and realtime.channel_name() = 'vault:' || (select auth.uid())::text);
