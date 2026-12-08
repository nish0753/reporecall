"""A minimal Supabase client: PostgREST tables and one Storage bucket.

`VaultGateway` is the narrow surface `CloudStorageBackend` and the OAuth provider need.
`HttpSupabaseGateway` implements it with `httpx` and the project's secret key
(`sb_secret_...`, the service role), which bypasses RLS, so callers add the `user_id`
scope themselves. Offline tests use the in-memory fake in `tests/gateway_fake.py`.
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
SIGNED_URL_TTL_S = 3600  # what get_download_url promises ("about 1 hour")
REST = "/rest/v1"
STORAGE = "/storage/v1"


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
        """A signed, time-limited URL for an object, or None if there isn't one."""

    def usage(self, prefix: str) -> int:
        """Total bytes stored under `prefix/` (for per-user quotas)."""


# ---------------------------------------------------------------- HTTP implementation


def _eq(filters: Filters) -> dict[str, str]:
    return {col: f"eq.{value}" for col, value in filters.items()}


def _object_url(path: str) -> str:
    return quote(path, safe="/")


def _missing(response: httpx.Response) -> bool:
    """Storage answers a missing object with 404, or 400 + `not_found` in the body."""
    if response.status_code == 404:
        return True
    return response.status_code == 400 and "not_found" in response.text.lower().replace(" ", "_")


class HttpSupabaseGateway:
    def __init__(
        self,
        url: str,
        secret_key: str,
        *,
        bucket: str = ASSETS_BUCKET,
        transport: httpx.BaseTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        if not url or not secret_key:
            raise GatewayError("SUPABASE_URL and SUPABASE_SECRET_KEY are required.")
        self._key = secret_key
        self._base = url.rstrip("/")
        self.bucket = bucket
        # Secret keys go on the apikey header only; Supabase refuses them as a Bearer token.
        self._http = httpx.Client(
            base_url=self._base,
            headers={"apikey": secret_key},
            transport=transport,
            timeout=timeout,
        )

    def close(self) -> None:
        self._http.close()

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise GatewayError(f"Supabase request failed: {type(exc).__name__}") from None

    def _check(self, response: httpx.Response, action: str) -> httpx.Response:
        if response.is_success:
            return response
        detail = response.text[:300].replace(self._key, "***")
        raise GatewayError(f"Supabase {action} failed ({response.status_code}): {detail}")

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
            response = self._check(self._send("GET", f"{REST}/{table}", params=params), "select")
            page: list[Row] = response.json()
            rows.extend(page)
            if len(page) < LIST_PAGE:
                return rows

    def insert(self, table: str, row: Row) -> Row:
        response = self._send(
            "POST", f"{REST}/{table}", json=[row], headers={"Prefer": "return=representation"}
        )
        return self._single(self._check(response, "insert"))

    def upsert(self, table: str, row: Row, *, on_conflict: str) -> Row:
        response = self._send(
            "POST",
            f"{REST}/{table}",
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
            f"{REST}/{table}",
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
            f"{REST}/{table}",
            params=_eq(filters),
            headers={"Prefer": "return=representation"},
        )
        rows: list[Row] = self._check(response, "delete").json()
        return rows

    @staticmethod
    def _single(response: httpx.Response) -> Row:
        rows = response.json()
        if not isinstance(rows, list) or len(rows) != 1:
            raise GatewayError("Supabase returned an unexpected response.")
        row: Row = rows[0]
        return row

    # -- storage --------------------------------------------------------

    def _object_path(self, path: str) -> str:
        return f"{STORAGE}/object/{self.bucket}/{_object_url(path)}"

    def upload(self, path: str, data: bytes, content_type: str) -> None:
        response = self._send(
            "POST",
            self._object_path(path),
            content=data,
            headers={"Content-Type": content_type, "x-upsert": "true"},
        )
        self._check(response, "upload")

    def download(self, path: str) -> bytes | None:
        response = self._send("GET", self._object_path(path))
        if _missing(response):
            return None
        return self._check(response, "download").content

    def object_url(self, path: str) -> str | None:
        response = self._send(
            "POST",
            f"{STORAGE}/object/sign/{self.bucket}/{_object_url(path)}",
            json={"expiresIn": SIGNED_URL_TTL_S},
        )
        if _missing(response):
            return None
        signed = self._check(response, "signed url").json().get("signedURL")
        if not signed:
            return None
        # Storage answers with a path relative to /storage/v1.
        return signed if signed.startswith("http") else f"{self._base}{STORAGE}{signed}"

    def _objects(self, prefix: str) -> list[Row]:
        """Every object under `prefix/` with its size, through the `vault_objects` RPC
        (Storage's own list endpoint is one level deep)."""
        response = self._send(
            "POST", f"{REST}/rpc/vault_objects", json={"prefix": prefix.strip("/")}
        )
        rows: list[Row] = self._check(response, "list").json()
        return rows

    def list_objects(self, prefix: str) -> list[str]:
        base = prefix.strip("/") + "/"
        return sorted(
            o["name"][len(base) :] for o in self._objects(prefix) if o["name"].startswith(base)
        )

    def usage(self, prefix: str) -> int:
        return sum(int(o.get("size") or 0) for o in self._objects(prefix))
