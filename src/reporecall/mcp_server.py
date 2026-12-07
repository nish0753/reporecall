"""MCP adapter: registers vault tools on an MCPServer and runs it over stdio."""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import ParamSpec, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from reporecall import vault
from reporecall.config import clones_dir
from reporecall.harness.cloner import HarnessError
from reporecall.storage.base import StorageBackend
from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import VaultError

P = ParamSpec("P")
R = TypeVar("R")

INSTRUCTIONS = """\
RepoRecall stores interview-revision notes in the user's vault. You are the LLM; these
tools are deterministic. Typical flow: ingest_repo(url) → follow the returned vault
contract → save_document for each file, checking every file:line with get_code_slice →
save_revision_note during cross-questioning. Use read_vault to see what already exists.
Spaces: projects/<repo>, resume/<name>, handbooks/<topic>, notes/<YYYY-MM-DD>_<slug>.md."""


def _as_tool_errors(fn: Callable[P, R]) -> Callable[P, R]:
    """Turn domain errors into ToolError so the client sees a clean, actionable message."""

    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except (VaultError, HarnessError) as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


def build_server(storage: StorageBackend, clones_root: Path) -> MCPServer:
    """Build an MCP server bound to one storage backend (one user's vault)."""
    server = MCPServer(name="reporecall", instructions=INSTRUCTIONS)

    @server.tool()
    @_as_tool_errors
    def ingest_repo(github_url: str, branch: str = "main") -> str:
        """Clone or re-sync a GitHub repo, parse it (AST), and save projects/<repo>/manifest.json.

        Returns the vault folder name, what changed since the last ingest, a compact symbol
        map (entry points, classes, functions with line numbers, resolved calls) and the
        vault contract: the exact files and formats you must write next with save_document.
        Pass branch='master' (or another branch) if the repo doesn't use 'main'.
        """
        return vault.ingest_repo(storage, clones_root, github_url, branch)

    @server.tool()
    @_as_tool_errors
    def save_document(space: str, folder: str, filename: str, content: str) -> str:
        """Create or overwrite a Markdown file in the vault.

        space: 'projects' | 'resume' | 'handbooks' | 'notes'.
        folder: the repo, resume or topic name; must be '' for notes.
        filename: relative .md path, e.g. '00_cheatsheet.md', '02_workflows/login.md',
        'chapter-01-basics.md', or for notes '2026-01-31_consistent-hashing.md'.
        04_cross_questions.md is append-only: use save_revision_note for it.
        """
        return vault.save_document(storage, space, folder, filename, content)

    @server.tool()
    @_as_tool_errors
    def get_code_slice(repo: str, file_path: str, start_line: int, end_line: int) -> str:
        """Return exact, line-numbered source lines from the ingested repo's local clone.

        repo: the vault folder name returned by ingest_repo. file_path: repo-relative path
        as shown in the symbol map. Lines are 1-based and inclusive; at most 400 per call.
        Use this to verify every file:line you cite.
        """
        return vault.get_code_slice(clones_root, repo, file_path, start_line, end_line)

    @server.tool()
    @_as_tool_errors
    def save_revision_note(
        space: str, folder: str, step_ref: str, question: str, answer: str
    ) -> str:
        """Append a timestamped Q&A entry to <space>/<folder>/04_cross_questions.md.

        Use during live cross-questioning. step_ref names what is being discussed, e.g.
        'user-login#Step 2' or 'app/auth.py:40'. Never overwrites earlier entries.
        """
        return vault.save_revision_note(storage, space, folder, step_ref, question, answer)

    @server.tool()
    @_as_tool_errors
    def read_vault(space: str = "", folder: str = "", filename: str = "") -> str:
        """Browse or read the vault.

        No arguments: overview of all spaces. space only: its folders (or note files).
        space + folder: files in that folder. space + folder + filename: the file's text
        (Markdown or manifest.json). For notes, use folder=''.
        """
        return vault.read_vault(storage, space, folder, filename)

    return server


def run_stdio() -> None:
    # stdout carries the MCP protocol; logs must go to stderr.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    storage = LocalStorageBackend()
    build_server(storage, clones_dir(storage.root)).run("stdio")
