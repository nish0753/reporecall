"""Shared fixtures: a temp vault and a local git repo standing in for GitHub (offline)."""

from __future__ import annotations

import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest
from git import Actor, Repo

from reporecall.harness.cloner import RepoRef
from reporecall.storage.local import LocalStorageBackend

AUTHOR = Actor("Test", "test@example.com")

SAMPLE_FILES: dict[str, str] = {
    "app/__init__.py": '"""Sample app."""\n',
    "app/main.py": """\
        from fastapi import FastAPI
        from app.service import UserService

        app = FastAPI()
        service = UserService()


        @app.get("/users/{user_id}")
        def get_user(user_id: int) -> dict:
            return service.fetch(user_id)


        @app.post("/users")
        async def create_user(payload: dict) -> dict:
            return service.create(payload)


        if __name__ == "__main__":
            import uvicorn

            uvicorn.run(app)
        """,
    "app/service.py": """\
        class UserService:
            def __init__(self) -> None:
                self.db = {}

            def fetch(self, user_id: int) -> dict:
                return self._lookup(user_id)

            def create(self, payload: dict) -> dict:
                self.db[payload["id"]] = payload
                return payload

            def _lookup(self, user_id: int) -> dict:
                return self.db.get(user_id, {})
        """,
    "web/server.js": """\
        // app.get('/commented-out', nope)
        const express = require('express');
        const { formatUser } = require('./format');

        const app = express();

        class Cache {
          constructor() {
            this.items = new Map();
          }

          get(key) {
            return this.items.get(key);
          }
        }

        const cache = new Cache();

        function listUsers(req, res) {
          const s = "not { a brace";
          res.json(formatUser(cache.get('users')));
        }

        app.get('/api/users', listUsers);

        app.listen(3000);
        """,
    "web/format.ts": """\
        export const formatUser = (u: unknown): string => JSON.stringify(u);

        export function shout(msg: string): string {
          return msg.toUpperCase();
        }
        """,
    "package-lock.json": "{}\n",
    "node_modules/leftpad/index.js": "module.exports = function leftpad() {};\n",
    "README.md": "# Sample app\n",
}


def write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(textwrap.dedent(content))


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorageBackend:
    return LocalStorageBackend(root=tmp_path / "vault")


@pytest.fixture
def clones_root(storage: LocalStorageBackend) -> Path:
    return storage.root / ".clones"


@pytest.fixture
def upstream(tmp_path: Path) -> Repo:
    """A local 'GitHub' repo on branch main with the sample files committed."""
    path = tmp_path / "upstream" / "sample-app"
    repo = Repo.init(path, initial_branch="main")
    write_files(path, SAMPLE_FILES)
    repo.git.add(A=True)
    repo.index.commit("initial", author=AUTHOR, committer=AUTHOR)
    return repo


@pytest.fixture
def repo_ref(upstream: Repo) -> RepoRef:
    return RepoRef(owner="local", name="sample-app", clone_url=f"file://{upstream.working_dir}")


@pytest.fixture
def commit(upstream: Repo) -> Callable[[dict[str, str | None]], str]:
    """Commit changes to upstream: {path: content} writes, {path: None} deletes."""

    def _commit(changes: dict[str, str | None]) -> str:
        root = Path(upstream.working_dir)
        for rel, content in changes.items():
            if content is None:
                (root / rel).unlink()
            else:
                write_files(root, {rel: content})
        upstream.git.add(A=True)
        return upstream.index.commit("change", author=AUTHOR, committer=AUTHOR).hexsha

    return _commit
