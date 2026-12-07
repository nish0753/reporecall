"""Runtime configuration from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_VAULT_DIR = Path.home() / ".repo-vault"


def vault_dir() -> Path:
    """Vault root: $REPORECALL_VAULT_DIR or ~/.repo-vault."""
    override = os.environ.get("REPORECALL_VAULT_DIR")
    return Path(override).expanduser() if override else DEFAULT_VAULT_DIR


def clones_dir(root: Path | None = None) -> Path:
    """Local clone cache. It lives beside the vault content but is not vault content."""
    return (root or vault_dir()) / ".clones"
