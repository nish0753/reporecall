-- notify_vault_change read rec.filename for every table, which fails on revision_notes
-- (no such column). Read row fields through jsonb so each table only needs its own.

create or replace function public.notify_vault_change() returns trigger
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

  perform realtime.publish(
    'vault:' || (row_json ->> 'user_id'),
    lower(tg_op),
    payload || jsonb_build_object('table', tg_table_name)
  );
  return null;
end;
$$;
