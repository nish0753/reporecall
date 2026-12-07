"""Static checks on the InsForge migration (no database needed)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

MIGRATIONS = sorted((Path(__file__).parents[1] / "migrations").glob("*.sql"))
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
        assert re.fullmatch(r"\d{14}_[a-z0-9-]+\.sql", path.name), path.name
        assert not re.search(r"^\s*(begin|commit|rollback)\s*;", path.read_text(), re.I | re.M)


def test_every_public_policy_scopes_to_the_user() -> None:
    bodies = re.findall(r"create policy \w+ on public\..*?;", SQL, flags=re.S)
    assert len(bodies) == 6
    for body in bodies:
        assert "(select auth.uid())" in body, body


def test_oauth_tables_are_server_only() -> None:
    assert _policies("oauth_clients") == [] and _policies("oauth_codes") == []
    assert "revoke all on public.oauth_clients, public.oauth_codes from anon, authenticated" in SQL


def test_users_cannot_mint_oauth_tokens() -> None:
    assert "revoke all on public.mcp_tokens from authenticated" in SQL
    assert "check ((kind = 'manual') = (client_id is null))" in SQL


def test_storage_is_path_scoped_and_server_written() -> None:
    assert "(storage.foldername(key))[1] = (select auth.jwt() ->> 'sub')" in SQL
    for op in ("insert", "update", "delete"):
        assert re.search(
            rf"as restrictive for {op} to authenticated .*?bucket <> 'vault-assets'", SQL
        ), op


def test_realtime_is_per_user() -> None:
    assert "'vault:' || (row_json ->> 'user_id')" in SQL
    assert "realtime.channel_name() = 'vault:' || (select auth.uid())::text" in SQL
    assert "alter table realtime.messages enable row level security" in SQL
    for table in ("folders", "documents", "revision_notes"):
        assert (
            f"on public.{table}\n  for each row execute function public.notify_vault_change()"
            in SQL
        )


def test_documents_cannot_cross_users() -> None:
    for table in ("documents", "revision_notes"):
        assert re.search(
            rf"constraint {table}_folder_fk foreign key \(folder_id, user_id\)\s+"
            r"references public\.folders \(id, user_id\)",
            SQL,
        )
