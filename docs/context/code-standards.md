# Code Standards

## Commands

| Task          | Command                                                          |
| ------------- | ---------------------------------------------------------------- |
| Install       | `uv sync`                                                        |
| Run locally   | `uv run reporecall mcp` (stdio MCP server)                       |
| Test (all)    | `uv run pytest`                                                  |
| Test (one)    | `uv run pytest tests/test_e2e.py::test_full_chain -q`            |
| Test (opt-in) | `uv run pytest -m mmdc` (real mmdc) / `uv run pytest -m network` |
| Lint / format | `uv run ruff check . && uv run ruff format --check .`            |
| Build (UI)    | `cd ui && npm run build` (tsc typecheck + vite build)            |
| Test (UI)     | `cd ui && npm test` (vitest)                                     |
| Run viewer    | `uv run python -m reporecall.cli ui`                             |
| Hosted server | `uv run python -m reporecall.cli serve` (needs `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_PUBLISHABLE_KEY`, `REPORECALL_PUBLIC_URL`) |
| UI cloud mode | `VITE_SUPABASE_URL=... VITE_SUPABASE_PUBLISHABLE_KEY=... npm run dev` |
| Migrations    | `npx supabase migration new <name>`, then `npx supabase db push` (linked project) |
| Deploy        | `gcloud run deploy reporecall --source . ...` (`docs/deployment.md`) |

## General

- Keep modules small and single-purpose; one concern per file.
- Keep tool logic in `vault.py` as plain functions. `mcp_server.py` stays a thin
  adapter.
- Fix root causes; don't stack workarounds.

## Python

- Python 3.11+, with full type hints on every function. Use `from __future__
  import annotations`.
- Model structured data (manifest, symbols) with Pydantic. Use plain dicts only
  at serialization edges.
- Raise domain errors (`VaultError` and its subclasses, `HarnessError`). Don't
  return error strings.
- Use `pathlib.Path`, not `os.path`.

## MCP Server

- Write every tool docstring for the LLM client: what the tool does, when to use
  it, and what it returns.
- `mcp_server.py` converts domain errors to `ToolError` with a clear,
  actionable message.
- Keep tool outputs compact. Truncate large maps and say how to get the full
  data (for example, read `manifest.json` with `read_vault`).

## Interfaces (API / CLI / jobs)

- Validate space, folder and path through `storage/paths.py` before any I/O.
- Accept only GitHub URLs at the `ingest_repo` boundary. Tests use local repos
  through the harness API, not the tool.
- Return consistent shapes. Tools return Markdown or JSON-serializable dicts.

## Data and Storage

- Only `StorageBackend` implementations touch vault storage.
- Text is UTF-8. Timestamps are UTC ISO-8601 with a `Z` suffix.
- `manifest.json` carries `schema_version`. Bump it when the shape changes.

## Testing

- Every unit ships with pytest tests that run offline.
- Tests use `tmp_path` vaults (`LocalStorageBackend(root=...)`) and local git
  repos built inside the test. They never use `~/.repo-vault` or the network.
- Mark tests that need the network or `mmdc` with `@pytest.mark.network` /
  `@pytest.mark.mmdc`. They are skipped by default. Offline tests stub external
  tools instead: a fake `mmdc` script on `PATH`, a local HTTP server for Kroki,
  and generated PDFs/PNGs (`tests/helpers.py`).
- Cloud code is tested offline. `FakeGateway` (`tests/gateway_fake.py`,
  in-memory) backs the `StorageBackend` contract tests and the OAuth flow
  tests; `httpx.MockTransport` checks `HttpSupabaseGateway`'s and `SupabaseIdentity`'s requests. The
  OAuth tests drive a real uvicorn server over HTTP (register, authorize,
  login, token, refresh, revoke) with a fake identity. Live Supabase checks
  stay out of the suite: they ran from scratch scripts during development.
- A change to `web/parsing.py` or `ui/src/lib/parsing.ts` updates the shared
  fixtures in `tests/fixtures/parsing/`. Both test suites read them.

## Styling

- Use the Tailwind theme names from `ui/src/index.css` (`bg-base`, `bg-surface`,
  `bg-subtle`, `text-ink`, `text-muted`, `text-accent`, `border-line`,
  `text-danger`, `bg-live`), which map to the `ui-context.md` tokens. No hex
  values in components.
- Keep pure logic in `ui/src/lib/` with vitest tests. Components stay
  presentational.
- Render user Markdown through `components/Markdown.tsx`; it resolves vault
  images and code refs and keeps Python dunders literal.
- Components get data only through the `DataSource` interface in
  `ui/src/data/`. They never call `fetch` or supabase-js directly, so local and
  cloud modes share every view.

## File Organization

- `src/reporecall/storage/`: `StorageBackend` interface, implementations and
  path validation
- `src/reporecall/harness/`: cloning, parsing, manifest models, diagrams
- `src/reporecall/prompts/`: contracts returned to MCP clients
- `tests/`: pytest suite; shared fixtures in `tests/conftest.py`
- `docs/context/`: spec-driven context docs
