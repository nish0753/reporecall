"""`reporecall` command-line entry point."""

from __future__ import annotations

import argparse


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="reporecall", description="RepoRecall revision vault")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("mcp", help="Run the MCP server over stdio (for Claude, Cursor, etc.)")
    args = parser.parse_args(argv)

    if args.command == "mcp":
        from reporecall.mcp_server import run_stdio

        run_stdio()


if __name__ == "__main__":
    main()
