"""Hosted MCP server (Phase 4): streamable HTTP, per-user bearer tokens, Supabase storage.

Each request carries `Authorization: Bearer rr_...`. The SDK's bearer middleware calls
`SupabaseTokenVerifier`, which looks up the token's SHA-256 in `mcp_tokens` and returns
the owner as `AccessToken.subject`. Every tool call then builds a
`SupabaseStorageBackend` for that user, so a token can only touch its owner's vault.
"""

from __future__ import annotations

import hashlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import anyio.to_thread
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse

from reporecall import vault
from reporecall.harness.github_raw import make_fetcher
from reporecall.mcp_server import build_mode_server, cloud_mode
from reporecall.storage.base import StorageBackend
from reporecall.storage.supabase import SupabaseStorageBackend
from reporecall.storage.supabase_gateway import HttpSupabaseGateway, SupabaseGateway

log = logging.getLogger(__name__)

TOKEN_PREFIX = "rr_"
TOKEN_MIN_LEN, TOKEN_MAX_LEN = 24, 128
TOUCH_INTERVAL = timedelta(hours=1)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class SupabaseTokenVerifier:
    """`mcp` TokenVerifier: a personal RepoRecall token → its owner's user_id."""

    def __init__(self, gateway: SupabaseGateway) -> None:
        self.gateway = gateway

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token.startswith(TOKEN_PREFIX) or not TOKEN_MIN_LEN <= len(token) <= TOKEN_MAX_LEN:
            return None
        digest = hash_token(token)
        rows = await anyio.to_thread.run_sync(
            lambda: self.gateway.select(
                "mcp_tokens", {"token_hash": digest}, columns="id,user_id,last_used_at"
            )
        )
        if not rows:
            return None
        row = rows[0]
        await anyio.to_thread.run_sync(self._touch, row)
        return AccessToken(
            token=digest,  # never keep the raw token around
            client_id=f"mcp-token:{row['id']}",
            scopes=[],
            subject=str(row["user_id"]),
        )

    def _touch(self, row: dict[str, object]) -> None:
        """Record last_used_at, at most once per TOUCH_INTERVAL. Best effort."""
        now = datetime.now(UTC)
        last = row.get("last_used_at")
        if isinstance(last, str):
            seen = datetime.fromisoformat(last.replace("Z", "+00:00"))
            if now - seen < TOUCH_INTERVAL:
                return
        try:
            self.gateway.update(
                "mcp_tokens", {"id": str(row["id"])}, {"last_used_at": now.isoformat()}
            )
        except Exception:  # noqa: BLE001 - usage stats must never fail a request
            log.warning("Couldn't update last_used_at for an MCP token.")


def user_storage(gateway: SupabaseGateway) -> Callable[[], StorageBackend]:
    """The storage provider for tool calls: the authenticated token owner's vault."""

    def provider() -> StorageBackend:
        token = get_access_token()
        if token is None or not token.subject:
            raise ToolError(
                "Not authenticated: send Authorization: Bearer <your RepoRecall token>."
            )
        return SupabaseStorageBackend(gateway, token.subject)

    return provider


@dataclass(frozen=True)
class RemoteSettings:
    supabase_url: str
    service_role_key: str
    public_url: str

    @classmethod
    def from_env(cls) -> RemoteSettings:
        missing = [
            name
            for name in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY")
            if not os.environ.get(name)
        ]
        if missing:
            raise SystemExit(
                f"reporecall serve needs these environment variables: {', '.join(missing)}"
            )
        return cls(
            supabase_url=os.environ["SUPABASE_URL"],
            service_role_key=os.environ["SUPABASE_SERVICE_ROLE_KEY"],
            public_url=os.environ.get("REPORECALL_PUBLIC_URL", "http://localhost:8000"),
        )


def create_remote_app(
    gateway: SupabaseGateway,
    *,
    public_url: str,
    fetch: vault.SourceFetcher | None = None,
) -> Starlette:
    """The ASGI app: POST /mcp (bearer-protected, stateless) and GET /healthz."""
    mode = cloud_mode(user_storage(gateway), fetch or make_fetcher())
    server = build_mode_server(
        mode,
        token_verifier=SupabaseTokenVerifier(gateway),
        # Plain bearer tokens, not OAuth: no protected-resource metadata is advertised.
        auth=AuthSettings(issuer_url=public_url, resource_server_url=None),
    )

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    # Stateless JSON: any instance can answer any request, which suits free hosts that
    # restart or sleep. Bearer auth (not cookies) means DNS rebinding can't borrow a session.
    return server.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")


def run_remote(host: str, port: int) -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = RemoteSettings.from_env()
    gateway = HttpSupabaseGateway(settings.supabase_url, settings.service_role_key)
    app = create_remote_app(gateway, public_url=settings.public_url)
    uvicorn.run(app, host=host, port=port, proxy_headers=True, forwarded_allow_ips="*")
