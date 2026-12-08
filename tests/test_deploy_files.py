"""Static checks on the Docker image definition (no Docker needed)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text()


def test_image_runs_the_hosted_server_as_non_root() -> None:
    assert "FROM python:3.11-slim-bookworm" in DOCKERFILE
    assert "@mermaid-js/mermaid-cli@" in DOCKERFILE and "chromium" in DOCKERFILE
    assert "USER app" in DOCKERFILE and "--uid 1000" in DOCKERFILE
    assert 'exec reporecall serve --host 0.0.0.0 --port \\"$PORT\\"' in DOCKERFILE
    assert "/healthz" in DOCKERFILE


def test_puppeteer_config_matches_the_image() -> None:
    assert "REPORECALL_PUPPETEER_CONFIG=/app/docker/puppeteer.json" in DOCKERFILE
    config = json.loads((ROOT / "docker" / "puppeteer.json").read_text())
    assert config["executablePath"] == "/usr/bin/chromium"
    assert "--no-sandbox" in config["args"]


def test_secrets_stay_out_of_the_build_context() -> None:
    ignored = (ROOT / ".dockerignore").read_text().splitlines()
    for entry in (".env", ".env.*", ".git", ".venv", ".insforge", "ui/node_modules"):
        assert entry in ignored
    for secret in ("SUPABASE_SECRET_KEY", "SUPABASE_PUBLISHABLE_KEY", "sb_secret_", "ARG "):
        assert secret not in DOCKERFILE  # keys come from the host's environment at runtime


def test_image_serves_the_viewer() -> None:
    assert "RUN npx vite build" in DOCKERFILE
    assert "COPY --from=ui /ui/dist ./ui-dist" in DOCKERFILE
    assert "REPORECALL_UI_DIST=/app/ui-dist" in DOCKERFILE
