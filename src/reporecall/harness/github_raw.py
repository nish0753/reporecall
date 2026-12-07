"""Read one file of a public GitHub repo at a commit, without cloning (cloud get_code_slice)."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import quote

import httpx

from reporecall.harness.cloner import HarnessError, RepoRef

RAW_BASE = "https://raw.githubusercontent.com"
MAX_SOURCE_BYTES = 2 * 1024 * 1024
TIMEOUT = 20.0


class SourceNotFoundError(HarnessError):
    """The file doesn't exist at that commit (or the repo isn't public)."""


def raw_url(ref: RepoRef, sha: str, path: str) -> str:
    return f"{RAW_BASE}/{quote(ref.owner)}/{quote(ref.name)}/{quote(sha)}/{quote(path, safe='/')}"


def make_fetcher(client: httpx.Client | None = None) -> Callable[[RepoRef, str, str], str]:
    """A `vault.SourceFetcher` over raw.githubusercontent.com (public repos only)."""
    http = client or httpx.Client(timeout=TIMEOUT, follow_redirects=True)

    def fetch(ref: RepoRef, sha: str, path: str) -> str:
        url = raw_url(ref, sha, path)
        try:
            with http.stream("GET", url) as response:
                if response.status_code == 404:
                    raise SourceNotFoundError(
                        f"{path} not found in {ref.owner}/{ref.name} at {sha[:12]}."
                    )
                if not response.is_success:
                    raise HarnessError(f"GitHub returned {response.status_code} for {path}.")
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_SOURCE_BYTES:
                        raise HarnessError(f"{path} is larger than {MAX_SOURCE_BYTES} bytes.")
        except httpx.HTTPError as exc:
            raise HarnessError(f"Couldn't reach GitHub: {type(exc).__name__}") from None
        return bytes(data).decode("utf-8", errors="replace")

    return fetch
