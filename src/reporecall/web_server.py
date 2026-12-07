"""Read-only vault viewer API: tree, documents, assets, code snippets and live SSE events.

The viewer reads through the same StorageBackend as the MCP tools. It is bound to
localhost by default, because the vault holds personal data (resumes).
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from reporecall.storage.base import StorageBackend
from reporecall.storage.paths import (
    FLAT_SPACES,
    InvalidPathError,
    NotFoundError,
    validate_folder,
    validate_rel_path,
    validate_space,
)
from reporecall.vault import read_code_lines
from reporecall.web.parsing import (
    doc_kind,
    parse_cross_questions,
    parse_interview_qa,
    parse_workflow,
)
from reporecall.web.watcher import VaultEventHub

log = logging.getLogger(__name__)

FLAT_FOLDER_TOKEN = "_"  # stands in for the empty folder of flat spaces in asset URLs
ASSET_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
}
TEXT_SUFFIXES = (".md", ".json", ".txt")
SSE_KEEPALIVE_S = 15.0
LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]", "testserver"]


def _manifest_meta(storage: StorageBackend, folder: str) -> dict[str, Any] | None:
    manifest = storage.get_manifest(folder)
    if not manifest:
        return None
    keys = ("repo_url", "branch", "last_commit_sha", "updated_at")
    return {k: manifest.get(k) for k in keys}


def build_tree(storage: StorageBackend) -> dict[str, Any]:
    spaces = []
    for space in storage.list_spaces():
        if space in FLAT_SPACES:
            # Flat space: files sit directly under it, newest (date-prefixed) first.
            files = sorted(storage.list_files(space, ""), reverse=True)
            spaces.append({"space": space, "flat": True, "folders": [], "files": files})
            continue
        folders = []
        for name in storage.list_folders(space):
            meta = _manifest_meta(storage, name) if space == "projects" else None
            folders.append({"name": name, "files": storage.list_files(space, name), "meta": meta})
        spaces.append({"space": space, "flat": False, "folders": folders, "files": []})
    return {"spaces": spaces}


def read_document(
    storage: StorageBackend, space: str, folder: str, path: str, parse: bool
) -> dict[str, Any]:
    validate_space(space)
    folder = validate_folder(space, folder)
    path = validate_rel_path(path)
    if not path.endswith(TEXT_SUFFIXES):
        raise InvalidPathError(f"{path} is not a text document; use the assets endpoint.")
    content = storage.read_file(space, folder, path)
    kind = doc_kind(path)
    doc: dict[str, Any] = {
        "space": space,
        "folder": folder,
        "path": path,
        "kind": kind,
        "content": content,
    }
    if parse:
        if kind == "workflow":
            doc["workflow"] = parse_workflow(content).model_dump()
        elif kind == "interview_qa":
            doc["qa"] = [s.model_dump() for s in parse_interview_qa(content)]
        elif kind == "cross_questions":
            doc["entries"] = [e.model_dump() for e in parse_cross_questions(content)]
    return doc


def create_app(
    storage: StorageBackend,
    *,
    clones_root: Path | None = None,
    watch_root: Path | None = None,
    ui_dist: Path | None = None,
    allowed_hosts: list[str] | None = None,
) -> FastAPI:
    """Build the viewer app. `watch_root` enables /api/events (local vault only)."""
    hub = VaultEventHub(watch_root) if watch_root is not None else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if hub is not None:
            hub.start(asyncio.get_running_loop())
        try:
            yield
        finally:
            if hub is not None:
                hub.stop()

    app = FastAPI(title="RepoRecall Vault Viewer", lifespan=lifespan, docs_url=None)
    # Blocks DNS-rebinding: a malicious page can't read the vault via a hostname alias.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts or LOCAL_HOSTS)
    app.state.hub = hub

    @app.exception_handler(InvalidPathError)
    async def _bad_request(_req: Request, exc: InvalidPathError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(NotFoundError)
    async def _not_found(_req: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "live": hub is not None}

    @app.get("/api/vault/tree")
    def tree() -> dict[str, Any]:
        return build_tree(storage)

    @app.get("/api/vault/file")
    def file(
        space: str,
        path: str,
        folder: str = "",
        parse: bool = Query(False, description="Add structured steps / Q&A / entries"),
    ) -> dict[str, Any]:
        return read_document(storage, space, folder, path, parse)

    @app.get("/api/vault/assets/{space}/{folder}/{path:path}")
    def asset(space: str, folder: str, path: str, download: bool = False) -> Response:
        validate_space(space)
        folder = "" if space in FLAT_SPACES and folder == FLAT_FOLDER_TOKEN else folder
        folder = validate_folder(space, folder)
        path = validate_rel_path(path)
        suffix = Path(path).suffix.lower()
        if suffix not in ASSET_TYPES:
            raise InvalidPathError(f"{path} is not a viewable asset.")
        data = storage.read_binary(space, folder, path)
        disposition = "attachment" if download else "inline"
        headers = {
            "Content-Disposition": f'{disposition}; filename="{Path(path).name}"',
            "Cache-Control": "no-cache",
            "X-Content-Type-Options": "nosniff",
        }
        if suffix == ".svg":
            headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        return Response(data, media_type=ASSET_TYPES[suffix], headers=headers)

    @app.get("/api/vault/code")
    def code(repo: str, path: str, start: int, end: int) -> dict[str, Any]:
        if clones_root is None:
            raise HTTPException(404, "Code snippets are not available on this server.")
        snippet = read_code_lines(clones_root, repo, path, start, end)
        return {
            "repo": repo,
            "path": snippet.path,
            "start": snippet.start,
            "end": snippet.end,
            "total": snippet.total,
            "lines": snippet.lines,
        }

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        if hub is None:
            raise HTTPException(404, "Live updates are not enabled on this server.")

        async def stream() -> AsyncIterator[str]:
            async with hub.subscribe() as queue:
                yield "retry: 2000\ndata: " + json.dumps({"event": "ready"}) + "\n\n"
                while not await request.is_disconnected():
                    try:
                        payload = await asyncio.wait_for(queue.get(), SSE_KEEPALIVE_S)
                    except TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield "data: " + json.dumps(payload) + "\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    if ui_dist is not None and (ui_dist / "index.html").is_file():
        _mount_ui(app, ui_dist)
    return app


def _mount_ui(app: FastAPI, dist: Path) -> None:
    """Serve the built React app, falling back to index.html for client-side routes."""
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="ui-assets")
    index = dist / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> Response:
        if full_path.startswith("api/"):
            raise HTTPException(404)
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(dist.resolve()):
            return FileResponse(candidate)
        return FileResponse(index)


__all__ = ["build_tree", "create_app", "read_document"]
