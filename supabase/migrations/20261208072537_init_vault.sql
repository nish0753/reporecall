-- RepoRecall Phase 7: multi-user vault on Supabase (replaces the InsForge schema).
--
-- Access model (see docs/context/architecture.md):
--   * The web viewer signs in with Supabase Auth and reads through RLS with the publishable
--     key. Vault tables are SELECT-only for users, so the viewer stays read-only.
--   * The remote MCP server writes with the secret key (service_role, bypasses RLS) and
--     scopes every query to the token owner's user_id itself.
--   * mcp_tokens stores only SHA-256 hex hashes. Manual tokens are shown once in the UI;
--     OAuth access/refresh tokens are issued by the MCP server's authorization endpoint.
--   * oauth_clients / oauth_codes are server-only: no grants to anon or authenticated.
--   * Tables are not exposed to the Data API by default (2026), so every grant is explicit.

create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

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
create index documents_folder_user_idx on public.documents (folder_id, user_id);
create index revision_notes_folder_idx on public.revision_notes (folder_id, created_at);
create index revision_notes_user_idx on public.revision_notes (user_id);
create index revision_notes_folder_user_idx on public.revision_notes (folder_id, user_id);
create index mcp_tokens_user_idx on public.mcp_tokens (user_id);
create index mcp_tokens_client_idx on public.mcp_tokens (client_id);
create index oauth_codes_client_idx on public.oauth_codes (client_id);
create index oauth_codes_user_idx on public.oauth_codes (user_id);
create index oauth_codes_expiry_idx on public.oauth_codes (expires_at);

create or replace function private.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger folders_touch before update on public.folders
  for each row execute function private.touch_updated_at();
create trigger documents_touch before update on public.documents
  for each row execute function private.touch_updated_at();

-- ---------------------------------------------------------------- privileges

-- Start from nothing, then grant exactly what each role needs.
revoke all on public.oauth_clients, public.oauth_codes, public.mcp_tokens,
  public.folders, public.documents, public.revision_notes from public, anon, authenticated;

-- The server (secret key = service_role) reads and writes everything; it scopes by user_id.
grant select, insert, update, delete on public.oauth_clients, public.oauth_codes,
  public.mcp_tokens, public.folders, public.documents, public.revision_notes to service_role;

-- Signed-in users read their vault; they never write it.
grant select on public.folders, public.documents, public.revision_notes to authenticated;

-- Users list, create (manual only) and revoke their own tokens. They may only set label and
-- token_hash; user_id defaults to auth.uid() and kind to manual.
grant select, delete on public.mcp_tokens to authenticated;
grant insert (token_hash, label) on public.mcp_tokens to authenticated;

-- ---------------------------------------------------------------- row level security

alter table public.oauth_clients  enable row level security;
alter table public.oauth_codes    enable row level security;
alter table public.mcp_tokens     enable row level security;
alter table public.folders        enable row level security;
alter table public.documents      enable row level security;
alter table public.revision_notes enable row level security;

-- Vault tables: read your own rows; no write policies, so only the server writes.
create policy folders_select_own on public.folders
  for select to authenticated using (user_id = (select auth.uid()));
create policy documents_select_own on public.documents
  for select to authenticated using (user_id = (select auth.uid()));
create policy revision_notes_select_own on public.revision_notes
  for select to authenticated using (user_id = (select auth.uid()));

create policy mcp_tokens_select_own on public.mcp_tokens
  for select to authenticated using (user_id = (select auth.uid()));
create policy mcp_tokens_insert_own on public.mcp_tokens
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy mcp_tokens_delete_own on public.mcp_tokens
  for delete to authenticated using (user_id = (select auth.uid()));

-- ---------------------------------------------------------------- storage

-- Objects live at {user_id}/{space}/{folder or _}/{path}; only the server writes them.
-- Storage refuses uploads that no policy allows, so users get read access only.
insert into storage.buckets (id, name, public)
values ('vault-assets', 'vault-assets', false)
on conflict (id) do update set public = false;

create policy vault_assets_select_own on storage.objects
  for select to authenticated
  using (bucket_id = 'vault-assets'
         and (storage.foldername(name))[1] = (select auth.uid())::text);

-- Storage's list API is one level deep; this lists a prefix recursively with sizes.
-- security invoker: users see only what the policy above lets them see.
create or replace function public.vault_objects(prefix text)
returns table (name text, size bigint)
language sql stable security invoker set search_path = '' as $$
  select o.name, coalesce((o.metadata ->> 'size')::bigint, 0)
  from storage.objects o
  where o.bucket_id = 'vault-assets'
    and o.name like replace(replace(replace(rtrim(prefix, '/'), '\', '\\'), '%', '\%'), '_', '\_')
                    || '/%'
  order by o.name;
$$;

revoke execute on function public.vault_objects(text) from public, anon;
grant execute on function public.vault_objects(text) to authenticated, service_role;

-- ---------------------------------------------------------------- realtime

-- One private broadcast topic per user: vault:<user_id>. Events carry coordinates only,
-- never content. Row fields are read through jsonb so each table only needs its own.
create or replace function private.notify_vault_change() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  row_json jsonb;
  folder_row record;
  payload jsonb;
begin
  if tg_op = 'DELETE' then row_json := to_jsonb(old); else row_json := to_jsonb(new); end if;

  if tg_table_name = 'folders' then
    payload := jsonb_build_object(
      'space', row_json ->> 'space', 'folder', row_json ->> 'name', 'filename', null
    );
  else
    select f.space, f.name into folder_row
    from public.folders f where f.id = (row_json ->> 'folder_id')::uuid;
    if not found then return null; end if;
    payload := jsonb_build_object(
      'space', folder_row.space,
      'folder', folder_row.name,
      'filename', case when tg_table_name = 'documents' then row_json ->> 'filename'
                       else '04_cross_questions.md' end
    );
  end if;

  perform realtime.send(
    payload => payload || jsonb_build_object('table', tg_table_name),
    event => lower(tg_op),
    topic => 'vault:' || (row_json ->> 'user_id'),
    private => true
  );
  return null;
end;
$$;

revoke execute on function private.notify_vault_change() from public, anon, authenticated;
revoke execute on function private.touch_updated_at() from public, anon, authenticated;

create trigger folders_notify after insert or update or delete on public.folders
  for each row execute function private.notify_vault_change();
create trigger documents_notify after insert or update or delete on public.documents
  for each row execute function private.notify_vault_change();
create trigger revision_notes_notify after insert on public.revision_notes
  for each row execute function private.notify_vault_change();

-- Subscribers may receive broadcasts only on their own topic.
create policy vault_topic_receive_own on realtime.messages
  for select to authenticated
  using (realtime.messages.extension = 'broadcast'
         and (select realtime.topic()) = 'vault:' || (select auth.uid())::text);
