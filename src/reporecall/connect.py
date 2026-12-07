"""How an AI client should launch this local RepoRecall MCP server (for the viewer's
Connect AI dialog). Paths are this machine's, so the snippets work as pasted."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Any

import reporecall

SYSTEM_PATH = ["/usr/local/bin", "/opt/homebrew/bin", "/usr/bin", "/bin"]


def local_mcp_launch(vault_root: Path | None) -> dict[str, Any]:
    """`command`, `args` and `env` for a stdio MCP client config."""
    src = Path(reporecall.__file__).resolve().parents[1]
    env: dict[str, str] = {
        # The venv's .pth file can be hidden on iCloud Desktop, so point at src explicitly.
        "PYTHONPATH": str(src),
    }
    if vault_root is not None:
        env["REPORECALL_VAULT_DIR"] = str(vault_root)
    # GUI clients don't inherit the shell PATH; diagrams need mmdc and node on it.
    tool_dirs: list[str] = []
    for tool in ("mmdc", "node", "git"):
        found = shutil.which(tool)
        if found and (d := str(Path(found).parent)) not in tool_dirs:
            tool_dirs.append(d)
    env["PATH"] = os.pathsep.join(tool_dirs + [d for d in SYSTEM_PATH if d not in tool_dirs])
    return {
        "command": sys.executable,
        "args": ["-m", "reporecall.cli", "mcp"],
        "env": env,
        "mmdc_found": shutil.which("mmdc") is not None,
    }
