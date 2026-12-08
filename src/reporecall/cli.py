"""`reporecall` command-line entry point."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

DEFAULT_UI_PORT = 8765
UI_DIST = Path(__file__).resolve().parents[2] / "ui" / "dist"


def _run_ui(host: str, port: int, open_browser: bool) -> None:
    import uvicorn

    from reporecall.config import clones_dir
    from reporecall.storage.local import LocalStorageBackend
    from reporecall.web_server import create_app

    local = host in {"127.0.0.1", "localhost", "::1"}
    if not local:
        print(
            f"WARNING: binding to {host} exposes your vault (including resumes) to the network.",
            file=sys.stderr,
        )
    storage = LocalStorageBackend()
    app = create_app(
        storage,
        clones_root=clones_dir(storage.root),
        watch_root=storage.root,
        ui_dist=UI_DIST,
        allowed_hosts=None if local else ["*"],
    )
    url = f"http://{'localhost' if local else host}:{port}"
    if not (UI_DIST / "index.html").is_file():
        print(f"UI not built: run `cd ui && npm install && npm run build`. API only at {url}/api")
    print(f"RepoRecall viewer: {url}  (vault: {storage.root})", file=sys.stderr)
    if open_browser:
        threading.Timer(1.0, webbrowser.open, args=[url]).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="reporecall", description="RepoRecall revision vault")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("mcp", help="Run the MCP server over stdio (for Claude, Cursor, etc.)")
    ui = sub.add_parser("ui", help="Run the live vault viewer (FastAPI + SSE + React)")
    ui.add_argument("--host", default="127.0.0.1", help="Bind address (default: localhost only)")
    ui.add_argument("--port", type=int, default=DEFAULT_UI_PORT)
    ui.add_argument("--no-open", action="store_true", help="Don't open a browser tab")
    serve = sub.add_parser(
        "serve", help="Run the hosted multi-user MCP server (streamable HTTP + OAuth + Supabase)"
    )
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args(argv)

    if args.command == "mcp":
        from reporecall.mcp_server import run_stdio

        run_stdio()
    elif args.command == "ui":
        _run_ui(args.host, args.port, open_browser=not args.no_open)
    elif args.command == "serve":
        from reporecall.remote import run_remote

        run_remote(args.host, args.port)


if __name__ == "__main__":
    main()
