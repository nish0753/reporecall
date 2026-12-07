"""Diagram rendering: mmdc path, opt-in Kroki fallback, storage and error handling.

Offline tests use a fake `mmdc` and a local HTTP server standing in for Kroki. The real
renderers run only with `-m mmdc` (needs mermaid-cli on PATH) or `-m network`.
"""

from __future__ import annotations

import json
import shutil
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from reporecall import knowledge
from reporecall.harness import diagrams
from reporecall.harness.diagrams import PNG_MAGIC, DiagramError, render_mermaid_to_png
from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import InvalidPathError
from tests.helpers import make_png, png_size

FLOWCHART = """\
flowchart LR
    Client[MCP Client] -->|tool call| Server[RepoRecall MCP]
    Server --> Harness[AST Harness]
    Server --> Vault[(Revision Vault)]
"""

_FAKE_MMDC = """\
#!{python}
import json, sys
from pathlib import Path
args = sys.argv[1:]
Path({log!r}).write_text(json.dumps(args))
src = Path(args[args.index("-i") + 1]).read_text()
if "INVALID" in src:
    sys.stderr.write("Error: Parse error on line 2:\\n    at Object.parseError (x.js:1)\\n")
    sys.exit(1)
Path(args[args.index("-o") + 1]).write_bytes(bytes.fromhex({png!r}))
"""


@pytest.fixture
def fake_mmdc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a fake `mmdc` on PATH that records its argv and writes a PNG."""
    bin_dir, log = tmp_path / "bin", tmp_path / "mmdc-args.json"
    bin_dir.mkdir()
    script = bin_dir / "mmdc"
    script.write_text(_FAKE_MMDC.format(python=sys.executable, log=str(log), png=make_png().hex()))
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    return log


@pytest.fixture
def no_mmdc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(diagrams.shutil, "which", lambda _name: None)


@pytest.fixture
def kroki_stub(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[bytes]]:
    """Local stand-in for kroki.io; records request bodies."""
    received: list[bytes] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append(body)
            ok = self.path == "/mermaid/png" and b"INVALID" not in body
            payload = make_png() if ok else b"Error 400: Syntax error in graph"
            self.send_response(200 if ok else 400)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("REPORECALL_KROKI_URL", f"http://127.0.0.1:{server.server_port}")
    yield received
    server.shutdown()


def test_mmdc_render_saves_hld_png(storage: LocalStorageBackend, fake_mmdc: Path) -> None:
    msg = knowledge.render_diagram_png(storage, "projects", "demo", "hld", FLOWCHART)
    png = storage.read_binary("projects", "demo", "diagrams/hld.png")
    assert png.startswith(PNG_MAGIC) and len(png) > len(PNG_MAGIC)
    assert "![HLD: hld](diagrams/hld.png)" in msg
    assert "](../diagrams/hld.png)" in msg
    args = json.loads(fake_mmdc.read_text())
    assert args[args.index("-s") + 1] == "2"
    assert args[args.index("-b") + 1] == "white"
    assert args[args.index("-t") + 1] == "default"


def test_mmdc_syntax_error_is_reported(fake_mmdc: Path) -> None:
    with pytest.raises(DiagramError, match="Parse error on line 2") as exc:
        render_mermaid_to_png("flowchart LR\n  INVALID -->")
    assert "at Object.parseError" not in str(exc.value)  # stack frames are trimmed


def test_markdown_fences_are_stripped(fake_mmdc: Path, tmp_path: Path) -> None:
    render_mermaid_to_png(f"```mermaid\n{FLOWCHART}```")
    args = json.loads(fake_mmdc.read_text())
    assert Path(args[args.index("-i") + 1]).name == "diagram.mmd"


def test_missing_mmdc_without_opt_in_explains_options(
    no_mmdc: None, kroki_stub: list[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("REPORECALL_ALLOW_KROKI_FALLBACK", raising=False)
    with pytest.raises(DiagramError) as exc:
        render_mermaid_to_png(FLOWCHART)
    message = str(exc.value)
    assert "npm install -g @mermaid-js/mermaid-cli" in message
    assert "REPORECALL_ALLOW_KROKI_FALLBACK=true" in message
    assert kroki_stub == []  # nothing left the machine


@pytest.mark.parametrize("flag", ["false", "0", ""])
def test_kroki_stays_off_unless_truthy(
    flag: str, no_mmdc: None, kroki_stub: list[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REPORECALL_ALLOW_KROKI_FALLBACK", flag)
    with pytest.raises(DiagramError, match="fallback is disabled"):
        render_mermaid_to_png(FLOWCHART)
    assert kroki_stub == []


def test_kroki_fallback_when_opted_in(
    storage: LocalStorageBackend,
    no_mmdc: None,
    kroki_stub: list[bytes],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REPORECALL_ALLOW_KROKI_FALLBACK", "true")
    knowledge.render_diagram_png(storage, "handbooks", "system-design", "hld", FLOWCHART)
    assert storage.read_binary("handbooks", "system-design", "diagrams/hld.png").startswith(
        PNG_MAGIC
    )
    assert kroki_stub == [FLOWCHART.strip().encode()]


def test_kroki_error_is_reported(
    no_mmdc: None, kroki_stub: list[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REPORECALL_ALLOW_KROKI_FALLBACK", "true")
    with pytest.raises(DiagramError, match="HTTP 400.*Syntax error"):
        render_mermaid_to_png("flowchart LR\n  INVALID")


@pytest.mark.parametrize(
    ("name", "diagram_type"), [("HLD", "hld"), ("../x", "hld"), ("a b", "hld"), ("hld", "uml")]
)
def test_render_diagram_validates_inputs(
    storage: LocalStorageBackend, fake_mmdc: Path, name: str, diagram_type: str
) -> None:
    with pytest.raises(InvalidPathError):
        knowledge.render_diagram_png(storage, "projects", "demo", name, FLOWCHART, diagram_type)


def test_empty_source_rejected() -> None:
    with pytest.raises(DiagramError, match="empty"):
        render_mermaid_to_png("   ")


@pytest.mark.mmdc
def test_real_mmdc_compiles_flowchart(storage: LocalStorageBackend) -> None:
    if shutil.which("mmdc") is None:
        pytest.skip("mmdc not on PATH")
    knowledge.render_diagram_png(storage, "projects", "demo", "hld", FLOWCHART)
    png = storage.read_binary("projects", "demo", "diagrams/hld.png")
    assert png.startswith(PNG_MAGIC) and len(png) > 1000
    width, height = png_size(png)
    assert width > 400 and height > 50  # 2x scale produces a crisp, non-trivial image


@pytest.mark.network
def test_real_kroki_compiles_flowchart(
    storage: LocalStorageBackend, no_mmdc: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REPORECALL_ALLOW_KROKI_FALLBACK", "true")
    monkeypatch.delenv("REPORECALL_KROKI_URL", raising=False)
    knowledge.render_diagram_png(storage, "projects", "demo", "hld", FLOWCHART)
    assert storage.read_binary("projects", "demo", "diagrams/hld.png").startswith(PNG_MAGIC)
