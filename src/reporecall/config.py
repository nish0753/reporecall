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


def github_token() -> str | None:
    """Optional token for private GitHub repos. Never log or persist it."""
    return os.environ.get("GITHUB_TOKEN", "").strip() or None


def env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}
