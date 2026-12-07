"""Deterministic Mermaid → PNG rendering.

The primary renderer is a local `mmdc` (@mermaid-js/mermaid-cli). If it isn't installed,
rendering can fall back to Kroki, but only when
REPORECALL_ALLOW_KROKI_FALLBACK=true, because that sends the diagram source to a
third-party service.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx

from reporecall.config import env_flag
from reporecall.harness.cloner import HarnessError

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_SOURCE_CHARS = 50_000
MMDC_TIMEOUT_S = 90
KROKI_TIMEOUT_S = 30
DEFAULT_KROKI_URL = "https://kroki.io"

INSTALL_HINT = (
    "Install mermaid-cli with `npm install -g @mermaid-js/mermaid-cli` (needs Node 18+) and "
    "make sure `mmdc` is on the MCP server's PATH. Alternatively, set "
    "REPORECALL_ALLOW_KROKI_FALLBACK=true in the server's env to render through "
    "kroki.io; that sends the diagram source to a third-party service."
)


class DiagramError(HarnessError):
    """Rendering failed (bad Mermaid syntax, missing renderer, or service error)."""


def _check_png(data: bytes, source: str) -> bytes:
    if not data.startswith(PNG_MAGIC):
        raise DiagramError(f"{source} did not return a PNG image.")
    return data


def _render_with_mmdc(mmdc: str, mermaid_code: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix="reporecall-mmdc-") as tmp:
        src, out = Path(tmp) / "diagram.mmd", Path(tmp) / "diagram.png"
        src.write_text(mermaid_code, encoding="utf-8")
        cmd = [mmdc, "-i", str(src), "-o", str(out), "-t", "default", "-b", "white", "-s", "2"]
        if puppeteer_cfg := os.environ.get("REPORECALL_PUPPETEER_CONFIG"):
            cmd += ["-p", puppeteer_cfg]  # e.g. {"args": ["--no-sandbox"]} inside Docker
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=MMDC_TIMEOUT_S, check=False
            )
        except subprocess.TimeoutExpired as exc:
            raise DiagramError(f"mmdc timed out after {MMDC_TIMEOUT_S}s.") from exc
        if proc.returncode != 0 or not out.is_file():
            detail = (proc.stderr or proc.stdout).strip()
            lines = [
                ln for ln in detail.splitlines() if ln.strip() and not ln.startswith("    at ")
            ]
            raise DiagramError(
                "mmdc could not render the diagram (check the Mermaid syntax): "
                + " ".join(lines[:8])[:1500]
            )
        return _check_png(out.read_bytes(), "mmdc")


def _render_with_kroki(mermaid_code: str) -> bytes:
    base = os.environ.get("REPORECALL_KROKI_URL", DEFAULT_KROKI_URL).rstrip("/")
    try:
        resp = httpx.post(
            f"{base}/mermaid/png",
            content=mermaid_code.encode("utf-8"),
            headers={"Content-Type": "text/plain", "Accept": "image/png"},
            timeout=KROKI_TIMEOUT_S,
        )
    except httpx.HTTPError as exc:
        raise DiagramError(f"Kroki request failed ({type(exc).__name__}): {exc}") from exc
    if resp.status_code != 200:
        raise DiagramError(
            f"Kroki returned HTTP {resp.status_code} (check the Mermaid syntax): "
            + resp.text.strip()[:1500]
        )
    return _check_png(resp.content, "Kroki")


def render_mermaid_to_png(mermaid_code: str) -> bytes:
    """Render Mermaid source to PNG bytes: light theme, white background, 2x scale."""
    code = mermaid_code.strip()
    if not code:
        raise DiagramError("mermaid_code is empty.")
    if len(code) > MAX_SOURCE_CHARS:
        raise DiagramError(f"Diagram source exceeds {MAX_SOURCE_CHARS} characters.")
    code = code.removeprefix("```mermaid").removesuffix("```").strip()

    if mmdc := shutil.which("mmdc"):
        return _render_with_mmdc(mmdc, code)
    if env_flag("REPORECALL_ALLOW_KROKI_FALLBACK"):
        return _render_with_kroki(code)
    raise DiagramError(
        "`mmdc` is not installed and the Kroki fallback is disabled. " + INSTALL_HINT
    )
