"""MCP adapter: registers vault tools on an MCPServer (local stdio or hosted HTTP)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any, ParamSpec, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from reporecall import attachments, knowledge, vault
from reporecall.config import clones_dir
from reporecall.harness.cloner import HarnessError
from reporecall.storage.base import StorageBackend
from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import VaultError

P = ParamSpec("P")
R = TypeVar("R")

INSTRUCTIONS = """\
RepoRecall stores interview-revision notes in the user's vault. You are the LLM; these
tools are deterministic. Write for someone revising in 5-10 minutes without an AI.

- Repos: ingest_repo(url) → follow the returned contract → save_document per file, verifying
  every file:line with get_code_slice → render_diagram_png for HLD/LLD → save_revision_note
  during cross-questioning.
- Resumes: the user shares a resume in chat (attachment or paste). Call ingest_resume only
  when they ask to revise it with RepoRecall or agree to it, passing the resume TEXT, then
  follow the returned contract. Nothing is saved to the vault without the user's consent.
- Handbooks: when asked for a study guide, save chapters with save_document(space="handbooks",
  folder="<topic-slug>", filename="NN_<chapter-slug>.md"), starting with 00_overview.md
  (chapter list + key takeaways). Each chapter: '# <Title>', short sections, a '## Key
  Takeaways' list, and '### Q:' practice questions at the end. Diagrams via
  render_diagram_png(space="handbooks", folder="<topic-slug>", ...).
- Notes: when asked to save a discussion, save_document(space="notes", folder="",
  filename="YYYY-MM-DD_<slug>.md") with '# <Title>', '## Summary', '## Details',
  '## Key Takeaways'.
- Other files: save_document also takes .txt, .json, .csv and .html (e.g. a self-contained
  page the user wants kept), up to 2 MiB. In notes they're named YYYY-MM-DD_<slug>.<ext> too.
- Files the user wants kept (a PDF, image, recording, page): attach_file_from_url(space,
  folder, filename, url) with a public https URL; never paste file bytes into a tool call.
  get_download_url(space, folder, path) gives the user a link to any stored file.
- Use read_vault to see what exists before writing; update rather than duplicate."""


def _as_tool_errors(fn: Callable[P, R]) -> Callable[P, R]:
    """Turn domain errors into ToolError so the client sees a clean, actionable message."""

    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except (VaultError, HarnessError) as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


CLOUD_NOTE = """
- This is the hosted RepoRecall server: public GitHub repos only, and resumes as text only
  (it can't read files from the user's computer)."""


@dataclass(frozen=True)
class ServerMode:
    """What differs between the local stdio server and the hosted server."""

    storage: Callable[[], StorageBackend]  # resolved per tool call (per user when hosted)
    ingest: Callable[[StorageBackend, str, str | None], str]
    code_slice: Callable[[StorageBackend, str, str, int, int], str]
    allow_pdf_path: bool
    instructions: str
    fetch_file: attachments.Fetcher = attachments.default_fetcher
    attach_quota_bytes: int | None = None  # per-user bucket quota (hosted only)
    viewer_url: str | None = None  # where get_download_url sends text documents (hosted)


def local_mode(storage: StorageBackend, clones_root: Path) -> ServerMode:
    return ServerMode(
        storage=lambda: storage,
        ingest=lambda st, url, branch: vault.ingest_repo(st, clones_root, url, branch),
        code_slice=lambda _st, repo, path, a, b: vault.get_code_slice(
            clones_root, repo, path, a, b
        ),
        allow_pdf_path=True,
        instructions=INSTRUCTIONS,
    )


def cloud_mode(
    storage: Callable[[], StorageBackend],
    fetch: vault.SourceFetcher,
    *,
    viewer_url: str | None = None,
) -> ServerMode:
    return ServerMode(
        storage=storage,
        ingest=vault.ingest_repo_ephemeral,
        code_slice=lambda st, repo, path, a, b: vault.get_code_slice_remote(
            st, fetch, repo, path, a, b
        ),
        allow_pdf_path=False,
        instructions=INSTRUCTIONS + CLOUD_NOTE,
        attach_quota_bytes=attachments.CLOUD_QUOTA_BYTES,
        viewer_url=viewer_url,
    )


def build_server(storage: StorageBackend, clones_root: Path) -> MCPServer:
    """Build a local MCP server bound to one storage backend (one user's vault)."""
    return build_mode_server(local_mode(storage, clones_root))


def build_mode_server(mode: ServerMode, **server_kwargs: Any) -> MCPServer:
    """Register the vault tools. server_kwargs go to MCPServer (auth, token_verifier)."""
    server = MCPServer(name="reporecall", instructions=mode.instructions, **server_kwargs)

    @server.tool()
    @_as_tool_errors
    def ingest_repo(github_url: str, branch: str = "") -> str:
        """Clone or re-sync a GitHub repo, parse it (AST), and save projects/<repo>/manifest.json.

        Returns the vault folder name, what changed since the last ingest, a compact symbol
        map (entry points, classes, functions with line numbers, resolved calls) and the
        vault contract: the exact files and formats you must write next with save_document.
        Leave branch empty to use the repo's default branch; pass one to override.
        Private repos work only on a local server with GITHUB_TOKEN set.
        """
        return mode.ingest(mode.storage(), github_url, branch or None)

    @server.tool()
    @_as_tool_errors
    def save_document(space: str, folder: str, filename: str, content: str) -> str:
        """Create or overwrite a text file in the vault (at most 2 MiB).

        space: 'projects' | 'resume' | 'handbooks' | 'notes'.
        folder: the repo, resume or topic name; must be '' for notes.
        filename: relative path ending in .md, .txt, .json, .csv or .html, e.g.
        '00_cheatsheet.md', '02_workflows/login.md', 'chapter-01-basics.md', or for notes
        '2026-01-31_consistent-hashing.md'. Revision content is Markdown; use .html only to
        keep a self-contained page you built (the viewer offers it as a download, never
        renders it, and read_vault won't return it as text).
        04_cross_questions.md is append-only: use save_revision_note for it.
        """
        return vault.save_document(mode.storage(), space, folder, filename, content)

    @server.tool()
    @_as_tool_errors
    def get_code_slice(repo: str, file_path: str, start_line: int, end_line: int) -> str:
        """Return exact, line-numbered source lines of the ingested repo at its ingested commit.

        repo: the vault folder name returned by ingest_repo. file_path: repo-relative path
        as shown in the symbol map. Lines are 1-based and inclusive; at most 400 per call.
        Use this to verify every file:line you cite.
        """
        return mode.code_slice(mode.storage(), repo, file_path, start_line, end_line)

    @server.tool()
    @_as_tool_errors
    def save_revision_note(
        space: str, folder: str, step_ref: str, question: str, answer: str
    ) -> str:
        """Append a timestamped Q&A entry to <space>/<folder>/04_cross_questions.md.

        Use during live cross-questioning. step_ref names what is being discussed, e.g.
        'user-login#Step 2' or 'app/auth.py:40'. Never overwrites earlier entries.
        """
        return vault.save_revision_note(mode.storage(), space, folder, step_ref, question, answer)

    @server.tool()
    @_as_tool_errors
    def read_vault(space: str = "", folder: str = "", filename: str = "") -> str:
        """Browse or read the vault.

        No arguments: overview of all spaces. space only: its folders (or note files).
        space + folder: files in that folder. space + folder + filename: the file's text
        (.md, .txt, .json, .csv; other files, .html included, return only their size).
        For notes, use folder=''.
        """
        return vault.read_vault(mode.storage(), space, folder, filename)

    @server.tool()
    @_as_tool_errors
    def render_diagram_png(
        space: str, folder: str, name: str, mermaid_code: str, diagram_type: str = "hld"
    ) -> str:
        """Render Mermaid source to a PNG saved at <space>/<folder>/diagrams/<name>.png.

        Use for HLDs (components and data stores, e.g. `flowchart LR`) and LLDs
        (`sequenceDiagram`, `classDiagram`) in projects or handbooks. name: lowercase slug
        such as 'hld' or 'lld-login-sequence'. diagram_type: 'hld' or 'lld'. Returns the
        Markdown image snippet to paste into 01_architecture.md or a chapter. On a syntax
        error, fix the Mermaid and call again.
        """
        return knowledge.render_diagram_png(
            mode.storage(), space, folder, name, mermaid_code, diagram_type
        )

    @server.tool()
    @_as_tool_errors
    def attach_file_from_url(space: str, folder: str, filename: str, url: str) -> str:
        """Download a file from a public https:// URL and keep it in the vault.

        The server fetches it, so the bytes never pass through you. Saved at
        <space>/<folder>/attachments/<filename>; for notes (folder='') the filename must be
        dated like a note, 'YYYY-MM-DD_<slug>.<ext>', and sits beside the notes.
        filename: your choice of name (not taken from the URL), lowercase extension one of
        pdf, png, jpg, jpeg, gif, webp, svg, mp3, m4a, wav, ogg, mp4, webm, mov, txt, md,
        csv, json, html. At most 25 MiB. Private-network and non-HTTPS URLs are refused.
        Only attach what the user asked to keep.
        """
        return attachments.attach_file_from_url(
            mode.storage(),
            space,
            folder,
            filename,
            url,
            fetch=mode.fetch_file,
            quota_bytes=mode.attach_quota_bytes,
        )

    @server.tool()
    @_as_tool_errors
    def get_download_url(space: str, folder: str, path: str) -> str:
        """A link the user can open to download a vault file (attachment, diagram, page).

        path: the file's path in the folder, as read_vault lists it, e.g.
        'attachments/paper.pdf' or 'diagrams/hld.png'. For notes, folder=''.
        Hosted: bucket files get a signed link that expires (the reply says when); text
        documents get a viewer link instead. Local: the file's location on this computer.
        """
        return attachments.get_download_url(
            mode.storage(), space, folder, path, viewer_url=mode.viewer_url
        )

    @server.tool()
    @_as_tool_errors
    def ingest_resume(name: str, resume_text_or_pdf_path: str) -> str:
        """Load a resume into resume/<name>/ and return its text plus the resume contract.

        Call only when the user asks for it or agrees. Text writes nothing by itself.
        resume_text_or_pdf_path: preferably the resume text the user shared in chat. On the
        local server it may also be an absolute path to a local .pdf (its text is extracted
        and a copy is saved as resume.pdf). Then follow the contract: ask before saving
        resume_parsed.md, project_recall_map.md, grill_questions.md or practice Q&A.
        """
        return knowledge.ingest_resume(
            mode.storage(), name, resume_text_or_pdf_path, allow_pdf_path=mode.allow_pdf_path
        )

    return server


def run_stdio() -> None:
    # stdout carries the MCP protocol; logs must go to stderr.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    storage = LocalStorageBackend()
    build_server(storage, clones_dir(storage.root)).run("stdio")
