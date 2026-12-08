"""OAuth 2.1 for the hosted MCP server: any chatbot that supports remote MCP can connect.

RepoRecall is its own authorization server (discovery, dynamic client registration,
PKCE). The MCP SDK supplies the protocol endpoints; this module supplies:

- `RepoRecallOAuthProvider`: clients, codes and tokens, stored through the
  `VaultGateway`. Codes and tokens are random, and only their SHA-256 is stored.
  Access tokens live 1 hour, refresh tokens 30 days, and refresh rotates both. Manual
  `rr_` tokens made in the web UI are accepted too, for clients that send a header.
- `SupabaseIdentity`: checks email and password against Supabase Auth, and handles
  sign-up and the 6-digit email verification code.
- `login_routes`: the `/login` page that `/authorize` sends the user to. The pending
  authorization request travels in a signed, expiring blob, so any instance can finish
  it (the server is stateless).

The account is the Supabase Auth user; its id becomes the token's `subject`, which picks the
vault every tool call works on.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import anyio.to_thread
import httpx
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    RefreshToken,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Route

from reporecall.storage.gateway import GatewayError, Row, VaultGateway

log = logging.getLogger(__name__)

TOKEN_PREFIX = "rr_"
TOKEN_MIN_LEN, TOKEN_MAX_LEN = 24, 128
ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=30)
CODE_TTL = timedelta(minutes=5)
LOGIN_TTL = timedelta(minutes=15)
TOUCH_INTERVAL = timedelta(hours=1)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def _now() -> datetime:
    return datetime.now(UTC)


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _expired(row: Row) -> bool:
    expires = _parse_time(row.get("expires_at"))
    return expires is not None and expires <= _now()


def _well_formed(token: str) -> bool:
    return token.startswith(TOKEN_PREFIX) and TOKEN_MIN_LEN <= len(token) <= TOKEN_MAX_LEN


# ---------------------------------------------------------------- signed login requests


class LoginRequestSigner:
    """Packs a pending authorization request into a tamper-proof, expiring string."""

    def __init__(self, secret: bytes) -> None:
        self._key = hashlib.sha256(b"reporecall-login-request\0" + secret).digest()

    def _mac(self, body: bytes) -> str:
        return base64.urlsafe_b64encode(hmac.new(self._key, body, "sha256").digest()).decode()

    def dumps(self, data: dict[str, Any]) -> str:
        payload = dict(data, exp=int((_now() + LOGIN_TTL).timestamp()))
        body = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).decode()
        return f"{body}.{self._mac(body.encode())}"

    def loads(self, blob: str) -> dict[str, Any] | None:
        body, _, mac = blob.partition(".")
        if not body or not hmac.compare_digest(mac, self._mac(body.encode())):
            return None
        try:
            data: dict[str, Any] = json.loads(base64.urlsafe_b64decode(body.encode()))
        except ValueError:
            return None
        if data.get("exp", 0) < time.time():
            return None
        return data


# ---------------------------------------------------------------- identity (Supabase Auth)


class IdentityError(Exception):
    """A sign-in or sign-up failed; the message is safe to show the user."""


@dataclass(frozen=True)
class SignUpResult:
    user_id: str | None  # None while the email still needs its verification code
    needs_verification: bool


class Identity(Protocol):
    def sign_in(self, email: str, password: str) -> str:
        """The user id for valid credentials, else IdentityError."""

    def sign_up(self, email: str, password: str) -> SignUpResult: ...

    def verify_email(self, email: str, code: str) -> str:
        """The user id once the emailed 6-digit code checks out."""


class SupabaseIdentity:
    """Supabase Auth (GoTrue) over REST with the publishable key, as any client would."""

    def __init__(
        self,
        url: str,
        publishable_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 20.0,
    ) -> None:
        self._http = httpx.Client(
            base_url=url.rstrip("/") + "/auth/v1",
            headers={"apikey": publishable_key},
            transport=transport,
            timeout=timeout,
        )

    def _post(self, path: str, body: dict[str, str], **params: str) -> dict[str, Any]:
        try:
            response = self._http.post(path, json=body, params=params)
        except httpx.HTTPError:
            raise IdentityError("The sign-in service is unreachable. Try again.") from None
        try:
            data: dict[str, Any] = response.json() if response.content else {}
        except ValueError:
            data = {}
        if not response.is_success:
            message = data.get("msg") or data.get("error_description") or data.get("message")
            raise IdentityError(str(message or "Request failed.")[:200])
        return data

    @staticmethod
    def _user_id(data: dict[str, Any]) -> str:
        user = data.get("user") or {}
        if not user.get("id"):
            raise IdentityError("The sign-in service returned no user.")
        return str(user["id"])

    def sign_in(self, email: str, password: str) -> str:
        data = self._post("/token", {"email": email, "password": password}, grant_type="password")
        return self._user_id(data)

    def sign_up(self, email: str, password: str) -> SignUpResult:
        data = self._post("/signup", {"email": email, "password": password})
        if data.get("access_token"):  # email confirmation is off: signed in already
            return SignUpResult(self._user_id(data), False)
        # Confirmation on: the reply is the user. For an email that's already registered,
        # Supabase returns a stand-in user with no identities and sends no code.
        if data.get("identities") == []:
            raise IdentityError("An account with this email already exists. Sign in instead.")
        return SignUpResult(None, True)

    def verify_email(self, email: str, code: str) -> str:
        data = self._post("/verify", {"type": "email", "email": email, "token": code})
        return self._user_id(data)


# ---------------------------------------------------------------- the OAuth provider


class RepoRecallOAuthProvider:
    """`OAuthAuthorizationServerProvider` over the vault database."""

    def __init__(self, gateway: VaultGateway, *, public_url: str, signer: LoginRequestSigner):
        self.gateway = gateway
        self.public_url = public_url.rstrip("/")
        self.signer = signer

    async def _db(self, fn: Callable[[], Any]) -> Any:
        return await anyio.to_thread.run_sync(fn)

    # -- clients ----------------------------------------------------------

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        rows = await self._db(
            lambda: self.gateway.select("oauth_clients", {"client_id": client_id})
        )
        if not rows:
            return None
        return OAuthClientInformationFull.model_validate(rows[0]["client_info"])

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        row = {
            "client_id": client_info.client_id,
            "client_info": client_info.model_dump(mode="json", exclude_none=True),
        }
        await self._db(lambda: self.gateway.insert("oauth_clients", row))

    # -- authorization ----------------------------------------------------

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        blob = self.signer.dumps(
            {
                "client_id": client.client_id,
                "client_name": client.client_name or "",
                "redirect_uri": str(params.redirect_uri),
                "explicit": params.redirect_uri_provided_explicitly,
                "code_challenge": params.code_challenge,
                "scopes": params.scopes or [],
                "state": params.state,
                "resource": params.resource,
            }
        )
        return f"{self.public_url}/login?req={blob}"

    def issue_code(self, request: dict[str, Any], user_id: str) -> str:
        """Store a single-use code for a signed-in user; return the client redirect URL."""
        code = secrets.token_urlsafe(32)
        self.gateway.insert(
            "oauth_codes",
            {
                "code_hash": hash_token(code),
                "client_id": request["client_id"],
                "user_id": user_id,
                "redirect_uri": request["redirect_uri"],
                "redirect_uri_provided_explicitly": request["explicit"],
                "code_challenge": request["code_challenge"],
                "scopes": request["scopes"],
                "resource": request["resource"],
                "expires_at": (_now() + CODE_TTL).isoformat(),
            },
        )
        return construct_redirect_uri(request["redirect_uri"], code=code, state=request["state"])

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        digest = hash_token(authorization_code)
        rows = await self._db(
            lambda: self.gateway.select(
                "oauth_codes", {"code_hash": digest, "client_id": str(client.client_id)}
            )
        )
        if not rows:
            return None
        row = rows[0]
        expires = _parse_time(row["expires_at"])
        return AuthorizationCode(
            code=authorization_code,
            scopes=list(row["scopes"] or []),
            expires_at=expires.timestamp() if expires else 0,
            client_id=row["client_id"],
            code_challenge=row["code_challenge"],
            redirect_uri=AnyUrl(row["redirect_uri"]),
            redirect_uri_provided_explicitly=row["redirect_uri_provided_explicitly"],
            resource=row.get("resource"),
            subject=str(row["user_id"]),
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        digest = hash_token(authorization_code.code)
        # Deleting is the claim: of two concurrent exchanges only one gets the row back.
        claimed = await self._db(lambda: self.gateway.delete("oauth_codes", {"code_hash": digest}))
        if not claimed or not authorization_code.subject:
            raise TokenError("invalid_grant", "Authorization code was already used.")
        return await self._db(
            lambda: self._issue_pair(
                client,
                authorization_code.subject or "",
                authorization_code.scopes,
                authorization_code.resource,
            )
        )

    def _issue_pair(
        self,
        client: OAuthClientInformationFull,
        user_id: str,
        scopes: list[str],
        resource: str | None,
    ) -> OAuthToken:
        access, refresh = new_token(), new_token()
        label = (client.client_name or "AI client")[:64]
        for token, kind, ttl in ((access, "access", ACCESS_TTL), (refresh, "refresh", REFRESH_TTL)):
            self.gateway.insert(
                "mcp_tokens",
                {
                    "user_id": user_id,
                    "token_hash": hash_token(token),
                    "label": label,
                    "kind": kind,
                    "client_id": client.client_id,
                    "scopes": scopes,
                    "expires_at": (_now() + ttl).isoformat(),
                },
            )
        _ = resource  # tokens are not audience-bound beyond this server
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=int(ACCESS_TTL.total_seconds()),
            refresh_token=refresh,
            scope=" ".join(scopes) or None,
        )

    # -- refresh ----------------------------------------------------------

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        if not _well_formed(refresh_token):
            return None
        digest = hash_token(refresh_token)
        rows = await self._db(
            lambda: self.gateway.select(
                "mcp_tokens",
                {"token_hash": digest, "kind": "refresh", "client_id": str(client.client_id)},
            )
        )
        if not rows or _expired(rows[0]):
            return None
        row = rows[0]
        expires = _parse_time(row.get("expires_at"))
        return RefreshToken(
            token=refresh_token,
            client_id=row["client_id"],
            scopes=list(row.get("scopes") or []),
            expires_at=int(expires.timestamp()) if expires else None,
            subject=str(row["user_id"]),
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        digest = hash_token(refresh_token.token)
        claimed = await self._db(
            lambda: self.gateway.delete("mcp_tokens", {"token_hash": digest, "kind": "refresh"})
        )
        if not claimed or not refresh_token.subject:
            raise TokenError("invalid_grant", "Refresh token was already used.")
        return await self._db(
            lambda: self._issue_pair(
                client, refresh_token.subject or "", scopes or refresh_token.scopes, None
            )
        )

    # -- access -----------------------------------------------------------

    async def load_access_token(self, token: str) -> AccessToken | None:
        if not _well_formed(token):
            return None
        digest = hash_token(token)
        rows = await self._db(
            lambda: self.gateway.select(
                "mcp_tokens",
                {"token_hash": digest},
                columns="id,user_id,kind,client_id,scopes,expires_at,last_used_at",
            )
        )
        if not rows or rows[0]["kind"] == "refresh" or _expired(rows[0]):
            return None
        row = rows[0]
        await self._db(lambda: self._touch(row))
        expires = _parse_time(row.get("expires_at"))
        return AccessToken(
            token=digest,  # never keep the raw token around
            client_id=row.get("client_id") or f"mcp-token:{row['id']}",
            scopes=list(row.get("scopes") or []),
            expires_at=int(expires.timestamp()) if expires else None,
            subject=str(row["user_id"]),
        )

    def _touch(self, row: Row) -> None:
        """Record last_used_at, at most once per TOUCH_INTERVAL. Best effort."""
        seen = _parse_time(row.get("last_used_at"))
        if seen is not None and _now() - seen < TOUCH_INTERVAL:
            return
        try:
            self.gateway.update(
                "mcp_tokens", {"id": str(row["id"])}, {"last_used_at": _now().isoformat()}
            )
        except GatewayError:
            log.warning("Couldn't update last_used_at for an MCP token.")

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        """Revoke the whole grant: every access and refresh token of this client and user."""
        user, client = token.subject, token.client_id
        if not user:
            return

        def revoke() -> None:
            if client.startswith("mcp-token:"):  # a manual token: revoke just that one
                self.gateway.delete("mcp_tokens", {"id": client.removeprefix("mcp-token:")})
                return
            for kind in ("access", "refresh"):
                self.gateway.delete(
                    "mcp_tokens", {"user_id": user, "client_id": client, "kind": kind}
                )

        await self._db(revoke)


# ---------------------------------------------------------------- the login page


PAGE_CSS = """
:root{color-scheme:light dark;--bg:#faf6f0;--surface:#fffdf9;--subtle:#f3ece2;--text:#2b2420;
--muted:#6f6257;--accent:#a94c25;--on-accent:#fff;--border:#e7ddd0;--error:#b93a32;
--error-bg:#fbeceb;--shadow:0 1px 2px rgb(32 24 16/.06),0 8px 24px rgb(32 24 16/.06)}
@media (prefers-color-scheme:dark){:root{--bg:#171412;--surface:#1f1b18;--subtle:#2a2420;
--text:#f1eae1;--muted:#b3a596;--accent:#e9875a;--on-accent:#1a1411;--border:#3a322b;
--error:#f07a6e;--error-bg:#3a1f1c;--shadow:0 8px 24px rgb(0 0 0/.35)}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;
padding:24px 0;background:var(--bg);color:var(--text);
font:16px/1.6 "Figtree",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
main{width:min(440px,92vw);background:var(--surface);border:1px solid var(--border);
border-radius:16px;padding:32px;box-shadow:var(--shadow)}
.brand{font-weight:700;font-size:15px;color:var(--accent);margin:0 0 18px;letter-spacing:.01em}
h1{font-size:22px;line-height:1.3;margin:0 0 6px}p{margin:0 0 18px;color:var(--muted)}
label{display:block;font-weight:600;font-size:15px;margin:16px 0 6px}
input{width:100%;height:44px;padding:0 12px;border:1px solid var(--border);border-radius:10px;
font:inherit;background:var(--bg);color:var(--text)}
input:focus{outline:2px solid var(--accent);outline-offset:-1px}
button{width:100%;height:44px;margin-top:22px;border:0;border-radius:10px;background:var(--accent);
color:var(--on-accent);font:inherit;font-weight:600;cursor:pointer}
button:hover{filter:brightness(1.06)}
button.secondary{background:var(--subtle);color:var(--text);margin-top:10px}
.error{color:var(--error);background:var(--error-bg);border-radius:10px;padding:10px 12px;
margin-bottom:14px;font-size:15px}
.client{font-weight:600;color:var(--text)}b{color:var(--text)}
small{display:block;margin-top:20px;color:var(--muted);font-size:14px;line-height:1.55}
"""

SECURITY_HEADERS = {
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
    "form-action 'self' https: http://localhost:* http://127.0.0.1:*; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    doc = (
        "<!DOCTYPE html><html lang=en><head><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)} · RepoRecall</title><style>{PAGE_CSS}</style></head>"
        f'<body><main><div class="brand">RepoRecall</div>{body}</main></body></html>'
    )
    return HTMLResponse(doc, status_code=status, headers=SECURITY_HEADERS)


def _client_line(request: dict[str, Any]) -> str:
    name = html.escape(request.get("client_name") or "An AI client")
    host = html.escape(httpx.URL(request["redirect_uri"]).host or request["redirect_uri"])
    return (
        f'<p><span class="client">{name}</span> wants to read and write your RepoRecall vault. '
        f"You'll return to <b>{host}</b>.</p>"
    )


def _login_form(
    blob: str, request: dict[str, Any], *, mode: str, error: str = "", email: str = ""
) -> HTMLResponse:
    signup = mode == "signup"
    err = f'<div class="error">{html.escape(error)}</div>' if error else ""
    other = "signin" if signup else "signup"
    switch_label = "I already have an account" if signup else "Create an account"
    body = (
        f"<h1>{'Create your RepoRecall account' if signup else 'Sign in to RepoRecall'}</h1>"
        f"{_client_line(request)}{err}"
        f'<form method="post" action="/login">'
        f'<input type="hidden" name="req" value="{html.escape(blob)}">'
        f'<input type="hidden" name="action" value="{mode}">'
        f'<label for="email">Email</label><input id="email" name="email" type="email" required '
        f'autocomplete="email" value="{html.escape(email)}">'
        f'<label for="password">Password</label><input id="password" name="password" '
        f'type="password" required minlength="6" '
        f'autocomplete="{"new-password" if signup else "current-password"}">'
        f"<button>{'Create account and connect' if signup else 'Sign in and connect'}</button>"
        "</form>"
        f'<form method="get" action="/login"><input type="hidden" name="req" '
        f'value="{html.escape(blob)}"><input type="hidden" name="mode" value="{other}">'
        f'<button class="secondary">{switch_label}</button></form>'
        "<small>Your vault is private to your account. RepoRecall never sees your chatbot's "
        "conversation; it only stores what the AI saves through its tools.</small>"
    )
    return _page("Sign in", body, 400 if error else 200)


def _code_form(blob: str, request: dict[str, Any], email: str, error: str = "") -> HTMLResponse:
    err = f'<div class="error">{html.escape(error)}</div>' if error else ""
    body = (
        "<h1>Check your email</h1>"
        f"<p>We sent a 6-digit code to <b>{html.escape(email)}</b>.</p>{err}"
        f'<form method="post" action="/login">'
        f'<input type="hidden" name="req" value="{html.escape(blob)}">'
        '<input type="hidden" name="action" value="verify">'
        f'<input type="hidden" name="email" value="{html.escape(email)}">'
        '<label for="code">Verification code</label><input id="code" name="code" required '
        'inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code">'
        "<button>Verify and connect</button></form>"
    )
    return _page("Verify email", body, 400 if error else 200)


def login_routes(provider: RepoRecallOAuthProvider, identity: Identity) -> list[Route]:
    signer = provider.signer

    def expired() -> HTMLResponse:
        return _page(
            "Link expired",
            "<h1>This sign-in link has expired</h1><p>Go back to your chatbot and connect "
            "RepoRecall again.</p>",
            400,
        )

    async def login(request: Request) -> Response:
        if request.method == "GET":
            blob = request.query_params.get("req", "")
            pending = signer.loads(blob)
            if pending is None:
                return expired()
            mode = "signup" if request.query_params.get("mode") == "signup" else "signin"
            return _login_form(blob, pending, mode=mode)

        form = await request.form()
        blob = str(form.get("req", ""))
        pending = signer.loads(blob)
        if pending is None:
            return expired()
        action = str(form.get("action", ""))
        email = str(form.get("email", "")).strip()[:320]
        password = str(form.get("password", ""))[:256]
        try:
            if action == "signin":
                user_id = await anyio.to_thread.run_sync(identity.sign_in, email, password)
            elif action == "signup":
                result = await anyio.to_thread.run_sync(identity.sign_up, email, password)
                if result.needs_verification or result.user_id is None:
                    return _code_form(blob, pending, email)
                user_id = result.user_id
            elif action == "verify":
                code = str(form.get("code", "")).strip()[:12]
                try:
                    user_id = await anyio.to_thread.run_sync(identity.verify_email, email, code)
                except IdentityError as exc:
                    return _code_form(blob, pending, email, str(exc))
            else:
                return expired()
        except IdentityError as exc:
            mode = "signup" if action == "signup" else "signin"
            return _login_form(blob, pending, mode=mode, error=str(exc), email=email)

        target = await anyio.to_thread.run_sync(provider.issue_code, pending, user_id)
        return RedirectResponse(target, status_code=302, headers={"Cache-Control": "no-store"})

    return [Route("/login", login, methods=["GET", "POST"])]
