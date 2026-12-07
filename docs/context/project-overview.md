# RepoRecall

## Overview

RepoRecall is a zero-API-cost hybrid MCP platform and cloud revision vault for
interview preparation. A user connects the AI client they already have (Claude,
Gemini or ChatGPT) to the RepoRecall MCP server. When they share a GitHub repo,
upload a resume, ask for a study handbook, request an HLD/LLD diagram or discuss
a topic, the server runs deterministic tools (cloning, AST parsing, diagram
rendering) and the client's LLM writes structured Markdown and PNG diagrams into
an organized Revision Vault. A companion web UI watches the vault live, so the
user can revise in 5–10 minutes before an interview without needing an LLM.

## Goals

1. RepoRecall's backend makes no LLM API calls. The connected MCP client is the
   only LLM.
2. Every workflow step in the vault cites a real `file:line` in the ingested repo,
   taken from deterministic parsing.
3. The user can open the vault in the web UI and revise any project in 5–10
   minutes, starting from `00_cheatsheet.md`.
4. Local and cloud versions share one core: moving from Phase 3 to Phase 4 swaps
   the `StorageBackend` without rewriting the tools.

## Core Flow

1. The user adds the RepoRecall MCP server to their AI client (stdio locally,
   streamable-http with a personal token in the cloud).
2. The user shares a GitHub URL. `ingest_repo` clones or updates it, parses it
   with AST, writes `manifest.json`, and returns a compact symbol map plus the
   vault contract.
3. Following the contract, the client's LLM writes `00_cheatsheet.md`,
   `01_architecture.md`, `02_workflows/*.md` and `03_interview_qa.md` through
   `save_document`, using `get_code_slice` to ground its claims.
4. The client renders HLD/LLD diagrams with `render_diagram_png` (Phase 2) and
   embeds them.
5. During cross-questioning, the client appends Q&A with `save_revision_note`.
6. The web UI streams vault changes live. Before an interview, the user opens
   it and revises.

## Features

### Vault (4 top-level spaces)

- `projects/<repo-name>/`: `manifest.json`, `00_cheatsheet.md`,
  `01_architecture.md`, `02_workflows/*.md`, `03_interview_qa.md`,
  `04_cross_questions.md`, `diagrams/*.png`
- `resume/<resume-name>/`: `resume_parsed.md`, `project_recall_map.md`,
  `grill_questions.md`
- `handbooks/<topic-name>/`: multi-chapter study guides + `diagrams/*.png`
- `notes/<YYYY-MM-DD>_<slug>.md`: ad-hoc chat discussions saved on demand

### MCP tools

- Phase 1: `ingest_repo`, `save_document`, `get_code_slice`,
  `save_revision_note`, `read_vault`
- Phase 2: `render_diagram_png`, `ingest_resume`
- Phase 6: `attach_file_from_url` (server-side, SSRF-guarded fetch into
  `<folder>/attachments/`), `get_download_url`; `save_document` also takes
  `.txt .json .csv .html` (2 MiB cap)

### Web UI (Phase 3)

- Live tree of the 4 spaces, with search
- Step cards for workflows, with clickable `file:line` code pills
- Zoomable, downloadable diagrams; Q&A cards with a "Just Added via MCP" badge
- A "5-Min Revise" mode that opens the cheatsheet and key Q&A

### Cloud (Phases 4–5)

- InsForge accounts (email + password, confirmed by email code), row-level
  security per user, private asset bucket
- Remote MCP over streamable-http that any OAuth-capable chatbot can connect to
  (claude.ai, ChatGPT developer mode, Claude Code, Gemini CLI): create an account
  first, then sign in from the chatbot. Personal tokens for header-only clients.
- InsForge Realtime in place of the local file watcher
- One Google Cloud Run service hosts the MCP endpoint, the sign-in page and the viewer

## Scope

### In Scope

- Phases 1–4 as described above
- Python and JS/TS repos for parsing (Python via `ast`, JS/TS via regex)

### Out of Scope

- Any LLM calls inside the backend
- Private GitHub repos in the cloud (supported locally through `GITHUB_TOKEN`)
- Resume uploads in the web UI (resumes come from the user's AI client, with
  consent)
- OAuth for web-chat MCP clients (an open question in `progress-tracker.md`)
- Editing vault content from the web UI (the UI is read-only in Phases 1–3)

## Success Criteria

1. Phase 1: the pytest chain (parse repo → `manifest.json` → `save_document` →
   `save_revision_note` → `read_vault`) passes offline, and a real MCP client
   can call all 5 tools over stdio.
2. Phase 2: a sample Mermaid flowchart renders to PNG bytes starting with
   `\x89PNG` and is saved at `diagrams/hld.png`.
3. Phase 3: a Q&A appended with `save_revision_note` appears in the open browser
   without a refresh, within about 200 ms of the write.
4. Phase 4: two users on the deployed stack can't see each other's vaults, and
   each one's MCP token writes only to their own data.
