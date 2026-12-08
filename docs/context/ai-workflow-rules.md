# AI Workflow Rules

## Approach

Build RepoRecall phase by phase (Phases 1→4) with a spec-driven workflow. The
context files in `docs/context/` define what to build, how to build it, and
where things stand. Implement against them; don't infer or invent behavior.
Don't start a phase until the previous phase's verification passes.

## Scoping Rules

- Work on one feature unit at a time (for example, one storage backend or one
  MCP tool and its tests).
- Prefer small, verifiable increments over large speculative changes.
- Don't combine unrelated system boundaries (storage, harness, MCP wiring, web,
  UI) in one step.

## When to Split Work

Split an implementation step if it combines:

- Backend (Python) changes and frontend (`ui/`) changes
- A new `StorageBackend` implementation and changes to tool logic
- Behavior not clearly defined in the context files

If a change can't be verified end to end quickly, the scope is too broad. Split
it.

## Handling Missing Requirements

- Don't invent product behavior that the context files don't define.
- If a requirement is ambiguous, resolve it in the relevant context file before
  implementing.
- If a requirement is missing, add it as an open question in
  `progress-tracker.md` before continuing.

## Protected Files

Don't modify these unless explicitly asked:

- `uv.lock` and `ui/package-lock.json` (change them only through `uv add` /
  `npm install`)
- `src/reporecall/prompts/vault_contract.md` format rules (`## Step N: <Title>`,
  `**Code:** \`path:line\``, the cross-question entry format). The Phase 3 UI
  parses them.
- Applied Supabase migrations (`supabase/migrations/`): add new migrations instead of
  editing old ones.

## Keeping Docs in Sync

Update the relevant context file whenever implementation changes:

- System architecture or boundaries
- Storage model or vault layout
- Code conventions or standards
- Feature scope or MCP tool signatures

## Before Moving to the Next Unit

1. The current unit works end to end within its defined scope.
2. No invariant in `architecture.md` was violated.
3. `progress-tracker.md` reflects the completed work.
4. `uv run pytest` and `uv run ruff check .` pass (see Commands in
   `code-standards.md`).
5. At the end of a phase, the phase's verification command from the build spec
   passes.
