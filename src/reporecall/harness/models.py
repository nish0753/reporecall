"""Pydantic schema for projects/<repo>/manifest.json."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MANIFEST_SCHEMA_VERSION = 1

Language = Literal["python", "javascript", "typescript"]
SymbolKind = Literal["class", "function", "method"]
EntryKind = Literal["http_route", "main", "cli_command"]


class Symbol(BaseModel):
    name: str = Field(description="Qualified name, e.g. 'UserService.create'.")
    kind: SymbolKind
    line: int = Field(description="1-based start line (the def/class line).")
    end_line: int | None = None
    calls: list[str] = Field(default_factory=list, description="Raw callee names, deduplicated.")


class EntryPoint(BaseModel):
    kind: EntryKind
    file: str
    line: int
    name: str = Field(description="Handler symbol, or '__main__' for main blocks.")
    detail: str = Field(
        description="e.g. 'GET /users', 'cli: sync', 'if __name__ == \"__main__\"'."
    )


class FileInfo(BaseModel):
    path: str
    language: Language
    lines: int
    imports: list[str] = Field(default_factory=list)
    symbols: list[Symbol] = Field(default_factory=list)
    entry_points: list[EntryPoint] = Field(default_factory=list)
    parse_error: str | None = None


class CallEdge(BaseModel):
    caller: str = Field(description="'path::Qualified.name' of the calling symbol.")
    callee: str = Field(description="'path::Qualified.name' of the resolved callee.")


class ManifestStats(BaseModel):
    files_parsed: int
    files_skipped: int
    symbols: int
    entry_points: int
    call_edges: int


class Manifest(BaseModel):
    schema_version: int = MANIFEST_SCHEMA_VERSION
    repo: str = Field(description="Vault folder name under projects/.")
    repo_url: str
    branch: str
    last_commit_sha: str
    updated_at: str
    stats: ManifestStats
    entry_points: list[EntryPoint] = Field(default_factory=list)
    files: dict[str, FileInfo] = Field(default_factory=dict)
    call_edges: list[CallEdge] = Field(default_factory=list)
