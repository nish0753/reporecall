"""An in-memory VaultGateway with the migration's unique keys and defaults."""

from __future__ import annotations

import copy
import uuid
from datetime import UTC, datetime
from typing import Any

from reporecall.storage.gateway import Filters, GatewayError, Row

UNIQUE_KEYS: dict[str, tuple[tuple[str, ...], ...]] = {
    "folders": (("user_id", "space", "name"),),
    "documents": (("folder_id", "filename"),),
    "mcp_tokens": (("token_hash",),),
    "revision_notes": (),
    "oauth_clients": (("client_id",),),
    "oauth_codes": (("code_hash",),),
}


class FakeGateway:
    """In-memory tables and bucket with the migration's unique keys and defaults."""

    def __init__(self) -> None:
        self.tables: dict[str, list[Row]] = {name: [] for name in UNIQUE_KEYS}
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    def _matches(self, row: Row, filters: Filters) -> bool:
        return all(
            str(row.get(k)) == v if row.get(k) is not None else False for k, v in filters.items()
        )

    def select(
        self, table: str, filters: Filters, *, columns: str = "*", order: str | None = None
    ) -> list[Row]:
        self.calls.append(("select", table, dict(filters)))
        rows = [copy.deepcopy(r) for r in self.tables[table] if self._matches(r, filters)]
        if order:
            col, _, direction = order.partition(".")
            rows.sort(key=lambda r: r[col], reverse=direction == "desc")
        if columns != "*":
            keep = [c.strip() for c in columns.split(",")]
            rows = [{c: r.get(c) for c in keep} for r in rows]
        return rows

    def _defaults(self, table: str, row: Row) -> Row:
        out = {"id": str(uuid.uuid4()), **row}
        if table in ("folders", "documents"):
            out.setdefault("updated_at", self._now())
        elif table != "oauth_codes":
            out.setdefault("created_at", self._now())
        if table == "mcp_tokens":
            out.setdefault("kind", "manual")
            out.setdefault("expires_at", None)
            out.setdefault("last_used_at", None)
        return out

    def _conflict(self, table: str, row: Row, keys: tuple[str, ...]) -> Row | None:
        for existing in self.tables[table]:
            if all(existing.get(k) == row.get(k) for k in keys):
                return existing
        return None

    def insert(self, table: str, row: Row) -> Row:
        self.calls.append(("insert", table, dict(row)))
        for keys in UNIQUE_KEYS[table]:
            if self._conflict(table, row, keys):
                raise GatewayError(f"duplicate key on {table}{keys}")
        stored = self._defaults(table, row)
        self.tables[table].append(stored)
        return copy.deepcopy(stored)

    def upsert(self, table: str, row: Row, *, on_conflict: str) -> Row:
        self.calls.append(("upsert", table, dict(row)))
        keys = tuple(k.strip() for k in on_conflict.split(","))
        existing = self._conflict(table, row, keys)
        if existing is None:
            stored = self._defaults(table, row)
            self.tables[table].append(stored)
            return copy.deepcopy(stored)
        existing.update(row)
        if "updated_at" in existing:
            existing["updated_at"] = self._now()
        return copy.deepcopy(existing)

    def update(self, table: str, filters: Filters, values: Row) -> None:
        self.calls.append(("update", table, dict(filters)))
        for row in self.tables[table]:
            if self._matches(row, filters):
                row.update(values)

    def delete(self, table: str, filters: Filters) -> list[Row]:
        self.calls.append(("delete", table, dict(filters)))
        gone = [r for r in self.tables[table] if self._matches(r, filters)]
        self.tables[table] = [r for r in self.tables[table] if not self._matches(r, filters)]
        return copy.deepcopy(gone)

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        self.calls.append(("upload", path, {}))
        self.objects[path] = bytes(data)

    def download(self, path: str) -> bytes | None:
        self.calls.append(("download", path, {}))
        return self.objects.get(path)

    def list_objects(self, prefix: str) -> list[str]:
        self.calls.append(("list", prefix, {}))
        base = prefix.strip("/") + "/"
        return sorted(p[len(base) :] for p in self.objects if p.startswith(base))

    def object_url(self, path: str) -> str | None:
        self.calls.append(("object_url", path, {}))
        return (
            f"https://cdn.fake/{path}?Expires=3600&Signature=sig" if path in self.objects else None
        )

    def usage(self, prefix: str) -> int:
        base = prefix.strip("/") + "/"
        return sum(len(d) for p, d in self.objects.items() if p.startswith(base))
