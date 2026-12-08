# RepoRecall

A zero-API-cost MCP server and revision vault. Connect the AI client you already
use (Claude, Cursor, Gemini, ChatGPT), share a GitHub repo, and it writes
grounded interview-revision notes (cheatsheet, architecture, step-by-step
workflows with real `file:line` references, Q&A) into a local vault at
`~/.repo-vault/`. The server never calls an LLM. Your client is the LLM.

**Status:** Phases 1–4 are built:
- local vault, GitHub AST harness and stdio MCP server;
- Mermaid → PNG diagrams and resume ingestion;
- a live vault viewer;
- a multi-user cloud mode on Supabase + Google Cloud Run: create an account, then connect any
  chatbot that supports remote MCP (claude.ai, ChatGPT, Claude Code, Gemini CLI) with OAuth.

Phase 4 has offline tests only; it hasn't run against a live deployment yet. See
[docs/deployment.md](docs/deployment.md).

## Setup

Requires Python 3.11+, [`uv`](https://docs.astral.sh/uv/) and `git`. Diagram rendering needs
[mermaid-cli](https://github.com/mermaid-js/mermaid-cli) on the server's `PATH`:

```bash
npm install -g @mermaid-js/mermaid-cli   # provides `mmdc` (Node 18+)
```

```bash
uv sync
uv run pytest          # offline test suite
uv run pytest -m mmdc  # real Mermaid → PNG render (needs mmdc)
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

Optional settings for the server's `env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `REPORECALL_VAULT_DIR` | `~/.repo-vault` | Vault location |
| `GITHUB_TOKEN` | unset | Ingest private repos. Sent to git only as an env-scoped header for `github.com`; never stored in the clone config, `manifest.json`, logs or errors |
| `REPORECALL_ALLOW_KROKI_FALLBACK` | `false` | If `mmdc` is missing, render through Kroki. **This sends diagram source to a third party** |
| `REPORECALL_KROKI_URL` | `https://kroki.io` | Use a self-hosted Kroki instead |
| `REPORECALL_PUPPETEER_CONFIG` | unset | Puppeteer config passed to `mmdc -p` (e.g. `--no-sandbox` in Docker) |

GUI apps don't inherit your shell `PATH`. Use an absolute `uv` path, and if `mmdc` was
installed with nvm, add its directory to `env.PATH`, e.g.
`"PATH": "/Users/you/.nvm/versions/node/v22.22.0/bin:/usr/bin:/bin"`.
`PYTHONPATH` keeps the server importable even when macOS marks the venv's `.pth`
files hidden (this happens in iCloud-synced folders such as `~/Desktop`), which
makes Python skip them.

## Vault viewer (live)

```bash
cd ui && npm install && npm run build && cd ..   # once, and after UI changes (Node 18+)
uv run python -m reporecall.cli ui                # http://localhost:8765, opens a browser tab
```

The viewer only reads the vault. It updates live (watchdog → SSE) whenever your AI client
calls a RepoRecall tool, and it binds to `127.0.0.1` because the vault holds personal data.
Options: `--port`, `--no-open`, `--host` (prints a warning if not localhost).

**Try live sync:** open *Cross-Questions* for a project, then ask your AI client to save a
cross-question (or run the snippet below). The card appears without a refresh, with a green
**Just Added via MCP** badge for 30 seconds.

```bash
PYTHONPATH=src uv run python -c "
from reporecall import vault; from reporecall.storage.local import LocalStorageBackend
print(vault.save_revision_note(LocalStorageBackend(), 'projects', '<repo-folder>',
      'manual-test', 'Does live sync work?', 'Yes, via SSE.'))"
```

UI development with hot reload: run `reporecall ui --no-open` (API on :8765), then
`cd ui && npm run dev` (http://localhost:5173, which proxies `/api`). UI tests: `cd ui && npm test`.

## Cloud mode

Run the hosted server with `reporecall serve` (or the `Dockerfile`, deployed to Cloud Run). It
needs `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_PUBLISHABLE_KEY` and `REPORECALL_PUBLIC_URL`, and
serves three things from one origin:
- streamable HTTP MCP at `/mcp`;
- an OAuth 2.1 server (discovery, dynamic client registration, PKCE) whose `/login` page signs
  users in or up against Supabase Auth, so a chatbot needs only the server URL;
- the web viewer at `/`, with sign-up, realtime updates and a **Connect AI** dialog that shows
  the URL, lists connected apps and creates personal tokens for header-only clients.

The cloud differs from the local server in four ways:
- it accepts public repos only;
- it keeps no clone: each ingest clones into a temporary directory that is deleted afterwards;
- `get_code_slice` reads the file from GitHub at the ingested commit;
- resumes are text only.

Resumes are never uploaded to RepoRecall. You share the resume with your AI client, and notes
are saved only when you agree. For the Supabase + Cloud Run setup, see
[docs/deployment.md](docs/deployment.md).

## Tools

| Tool | Purpose |
| --- | --- |
| `ingest_repo(github_url, branch="")` | Clone or re-sync (default branch unless given), parse with AST, write `manifest.json`; returns the symbol map and the vault contract |
| `save_document(space, folder, filename, content)` | Write Markdown into `projects/`, `resume/`, `handbooks/` or `notes/` |
| `get_code_slice(repo, file_path, start_line, end_line)` | Exact numbered source lines from the local clone |
| `save_revision_note(space, folder, step_ref, question, answer)` | Append a timestamped Q&A to `04_cross_questions.md` |
| `read_vault(space="", folder="", filename="")` | Browse or read the vault |
| `render_diagram_png(space, folder, name, mermaid_code, diagram_type="hld")` | Mermaid → `diagrams/<name>.png`; returns the Markdown embed |
| `ingest_resume(name, resume_text_or_pdf_path)` | Resume text or a local PDF (copied as `resume.pdf`) → text plus the resume contract |

Try it: *"Ingest https://github.com/pallets/markupsafe and build my revision vault for it."*

## Vault layout

```
~/.repo-vault/
  projects/<repo>/   manifest.json, 00_cheatsheet.md, 01_architecture.md,
                     02_workflows/*.md, 03_interview_qa.md, 04_cross_questions.md, diagrams/
  resume/<name>/     handbooks/<topic>/     notes/<YYYY-MM-DD>_<slug>.md
  .clones/<repo>/    local clone cache (safe to delete)
```
