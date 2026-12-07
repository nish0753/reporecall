# RepoRecall

A zero-API-cost MCP server and revision vault. Connect the AI client you already
use (Claude, Cursor, Gemini, ChatGPT), share a GitHub repo, and it writes
grounded interview-revision notes (cheatsheet, architecture, step-by-step
workflows with real `file:line` references, Q&A) into a local vault at
`~/.repo-vault/`. The server never calls an LLM. Your client is the LLM.

**Status:** Phase 1 (local storage, GitHub AST harness, stdio MCP server).

## Setup

Requires Python 3.11+, [`uv`](https://docs.astral.sh/uv/) and `git`.

```bash
uv sync
uv run pytest          # offline test suite
```

## Connect a client

Claude Desktop (`~/Library/Application Support/Claude/claude_desktop_config.json`)
and Cursor (`~/.cursor/mcp.json` or `.cursor/mcp.json`) use the same shape.
Replace the paths with your own (`which uv`; the repo's absolute path):

```json
{
  "mcpServers": {
    "reporecall": {
      "command": "/Users/you/.local/bin/uv",
      "args": [
        "--directory", "/absolute/path/to/RepoRecall",
        "run", "python", "-m", "reporecall.cli", "mcp"
      ],
      "env": {
        "PYTHONPATH": "/absolute/path/to/RepoRecall/src"
      }
    }
  }
}
```

Claude Code:

```bash
claude mcp add reporecall -e PYTHONPATH=/absolute/path/to/RepoRecall/src -- \
  uv --directory /absolute/path/to/RepoRecall run python -m reporecall.cli mcp
```

Optional: set `REPORECALL_VAULT_DIR` in `env` to use a vault directory other than
`~/.repo-vault`.

Use an absolute `uv` path because GUI apps don't inherit your shell `PATH`.
`PYTHONPATH` keeps the server importable even when macOS marks the venv's `.pth`
files hidden (this happens in iCloud-synced folders such as `~/Desktop`), which
makes Python skip them.

## Tools

| Tool | Purpose |
| --- | --- |
| `ingest_repo(github_url, branch="main")` | Clone or re-sync, parse with AST, write `manifest.json`; returns the symbol map and the vault contract |
| `save_document(space, folder, filename, content)` | Write Markdown into `projects/`, `resume/`, `handbooks/` or `notes/` |
| `get_code_slice(repo, file_path, start_line, end_line)` | Exact numbered source lines from the local clone |
| `save_revision_note(space, folder, step_ref, question, answer)` | Append a timestamped Q&A to `04_cross_questions.md` |
| `read_vault(space="", folder="", filename="")` | Browse or read the vault |

Try it: *"Ingest https://github.com/pallets/markupsafe and build my revision vault for it."*

## Vault layout

```
~/.repo-vault/
  projects/<repo>/   manifest.json, 00_cheatsheet.md, 01_architecture.md,
                     02_workflows/*.md, 03_interview_qa.md, 04_cross_questions.md, diagrams/
  resume/<name>/     handbooks/<topic>/     notes/<YYYY-MM-DD>_<slug>.md
  .clones/<repo>/    local clone cache (safe to delete)
```
