"""The MCP adapter: tool registration, argument passing and error mapping."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from reporecall.mcp_server import build_server
from reporecall.storage.local import LocalStorageBackend


def _text(result: Any) -> str:
    return "".join(c.text for c in result.content)


def test_tools_registered(storage: LocalStorageBackend, clones_root: Path) -> None:
    server = build_server(storage, clones_root)
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert names == {
        "ingest_repo",
        "save_document",
        "get_code_slice",
        "save_revision_note",
        "read_vault",
        "render_diagram_png",
        "ingest_resume",
        "attach_file_from_url",
        "get_download_url",
    }


def test_save_and_read_through_mcp(storage: LocalStorageBackend, clones_root: Path) -> None:
    server = build_server(storage, clones_root)
    args = {
        "space": "handbooks",
        "folder": "system-design",
        "filename": "01_intro.md",
        "content": "# Intro\n",
    }
    asyncio.run(server.call_tool("save_document", args))
    result = asyncio.run(
        server.call_tool(
            "read_vault",
            {"space": "handbooks", "folder": "system-design", "filename": "01_intro.md"},
        )
    )
    assert _text(result) == "# Intro\n"


def test_domain_errors_become_tool_errors(storage: LocalStorageBackend, clones_root: Path) -> None:
    server = build_server(storage, clones_root)
    with pytest.raises(ToolError, match="Not a GitHub repository URL"):
        asyncio.run(server.call_tool("ingest_repo", {"github_url": "https://gitlab.com/a/b"}))
    with pytest.raises(ToolError, match="Unknown space"):
        asyncio.run(server.call_tool("read_vault", {"space": "secrets"}))
