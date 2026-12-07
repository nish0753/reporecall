"""A minimal Supabase client: PostgREST tables and one Storage bucket.

`SupabaseGateway` is the narrow surface `SupabaseStorageBackend` needs. `HttpSupabaseGateway`
implements it with `httpx` and the service-role key (which bypasses RLS: the backend adds
the `user_id` scope itself). Offline tests use the in-memory fake in
`tests/supabase_fake.py`.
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


class SupabaseError(VaultError):
    """A Supabase request failed (network, auth or constraint)."""


class SupabaseGateway(Protocol):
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

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        """Create or overwrite an object in the assets bucket."""

    def download(self, path: str) -> bytes | None:
        """An object's bytes, or None if it doesn't exist."""

    def list_objects(self, prefix: str) -> list[str]:
        """Object paths under `prefix/`, recursive, relative to the prefix."""


# ---------------------------------------------------------------- HTTP implementation


def _eq(filters: Filters) -> dict[str, str]:
    return {col: f"eq.{value}" for col, value in filters.items()}


def _object_url(path: str) -> str:
    return quote(path, safe="/")


class HttpSupabaseGateway:
    def __init__(
        self,
        url: str,
        service_key: str,
        *,
        bucket: str = ASSETS_BUCKET,
        transport: httpx.BaseTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        if not url or not service_key:
            raise SupabaseError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required.")
        self._key = service_key
        self.bucket = bucket
        self._http = httpx.Client(
            base_url=url.rstrip("/"),
            headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
            transport=transport,
            timeout=timeout,
        )

    def close(self) -> None:
        self._http.close()

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            response = self._http.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise SupabaseError(f"Supabase request failed: {type(exc).__name__}") from None
        return response

    def _check(self, response: httpx.Response, action: str) -> httpx.Response:
        if response.is_success:
            return response
        detail = response.text[:300].replace(self._key, "***")
        raise SupabaseError(f"Supabase {action} failed ({response.status_code}): {detail}")

    # -- tables ---------------------------------------------------------

    def select(
        self, table: str, filters: Filters, *, columns: str = "*", order: str | None = None
    ) -> list[Row]:
        params = {"select": columns, **_eq(filters)}
        if order:
            params["order"] = order
        response = self._check(self._send("GET", f"/rest/v1/{table}", params=params), "select")
        rows: list[Row] = response.json()
        return rows

    def insert(self, table: str, row: Row) -> Row:
        response = self._send(
            "POST", f"/rest/v1/{table}", json=row, headers={"Prefer": "return=representation"}
        )
        return self._single(self._check(response, "insert"))

    def upsert(self, table: str, row: Row, *, on_conflict: str) -> Row:
        response = self._send(
            "POST",
            f"/rest/v1/{table}",
            params={"on_conflict": on_conflict},
            json=row,
            headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        return self._single(self._check(response, "upsert"))

    def update(self, table: str, filters: Filters, values: Row) -> None:
        if not filters:
            raise SupabaseError("Refusing an unfiltered update.")
        response = self._send(
            "PATCH",
            f"/rest/v1/{table}",
            params=_eq(filters),
            json=values,
            headers={"Prefer": "return=minimal"},
        )
        self._check(response, "update")

    @staticmethod
    def _single(response: httpx.Response) -> Row:
        rows = response.json()
        if not isinstance(rows, list) or len(rows) != 1:
            raise SupabaseError("Supabase returned an unexpected response.")
        row: Row = rows[0]
        return row

    # -- storage --------------------------------------------------------

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        response = self._send(
            "POST",
            f"/storage/v1/object/{self.bucket}/{_object_url(path)}",
            content=data,
            headers={"Content-Type": content_type, "x-upsert": "true"},
        )
        self._check(response, "upload")

    def download(self, path: str) -> bytes | None:
        response = self._send("GET", f"/storage/v1/object/{self.bucket}/{_object_url(path)}")
        if response.status_code in (400, 404) and "not" in response.text.lower():
            return None  # Storage reports a missing object as 400/404 "not found"
        return self._check(response, "download").content

    def list_objects(self, prefix: str) -> list[str]:
        prefix = prefix.strip("/")
        found: list[str] = []
        pending = [""]
        while pending:
            sub = pending.pop()
            offset = 0
            while True:
                response = self._send(
                    "POST",
                    f"/storage/v1/object/list/{self.bucket}",
                    json={
                        "prefix": f"{prefix}/{sub}".rstrip("/"),
                        "limit": LIST_PAGE,
                        "offset": offset,
                        "sortBy": {"column": "name", "order": "asc"},
                    },
                )
                entries = self._check(response, "list").json()
                for entry in entries:
                    name = f"{sub}{entry['name']}"
                    if entry.get("id") is None:  # a "folder" (common prefix)
                        pending.append(f"{name}/")
                    else:
                        found.append(name)
                if len(entries) < LIST_PAGE:
                    break
                offset += LIST_PAGE
        return sorted(found)
