"""Shallow-clone GitHub repos into the clone cache and compute incremental diffs."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from pathlib import Path

from git import Git, GitCommandError, InvalidGitRepositoryError, Repo

GIT_TIMEOUT_S = 300
_GITHUB_PREFIX = "https://github.com/"
_SYMREF_RE = re.compile(r"^ref:\s*refs/heads/(?P<branch>\S+)\s+HEAD$", re.M)

_GITHUB_RE = re.compile(
    r"^(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/(?P<repo>[A-Za-z0-9._-]+?)"
    r"(?:\.git)?(?:/.*)?/?$"
)


class HarnessError(Exception):
    """Cloning or parsing failed."""


@dataclass(frozen=True)
class RepoRef:
    owner: str
    name: str
    clone_url: str

    @property
    def canonical_url(self) -> str:
        return self.clone_url.removesuffix(".git")


@dataclass(frozen=True)
class SyncResult:
    repo_dir: Path
    head_sha: str
    previous_sha: str | None
    changed_files: list[str] | None  # None => full parse required


def parse_github_url(url: str) -> RepoRef:
    """Accept https/ssh/bare GitHub URLs, including /tree/<branch>/... suffixes."""
    m = _GITHUB_RE.match(url.strip())
    if not m or m.group("repo") in {".", ".."}:
        raise HarnessError(
            f"Not a GitHub repository URL: {url!r}. Expected e.g. https://github.com/owner/repo"
        )
    owner, name = m.group("owner"), m.group("repo")
    return RepoRef(owner=owner, name=name, clone_url=f"https://github.com/{owner}/{name}.git")


def _auth_header(token: str) -> str:
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return f"AUTHORIZATION: basic {basic}"


def git_env(token: str | None) -> dict[str, str]:
    """Environment for every git call.

    Credential prompts are disabled so the stdio server never hangs. With a token,
    git gets an Authorization header scoped to github.com through env-only config
    (GIT_CONFIG_*). The token never goes into the clone URL, argv, or .git/config.
    """
    env = {"GIT_TERMINAL_PROMPT": "0"}
    if token:
        env |= {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": f"http.{_GITHUB_PREFIX}.extraheader",
            "GIT_CONFIG_VALUE_0": _auth_header(token),
        }
    return env


def scrub(text: str, token: str | None) -> str:
    """Remove the token (raw or inside the encoded header) from text meant for humans."""
    if not token:
        return text
    for secret in (token, _auth_header(token).split()[-1]):
        text = text.replace(secret, "***")
    return text


def _git_error(action: str, exc: GitCommandError, token: str | None) -> HarnessError:
    detail = " ".join((exc.stderr or str(exc)).split())
    detail = scrub(detail.removeprefix("stderr:").strip().strip("'").strip(), token)
    hint = ""
    if "Remote branch" in detail or "couldn't find remote ref" in detail:
        hint = " Check the branch name, or omit it to use the default branch."
    elif "Authentication" in detail or "could not read Username" in detail:
        hint = " The repository may be private or may not exist." + (
            "" if token else " For private repos, set GITHUB_TOKEN in the server's env."
        )
    return HarnessError(f"git {action} failed: {detail}.{hint}")


def _has_commit(repo: Repo, sha: str) -> bool:
    try:
        repo.git.cat_file("-e", f"{sha}^{{commit}}")
        return True
    except GitCommandError:
        return False


def detect_default_branch(ref: RepoRef, token: str | None = None) -> str:
    """The remote's default branch, read from its HEAD symref (`git ls-remote --symref`)."""
    try:
        out = Git().ls_remote(
            "--symref", ref.clone_url, "HEAD", env=git_env(token), kill_after_timeout=60
        )
    except GitCommandError as exc:
        raise _git_error("ls-remote", exc, token) from exc
    m = _SYMREF_RE.search(out)
    if not m:
        raise HarnessError(
            f"Couldn't detect the default branch of {ref.canonical_url}; pass branch explicitly."
        )
    return m.group("branch")


def remote_head_sha(ref: RepoRef, branch: str, token: str | None = None) -> str | None:
    """The commit `branch` points at on the remote, or None if the branch doesn't exist."""
    try:
        out = Git().ls_remote(
            ref.clone_url, f"refs/heads/{branch}", env=git_env(token), kill_after_timeout=60
        )
    except GitCommandError as exc:
        raise _git_error("ls-remote", exc, token) from exc
    first = out.split()
    return first[0] if first else None


def sync_repo(
    ref: RepoRef, branch: str, dest: Path, last_sha: str | None, token: str | None = None
) -> SyncResult:
    """Clone (depth 1) or fetch the branch into `dest`, and diff against `last_sha`.

    `changed_files` is None when a full parse is needed: fresh clone, unknown
    previous commit, or a previous commit that can't be fetched.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    env = git_env(token)
    fresh = not (dest / ".git").is_dir()
    try:
        if fresh:
            repo = Repo.clone_from(
                ref.clone_url,
                dest,
                depth=1,
                branch=branch,
                single_branch=True,
                env=env,
                kill_after_timeout=GIT_TIMEOUT_S,
            )
        else:
            repo = Repo(dest)
            repo.git.update_environment(**env)
            origin = repo.remotes.origin.url
            if origin.removesuffix(".git") != ref.clone_url.removesuffix(".git"):
                raise HarnessError(
                    f"Clone cache {dest} belongs to {origin}, not {ref.clone_url}. "
                    "Delete that directory to re-clone."
                )
            repo.git.fetch("--depth=1", "origin", branch, kill_after_timeout=GIT_TIMEOUT_S)
            repo.git.checkout("--force", "-B", branch, "FETCH_HEAD")
            repo.git.clean("-fdx")
    except GitCommandError as exc:
        raise _git_error("clone" if fresh else "fetch", exc, token) from exc
    except InvalidGitRepositoryError as exc:
        raise HarnessError(f"Clone cache {dest} is corrupt; delete it to re-clone.") from exc

    head = repo.head.commit.hexsha
    if fresh or not last_sha:
        return SyncResult(dest, head, last_sha, None)
    if last_sha == head:
        return SyncResult(dest, head, last_sha, [])
    if not _has_commit(repo, last_sha):
        try:
            repo.git.fetch("--depth=1", "origin", last_sha, kill_after_timeout=GIT_TIMEOUT_S)
        except GitCommandError:
            return SyncResult(dest, head, last_sha, None)
    try:
        out = repo.git.diff("--name-only", "--no-renames", last_sha, head)
    except GitCommandError:
        return SyncResult(dest, head, last_sha, None)
    return SyncResult(dest, head, last_sha, [line for line in out.splitlines() if line])
