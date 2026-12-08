"""Hosted MCP server: streamable HTTP, OAuth 2.1 (or manual bearer tokens), Supabase storage.

Chatbots (claude.ai, ChatGPT, ...) discover the OAuth endpoints, register themselves and
send the user through `/login` (see `oauth.py`). Clients that send a header can use a
manual `rr_` token from the web UI instead. Either way the SDK's bearer middleware asks
`RepoRecallOAuthProvider.load_access_token`, which returns the owner as
`AccessToken.subject`. Every tool call then builds a `CloudStorageBackend` for that user,
so a token can only touch its owner's vault.
"""

from __future__ import annotations

import hashlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver.exceptions import ToolError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from reporecall import vault
from reporecall.harness.github_raw import make_fetcher
from reporecall.mcp_server import build_mode_server, cloud_mode
from reporecall.oauth import (
    Identity,
    LoginRequestSigner,
    RepoRecallOAuthProvider,
    SupabaseIdentity,
    hash_token,
    login_routes,
)
from reporecall.storage.base import StorageBackend
from reporecall.storage.cloud import CloudStorageBackend
from reporecall.storage.gateway import GatewayError, HttpSupabaseGateway, VaultGateway

log = logging.getLogger(__name__)

__all__ = ["create_remote_app", "hash_token", "run_remote", "RemoteSettings"]


def user_storage(gateway: VaultGateway) -> Callable[[], StorageBackend]:
    """The storage provider for tool calls: the authenticated token owner's vault."""

    def provider() -> StorageBackend:
        token = get_access_token()
        if token is None or not token.subject:
            raise ToolError(
                "Not authenticated: connect with OAuth or send Authorization: Bearer <token>."
            )
        return CloudStorageBackend(gateway, token.subject)

    return provider


@dataclass(frozen=True)
class RemoteSettings:
    supabase_url: str
    secret_key: str
    publishable_key: str
    public_url: str
    login_secret: bytes
    ui_dist: Path | None

    @classmethod
    def from_env(cls) -> RemoteSettings:
        names = (
            "SUPABASE_URL",
            "SUPABASE_SECRET_KEY",
            "SUPABASE_PUBLISHABLE_KEY",
            "REPORECALL_PUBLIC_URL",
        )
        missing = [name for name in names if not os.environ.get(name)]
        if missing:
            raise SystemExit(
                f"reporecall serve needs these environment variables: {', '.join(missing)}"
            )
        secret_key = os.environ["SUPABASE_SECRET_KEY"]
        secret = os.environ.get("REPORECALL_LOGIN_SECRET") or secret_key
        return cls(
            supabase_url=os.environ["SUPABASE_URL"],
            secret_key=secret_key,
            publishable_key=os.environ["SUPABASE_PUBLISHABLE_KEY"],
            public_url=os.environ["REPORECALL_PUBLIC_URL"].rstrip("/"),
            login_secret=hashlib.sha256(secret.encode()).digest(),
            ui_dist=Path(os.environ["REPORECALL_UI_DIST"])
            if os.environ.get("REPORECALL_UI_DIST")
            else None,
        )


def create_remote_app(
    gateway: VaultGateway,
    identity: Identity,
    *,
    public_url: str,
    login_secret: bytes,
    fetch: vault.SourceFetcher | None = None,
    ui_dist: Path | None = None,
    ui_config: dict[str, str] | None = None,
) -> Starlette:
    """The ASGI app: /mcp (auth-protected, stateless), OAuth endpoints, /login, /healthz,
    and, when `ui_dist` holds a build, the web viewer at / with its runtime config."""
    public_url = public_url.rstrip("/")
    provider = RepoRecallOAuthProvider(
        gateway, public_url=public_url, signer=LoginRequestSigner(login_secret)
    )
    mode = cloud_mode(user_storage(gateway), fetch or make_fetcher(), viewer_url=public_url)
    server = build_mode_server(
        mode,
        auth_server_provider=provider,
        auth=AuthSettings(
            issuer_url=public_url,
            resource_server_url=f"{public_url}/mcp",
            # Manual tokens carry no resource indicator; the provider checks ownership.
            validate_token_resource=False,
            client_registration_options=ClientRegistrationOptions(enabled=True),
            revocation_options=RevocationOptions(enabled=True),
        ),
    )

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    # Cloud Run's front end swallows /healthz, so it gets an alias.
    server.custom_route("/health", methods=["GET"])(healthz)

    @server.custom_route("/health/db", methods=["GET"])
    async def health_db(_: Request) -> JSONResponse:
        """One tiny indexed query. A daily scheduler ping here counts as database activity,
        which keeps a free Supabase project from being paused."""
        probe = {"client_id": "__keepalive__"}
        try:
            await anyio.to_thread.run_sync(
                lambda: gateway.select("oauth_clients", probe, columns="client_id")
            )
        except GatewayError:
            return JSONResponse({"ok": False}, status_code=503)
        return JSONResponse({"ok": True})

    for route in login_routes(provider, identity):
        server.custom_route(route.path, methods=sorted(route.methods or []))(route.endpoint)

    # Stateless JSON: any instance can answer any request, which suits hosts that scale to
    # zero. Bearer auth (not cookies) means DNS rebinding can't borrow a session.
    app = server.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
    if ui_dist is not None and (ui_dist / "index.html").is_file():
        app.router.routes.extend(
            _ui_routes(ui_dist, dict(ui_config or {}, mcpUrl=f"{public_url}/mcp"))
        )
    return app


def _ui_routes(dist: Path, config: dict[str, str]) -> list[Route | Mount]:
    """The built viewer. Its cloud settings (public values only) are read at runtime."""
    index = dist / "index.html"

    async def app_config(_: Request) -> JSONResponse:
        return JSONResponse(config, headers={"Cache-Control": "no-cache"})

    async def spa(_: Request) -> FileResponse:
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    routes: list[Route | Mount] = [
        Route("/api/app-config", app_config, methods=["GET"]),
        Route("/", spa, methods=["GET"]),
    ]
    if (dist / "assets").is_dir():
        routes.append(Mount("/assets", app=StaticFiles(directory=dist / "assets")))
    return routes


def run_remote(host: str, port: int) -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs carry user ids
    settings = RemoteSettings.from_env()
    gateway = HttpSupabaseGateway(settings.supabase_url, settings.secret_key)
    identity = SupabaseIdentity(settings.supabase_url, settings.publishable_key)
    app = create_remote_app(
        gateway,
        identity,
        public_url=settings.public_url,
        login_secret=settings.login_secret,
        ui_dist=settings.ui_dist,
        ui_config={
            "supabaseUrl": settings.supabase_url,
            "supabasePublishableKey": settings.publishable_key,
        },
    )
    uvicorn.run(app, host=host, port=port, proxy_headers=True, forwarded_allow_ips="*")
