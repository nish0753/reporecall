"""Static checks on the Supabase migration (no database needed)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SQL = (Path(__file__).parents[1] / "supabase" / "migrations" / "001_init.sql").read_text()
TABLES = ["mcp_tokens", "folders", "documents", "revision_notes"]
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


def test_every_policy_scopes_to_the_user() -> None:
    bodies = re.findall(r"create policy .*?;", SQL, flags=re.S)
    assert len(bodies) == 7
    for body in bodies:
        assert "(select auth.uid())" in body, body


def test_storage_and_realtime() -> None:
    assert "values ('vault-assets', 'vault-assets', false)" in SQL
    assert "(storage.foldername(name))[1] = (select auth.uid())::text" in SQL
    assert "add table public.folders, public.documents, public.revision_notes" in SQL


def test_documents_cannot_cross_users() -> None:
    for table in ("documents", "revision_notes"):
        assert re.search(
            rf"constraint {table}_folder_fk foreign key \(folder_id, user_id\)\s+"
            r"references public\.folders \(id, user_id\)",
            SQL,
        )
