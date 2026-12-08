"""Watch the local vault with watchdog and fan events out to SSE subscribers.

Local-only: the cloud viewer uses Supabase Realtime instead.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from reporecall.storage.paths import FLAT_SPACES, SPACES

log = logging.getLogger(__name__)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _offer(queue: asyncio.Queue[dict[str, Any]], payload: dict[str, Any]) -> None:
    """Runs on the event loop. A slow client drops events rather than blocking others."""
    with contextlib.suppress(asyncio.QueueFull):
        queue.put_nowait(payload)


def classify(root: Path, path: str) -> dict[str, str] | None:
    """Map an absolute path to {space, folder, filename}, or None if it isn't vault content.

    Ignores the clone cache, hidden/temporary files (atomic-write temps start with '.'),
    and paths outside the four spaces.
    """
    try:
        rel = Path(path).resolve().relative_to(root)
    except ValueError:
        return None
    parts = rel.parts
    if len(parts) < 2 or parts[0] not in SPACES or any(p.startswith(".") for p in parts):
        return None
    space = parts[0]
    if space in FLAT_SPACES:
        return {"space": space, "folder": "", "filename": "/".join(parts[1:])}
    if len(parts) < 3:
        return None  # a folder itself, not a file
    return {"space": space, "folder": parts[1], "filename": "/".join(parts[2:])}


class VaultEventHub(FileSystemEventHandler):
    """Bridges watchdog's thread to asyncio queues, one per connected SSE client."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._observer: Any = None

    # -- lifecycle -------------------------------------------------------

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self.root.mkdir(parents=True, exist_ok=True)
        observer = Observer()
        observer.schedule(self, str(self.root), recursive=True)
        observer.daemon = True
        observer.start()
        self._observer = observer

    def stop(self) -> None:
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=2)
            self._observer = None

    # -- watchdog callbacks (watchdog thread) ----------------------------

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory or event.event_type not in {
            "created",
            "modified",
            "moved",
            "deleted",
        }:
            return
        raw_path = getattr(event, "dest_path", "") or event.src_path
        target = raw_path.decode() if isinstance(raw_path, bytes) else raw_path
        where = classify(self.root, target)
        if where is None:
            return
        kind = "file_deleted" if event.event_type == "deleted" else "file_updated"
        self.publish({"event": kind, **where, "timestamp": utc_now_iso()})

    # -- fan-out ---------------------------------------------------------

    def publish(self, payload: dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        for queue in list(self._subscribers):
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(_offer, queue, payload)

    @contextlib.asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1000)
        self._subscribers.add(queue)
        try:
            yield queue
        finally:
            self._subscribers.discard(queue)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)
