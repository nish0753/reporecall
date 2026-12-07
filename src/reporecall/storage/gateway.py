"""A minimal InsForge client: PostgREST-style tables and one Storage bucket.

`VaultGateway` is the narrow surface `CloudStorageBackend` and the OAuth provider need.
`HttpInsForgeGateway` implements it with `httpx` and the project API key, an admin key
that bypasses RLS, so callers add the `user_id` scope themselves. Offline tests use the
in-memory fake in `tests/gateway_fake.py`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from reporecall.storage.paths import VaultError

Row = dict[str, Any]
Filters = Mapping[str, str]

ASSETS_BUCKET = "vault-assets"
DEFAULT_TIMEOUT = 20.0
LIST_PAGE = 1000
RECORDS = "/api/database/records"


class GatewayError(VaultError):
    """A backend request failed (network, auth or constraint)."""


class VaultGateway(Protocol):
    def select(
        self, table: str, filters: Filters, *, columns: str = "*", order: str | None = None
    ) -> list[Row]:
        """Rows matching every equality filter, optionally ordered by `col.asc|desc`."""

    def insert(self, table: str, row: Row) -> Row:
        """Insert one row and return it as stored."""

    def upsert(self, table: str, row: Row, *, on_conflict: str) -> Row:
        """Insert, or merge into the row that conflicts on `on_conflict` (comma-separated)."""

    def update(self, table: str, filters: Filters, values: Row) -> None:
        """Set `values` on every row matching the filters."""

    def delete(self, table: str, filters: Filters) -> list[Row]:
        """Delete every row matching the filters and return the deleted rows."""

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        """Create or overwrite an object in the assets bucket."""

    def download(self, path: str) -> bytes | None:
        """An object's bytes, or None if it doesn't exist."""

    def list_objects(self, prefix: str) -> list[str]:
        """Object paths under `prefix/`, recursive, relative to the prefix."""

    def object_url(self, path: str) -> str | None:
        """A signed, time-limited CDN URL for an object, or None if there isn't one."""

    def usage(self, prefix: str) -> int:
        """Total bytes stored under `prefix/` (for per-user quotas)."""


# ---------------------------------------------------------------- HTTP implementation


def _eq(filters: Filters) -> dict[str, str]:
    return {col: f"eq.{value}" for col, value in filters.items()}


def _object_url(path: str) -> str:
    return quote(path, safe="/")


class HttpInsForgeGateway:
    def __init__(
        self,
        url: str,
        api_key: str,
        *,
        bucket: str = ASSETS_BUCKET,
        transport: httpx.BaseTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        if not url or not api_key:
            raise GatewayError("INSFORGE_URL and INSFORGE_API_KEY are required.")
        self._key = api_key
        self.bucket = bucket
        self._http = httpx.Client(
            base_url=url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
            timeout=timeout,
        )
        # Downloads redirect to a signed CDN URL: fetch it without the admin key.
        self._cdn = httpx.Client(transport=transport, timeout=timeout)

    def close(self) -> None:
        self._http.close()
        self._cdn.close()

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise GatewayError(f"InsForge request failed: {type(exc).__name__}") from None

    def _check(self, response: httpx.Response, action: str) -> httpx.Response:
        if response.is_success:
            return response
        detail = response.text[:300].replace(self._key, "***")
        raise GatewayError(f"InsForge {action} failed ({response.status_code}): {detail}")

    # -- tables ---------------------------------------------------------

    def select(
        self, table: str, filters: Filters, *, columns: str = "*", order: str | None = None
    ) -> list[Row]:
        rows: list[Row] = []
        while True:
            params = {
                "select": columns,
                **_eq(filters),
                "limit": str(LIST_PAGE),
                "offset": str(len(rows)),
            }
            if order:
                params["order"] = order
            response = self._check(self._send("GET", f"{RECORDS}/{table}", params=params), "select")
            page: list[Row] = response.json()
            rows.extend(page)
            if len(page) < LIST_PAGE:
                return rows

    def insert(self, table: str, row: Row) -> Row:
        response = self._send(
            "POST", f"{RECORDS}/{table}", json=[row], headers={"Prefer": "return=representation"}
        )
        return self._single(self._check(response, "insert"))

    def upsert(self, table: str, row: Row, *, on_conflict: str) -> Row:
        response = self._send(
            "POST",
            f"{RECORDS}/{table}",
            params={"on_conflict": on_conflict},
            json=[row],
            headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        return self._single(self._check(response, "upsert"))

    def update(self, table: str, filters: Filters, values: Row) -> None:
        if not filters:
            raise GatewayError("Refusing an unfiltered update.")
        response = self._send(
            "PATCH",
            f"{RECORDS}/{table}",
            params=_eq(filters),
            json=values,
            headers={"Prefer": "return=minimal"},
        )
        self._check(response, "update")

    def delete(self, table: str, filters: Filters) -> list[Row]:
        if not filters:
            raise GatewayError("Refusing an unfiltered delete.")
        response = self._send(
            "DELETE",
            f"{RECORDS}/{table}",
            params=_eq(filters),
            headers={"Prefer": "return=representation"},
        )
        rows: list[Row] = self._check(response, "delete").json()
        return rows

    @staticmethod
    def _single(response: httpx.Response) -> Row:
        rows = response.json()
        if not isinstance(rows, list) or len(rows) != 1:
            raise GatewayError("InsForge returned an unexpected response.")
        row: Row = rows[0]
        return row

    # -- storage --------------------------------------------------------

    def _object_path(self, path: str) -> str:
        return f"/api/storage/buckets/{self.bucket}/objects/{_object_url(path)}"

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        name = path.rsplit("/", 1)[-1]
        response = self._send(
            "PUT", self._object_path(path), files={"file": (name, data, content_type)}
        )
        self._check(response, "upload")

    def download(self, path: str) -> bytes | None:
        response = self._send("GET", self._object_path(path))
        if response.status_code == 404:
            return None
        if response.is_redirect:
            location = response.headers.get("location", "")
            try:
                response = self._cdn.get(location)
            except httpx.HTTPError as exc:
                raise GatewayError(f"InsForge download failed: {type(exc).__name__}") from None
        return self._check(response, "download").content

    def _objects(self, prefix: str) -> list[Row]:
        """Every object row under `prefix/` (key, size, ...), paged."""
        base = prefix.strip("/") + "/"
        found: list[Row] = []
        offset = 0
        while True:
            response = self._send(
                "GET",
                f"/api/storage/buckets/{self.bucket}/objects",
                params={"prefix": base, "limit": str(LIST_PAGE), "offset": str(offset)},
            )
            page = self._check(response, "list").json().get("data", [])
            found.extend(o for o in page if o["key"].startswith(base))
            if len(page) < LIST_PAGE:
                return found
            offset += LIST_PAGE

    def object_url(self, path: str) -> str | None:
        # The same request as download(), stopping at InsForge's 302 to the signed CDN URL
        # (measured TTL: 1 hour). Never follow it here: the URL is the product.
        response = self._send("GET", self._object_path(path))
        if response.status_code == 404:
            return None
        if response.is_redirect:
            return response.headers.get("location") or None
        self._check(response, "object url")
        return None  # served bytes directly: no signed URL to hand out

    def list_objects(self, prefix: str) -> list[str]:
        cut = len(prefix.strip("/")) + 1
        return sorted(o["key"][cut:] for o in self._objects(prefix))

    def usage(self, prefix: str) -> int:
        return sum(int(o.get("size") or 0) for o in self._objects(prefix))
