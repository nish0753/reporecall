"""Viewer API (TestClient) and the live SSE stream (a real uvicorn server + watchdog)."""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from reporecall import vault
from reporecall.harness.cloner import RepoRef
from reporecall.storage.local import LocalStorageBackend
from reporecall.web_server import create_app
from tests.helpers import make_pdf, make_png
from tests.test_web_parsing import WORKFLOW


@pytest.fixture
def populated(storage: LocalStorageBackend) -> LocalStorageBackend:
    storage.save_manifest(
        "demo",
        {
            "repo_url": "https://github.com/me/demo",
            "branch": "main",
            "last_commit_sha": "a" * 40,
            "updated_at": "2026-12-07T10:00:00Z",
            "files": {"huge": "not returned in the tree"},
        },
    )
    storage.write_file("projects", "demo", "00_cheatsheet.md", "# demo\n")
    storage.write_file("projects", "demo", "02_workflows/fetch-user.md", WORKFLOW)
    storage.save_binary("projects", "demo", "diagrams/hld.png", make_png())
    vault.save_revision_note(storage, "projects", "demo", "fetch-user#Step 1", "Q1?", "A1.")
    storage.write_file("resume", "jane", "resume_parsed.md", "# Resume\n")
    storage.save_binary("resume", "jane", "resume.pdf", make_pdf(["Jane"]))
    storage.write_file("notes", "", "2026-12-01_older.md", "# Older\n")
    storage.write_file("notes", "", "2026-12-07_caching.md", "# Caching\n")
    storage.save_binary("notes", "", "diagrams/cache.png", make_png())
    return storage


@pytest.fixture
def client(populated: LocalStorageBackend, clones_root: Path) -> Iterator[TestClient]:
    with TestClient(create_app(populated, clones_root=clones_root)) as c:
        yield c


def test_tree_shapes(client: TestClient) -> None:
    spaces = {s["space"]: s for s in client.get("/api/vault/tree").json()["spaces"]}
    assert list(spaces) == ["projects", "resume", "handbooks", "notes"]

    demo = spaces["projects"]["folders"][0]
    assert demo["name"] == "demo"
    assert demo["meta"] == {
        "repo_url": "https://github.com/me/demo",
        "branch": "main",
        "last_commit_sha": "a" * 40,
        "updated_at": "2026-12-07T10:00:00Z",
    }
    assert "02_workflows/fetch-user.md" in demo["files"]

    resume = spaces["resume"]["folders"][0]
    assert resume["files"] == ["resume.pdf", "resume_parsed.md"] and resume["meta"] is None

    notes = spaces["notes"]
    assert notes["flat"] is True and notes["folders"] == []
    # Flat files only (no diagrams/ subfolder), newest first.
    assert notes["files"] == ["2026-12-07_caching.md", "2026-12-01_older.md"]


def test_file_with_parsed_workflow(client: TestClient) -> None:
    doc = client.get(
        "/api/vault/file",
        params={
            "space": "projects",
            "folder": "demo",
            "path": "02_workflows/fetch-user.md",
            "parse": "true",
        },
    ).json()
    assert doc["kind"] == "workflow"
    assert [s["title"] for s in doc["workflow"]["steps"]] == [
        "Route handler",
        "Lookup",
        "No code line",
    ]
    plain = client.get(
        "/api/vault/file",
        params={"space": "projects", "folder": "demo", "path": "02_workflows/fetch-user.md"},
    ).json()
    assert "workflow" not in plain and plain["content"] == WORKFLOW


def test_file_with_parsed_cross_questions_and_notes(client: TestClient) -> None:
    doc = client.get(
        "/api/vault/file",
        params={
            "space": "projects",
            "folder": "demo",
            "path": "04_cross_questions.md",
            "parse": "true",
        },
    ).json()
    assert [(e["step_ref"], e["question"]) for e in doc["entries"]] == [
        ("fetch-user#Step 1", "Q1?")
    ]
    note = client.get("/api/vault/file", params={"space": "notes", "path": "2026-12-07_caching.md"})
    assert note.json()["content"] == "# Caching\n"


def test_assets(client: TestClient) -> None:
    png = client.get("/api/vault/assets/projects/demo/diagrams/hld.png")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")
    assert png.headers["content-disposition"].startswith("inline")

    pdf = client.get("/api/vault/assets/resume/jane/resume.pdf")
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    dl = client.get("/api/vault/assets/resume/jane/resume.pdf", params={"download": "true"})
    assert dl.headers["content-disposition"] == 'attachment; filename="resume.pdf"'

    flat = client.get("/api/vault/assets/notes/_/diagrams/cache.png")
    assert flat.status_code == 200


@pytest.mark.parametrize("download", [False, True])
def test_html_asset_is_served_as_attachment_not_text_html(
    populated: LocalStorageBackend, clones_root: Path, download: bool
) -> None:
    """Security regression: stored HTML must never render on the viewer's origin."""
    page = "<!DOCTYPE html><script>fetch('/api/vault/tree')</script>"
    vault.save_document(populated, "handbooks", "web", "demo.html", page)
    vault.save_document(populated, "notes", "", "2026-12-08_demo.html", page)
    with TestClient(create_app(populated, clones_root=clones_root)) as c:
        for url in (
            "/api/vault/assets/handbooks/web/demo.html",
            "/api/vault/assets/notes/_/2026-12-08_demo.html",
            "/api/vault/assets/projects/demo/00_cheatsheet.md",
        ):
            r = c.get(url, params={"download": "true"} if download else None)
            assert r.status_code == 200
            assert r.headers["content-type"] == "application/octet-stream"
            assert r.headers["content-disposition"].startswith("attachment;")
            assert r.headers["x-content-type-options"] == "nosniff"
            assert "sandbox" in r.headers["content-security-policy"]
        # Never as a rendered document either.
        doc = c.get(
            "/api/vault/file", params={"space": "handbooks", "folder": "web", "path": "demo.html"}
        )
        assert doc.status_code == 400


def test_csv_is_a_text_document(populated: LocalStorageBackend, clones_root: Path) -> None:
    vault.save_document(populated, "handbooks", "web", "data.csv", "a,b\n1,2\n")
    with TestClient(create_app(populated, clones_root=clones_root)) as c:
        r = c.get(
            "/api/vault/file", params={"space": "handbooks", "folder": "web", "path": "data.csv"}
        )
        assert r.status_code == 200 and r.json()["content"] == "a,b\n1,2\n"


@pytest.mark.parametrize(
    ("url", "status"),
    [
        ("/api/vault/assets/projects/demo/diagrams/missing.png", 404),
        ("/api/vault/assets/projects/demo/..%2F..%2Fsecret.png", 400),
        ("/api/vault/assets/secrets/demo/x.png", 400),
        ("/api/vault/file?space=projects&folder=demo&path=diagrams/hld.png", 400),
        ("/api/vault/file?space=projects&folder=demo&path=nope.md", 404),
    ],
)
def test_errors(client: TestClient, url: str, status: int) -> None:
    assert client.get(url).status_code == status


def test_rejects_foreign_host_header(client: TestClient) -> None:
    assert client.get("/api/vault/tree", headers={"Host": "evil.example"}).status_code == 400


def test_code_snippet(populated: LocalStorageBackend, clones_root: Path, repo_ref: RepoRef) -> None:
    vault.ingest_ref(populated, clones_root, repo_ref)
    with TestClient(create_app(populated, clones_root=clones_root)) as c:
        body = c.get(
            "/api/vault/code",
            params={"repo": "sample-app", "path": "app/service.py", "start": 5, "end": 6},
        ).json()
        assert body["lines"] == [
            "    def fetch(self, user_id: int) -> dict:",
            "        return self._lookup(user_id)",
        ]
        assert (
            c.get(
                "/api/vault/code",
                params={"repo": "sample-app", "path": "../x", "start": 1, "end": 2},
            ).status_code
            == 400
        )


def test_events_disabled_without_watch_root(client: TestClient) -> None:
    assert client.get("/api/events").status_code == 404
    assert client.get("/api/health").json() == {"ok": True, "live": False}


# -- live SSE ----------------------------------------------------------------


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def live_server(storage: LocalStorageBackend) -> Iterator[str]:
    app = create_app(storage, watch_root=storage.root)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    yield base
    server.should_exit = True
    thread.join(timeout=5)


def _next_event(lines: Iterator[str], match: dict[str, str], timeout: float) -> dict[str, str]:
    deadline = time.monotonic() + timeout
    for line in lines:
        if line.startswith("data: "):
            payload = json.loads(line[6:])
            if all(payload.get(k) == v for k, v in match.items()):
                return payload
        if time.monotonic() > deadline:
            break
    raise AssertionError(f"no event matching {match} within {timeout}s")


def test_sse_emits_file_updated_within_200ms(
    storage: LocalStorageBackend, live_server: str
) -> None:
    storage.write_file("projects", "demo", "00_cheatsheet.md", "# warm-up\n")
    latencies = []
    with httpx.stream("GET", f"{live_server}/api/events", timeout=10) as resp:
        assert resp.headers["content-type"].startswith("text/event-stream")
        lines = resp.iter_lines()
        _next_event(lines, {"event": "ready"}, timeout=5)
        time.sleep(0.3)  # let the observer settle after startup

        for i in range(5):
            start = time.monotonic()
            vault.save_revision_note(storage, "projects", "demo", f"s{i}", f"Q{i}?", "A.")
            event = _next_event(
                lines, {"event": "file_updated", "filename": "04_cross_questions.md"}, timeout=5
            )
            latencies.append(time.monotonic() - start)
            assert event["space"] == "projects" and event["folder"] == "demo"
            assert event["timestamp"].endswith("Z")
            time.sleep(0.05)

        vault.save_document(storage, "notes", "", "2026-12-07_live.md", "# live\n")
        note = _next_event(lines, {"filename": "2026-12-07_live.md"}, timeout=5)
        assert note["space"] == "notes" and note["folder"] == ""

    # The spec's target: events within 200 ms of an MCP write (median over 5 writes).
    print("SSE latencies (ms):", [round(x * 1000) for x in latencies])
    assert sorted(latencies)[len(latencies) // 2] < 0.2, latencies


def test_sse_ignores_clone_cache_and_temp_files(storage: LocalStorageBackend) -> None:
    from reporecall.web.watcher import classify

    root = storage.root
    assert classify(root, str(root / ".clones/demo/app.py")) is None
    assert classify(root, str(root / "projects/demo/.00_cheatsheet.md.abc.tmp")) is None
    assert classify(root, str(root / "projects/demo")) is None
    assert classify(root, str(root / "projects/demo/02_workflows/a.md")) == {
        "space": "projects",
        "folder": "demo",
        "filename": "02_workflows/a.md",
    }
    assert classify(root, str(root / "notes/2026-12-07_x.md")) == {
        "space": "notes",
        "folder": "",
        "filename": "2026-12-07_x.md",
    }


def test_connect_info_launches_this_install(tmp_path: Path) -> None:
    import sys

    from fastapi.testclient import TestClient

    from reporecall.storage.local import LocalStorageBackend
    from reporecall.web_server import create_app

    storage = LocalStorageBackend(root=tmp_path / "vault")
    client = TestClient(create_app(storage, watch_root=storage.root))
    info = client.get("/api/connect").json()
    assert info["command"] == sys.executable
    assert info["args"] == ["-m", "reporecall.cli", "mcp"]
    assert info["env"]["REPORECALL_VAULT_DIR"] == str(storage.root)
    assert (Path(info["env"]["PYTHONPATH"]) / "reporecall" / "__init__.py").is_file()
    assert "/usr/bin" in info["env"]["PATH"]
