"""Static checks on the Supabase migration (no database needed)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

MIGRATIONS = sorted((Path(__file__).parents[1] / "supabase" / "migrations").glob("*.sql"))
SQL = "\n".join(p.read_text() for p in MIGRATIONS)
TABLES = [
    "mcp_tokens",
    "folders",
    "documents",
    "revision_notes",
    "oauth_clients",
    "oauth_codes",
]
VAULT_TABLES = ["folders", "documents", "revision_notes"]


def _policies(table: str) -> list[tuple[str, str]]:
    pattern = rf"create policy \w+ on public\.{table}\s+for (\w+) to (\w+)"
    return re.findall(pattern, SQL)


@pytest.mark.parametrize("table", TABLES)
def test_every_table_has_rls(table: str) -> None:
    assert f"create table public.{table} (" in SQL
    assert re.search(rf"alter table public\.{table}\s+enable row level security", SQL)


@pytest.mark.parametrize("table", VAULT_TABLES)
def test_vault_tables_are_select_only_for_users(table: str) -> None:
    assert _policies(table) == [("select", "authenticated")]


def test_token_policies() -> None:
    assert sorted(_policies("mcp_tokens")) == [
        ("delete", "authenticated"),
        ("insert", "authenticated"),
        ("select", "authenticated"),
    ]
    assert "grant insert (token_hash, label) on public.mcp_tokens to authenticated" in SQL


def test_migration_filenames() -> None:
    assert MIGRATIONS
    for path in MIGRATIONS:
        assert re.fullmatch(r"\d{14}_[a-z0-9_]+\.sql", path.name), path.name
        assert not re.search(r"^\s*(begin|commit|rollback)\s*;", path.read_text(), re.I | re.M)


def test_every_public_policy_scopes_to_the_user() -> None:
    bodies = re.findall(r"create policy \w+ on public\..*?;", SQL, flags=re.S)
    assert len(bodies) == 6
    for body in bodies:
        assert "(select auth.uid())" in body, body


def _grants(role: str) -> str:
    return " ".join(re.findall(rf"grant [^;]*? to [^;]*\b{role}\b[^;]*;", SQL, flags=re.S))


def test_oauth_tables_are_server_only() -> None:
    assert _policies("oauth_clients") == [] and _policies("oauth_codes") == []
    assert "oauth" not in _grants("authenticated") and "anon" not in re.sub(
        r"from public, anon", "", " ".join(re.findall(r"grant [^;]*;", SQL))
    )


def test_every_table_is_revoked_then_granted_explicitly() -> None:
    # New Supabase projects don't expose tables to the Data API; grants must be explicit.
    revoke = re.search(r"revoke all on (public\..*?) from public, anon, authenticated;", SQL, re.S)
    assert revoke
    for table in TABLES:
        assert f"public.{table}" in revoke.group(1)
        assert f"public.{table}" in _grants("service_role")


def test_users_cannot_write_the_vault_or_mint_oauth_tokens() -> None:
    granted = _grants("authenticated")
    assert "grant select on public.folders, public.documents, public.revision_notes" in granted
    assert "grant insert (token_hash, label) on public.mcp_tokens to authenticated" in SQL
    vault = r"public\.(folders|documents|revision_notes)"
    assert not re.search(rf"grant [^;]*(insert|update)[^;(]*on {vault}", granted)
    assert "check ((kind = 'manual') = (client_id is null))" in SQL


def test_storage_is_path_scoped_and_server_written() -> None:
    assert "(storage.foldername(name))[1] = (select auth.uid())::text" in SQL
    storage_policies = re.findall(r"create policy \w+ on storage\.objects\s+for (\w+)", SQL)
    assert storage_policies == ["select"]  # no user write policy: Storage refuses uploads
    assert "values ('vault-assets', 'vault-assets', false)" in SQL
    assert "security invoker" in SQL.split("function public.vault_objects")[1].split("$$")[0]


def test_realtime_is_per_user_and_private() -> None:
    assert "topic => 'vault:' || (row_json ->> 'user_id')" in SQL
    assert "private => true" in SQL
    assert "(select realtime.topic()) = 'vault:' || (select auth.uid())::text" in SQL
    for table in ("folders", "documents", "revision_notes"):
        assert (
            f"on public.{table}\n  for each row execute function private.notify_vault_change()"
            in SQL
        )


def test_privileged_functions_live_outside_the_api() -> None:
    assert "language plpgsql security definer" in SQL
    for body in re.findall(r"create or replace function (\S+)\(", SQL):
        if body != "public.vault_objects":
            assert body.startswith("private."), body


def test_documents_cannot_cross_users() -> None:
    for table in ("documents", "revision_notes"):
        assert re.search(
            rf"constraint {table}_folder_fk foreign key \(folder_id, user_id\)\s+"
            r"references public\.folders \(id, user_id\)",
            SQL,
        )
