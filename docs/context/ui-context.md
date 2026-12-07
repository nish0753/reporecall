# UI Context

Implemented in Phase 3 (`ui/`). The tokens below are defined in
`ui/src/index.css` and exposed to Tailwind under short names: `base`,
`surface`, `subtle`, `ink`, `muted`, `accent`, `line`, `danger`, `live`.

## Theme

Light only. A calm, dense technical reading surface: white and near-white
layered panels, thin borders, a single indigo accent for interactive elements,
and green reserved for live and just-added states.

## Colors

All components use these tokens through Tailwind theme extensions. No hardcoded
hex values in components.

| Role            | CSS Variable       | Value     |
| --------------- | ------------------ | --------- |
| Page background | `--bg-base`        | `#FBFBFC` |
| Surface         | `--bg-surface`     | `#FFFFFF` |
| Subtle surface  | `--bg-subtle`      | `#F4F5F7` |
| Primary text    | `--text-primary`   | `#16171A` |
| Muted text      | `--text-muted`     | `#6B6F76` |
| Primary accent  | `--accent-primary` | `#5E6AD2` |
| Border          | `--border-default` | `#E6E7EB` |
| Error           | `--state-error`    | `#D93F3F` |
| Success / live  | `--state-success`  | `#1F9D55` |

## Typography

| Role      | Font  | Variable      |
| --------- | ----- | ------------- |
| UI text   | Inter (if installed), else the system UI stack | `--font-sans` |
| Code/mono | JetBrains Mono (if installed), else SF Mono/Menlo | `--font-mono` |

No web fonts are fetched: the viewer works offline and makes no third-party requests.

## Border Radius

| Context           | Value / class        |
| ----------------- | -------------------- |
| Inline / small UI | 4px / `rounded`      |
| Cards / panels    | 8px / `rounded-lg`   |
| Modals / overlays | 12px / `rounded-xl`  |

## Component Library

Plain React components styled with Tailwind 4, in `ui/src/components/`
(no component library). Markdown rendering uses `react-markdown` +
`remark-gfm`, wrapped in `Markdown.tsx`, with the `@tailwindcss/typography`
plugin through the `.prose-vault` class. Add a new component only when a
pattern repeats.

## Layout Patterns

- App shell: a top bar (title, active space, `Live Watcher Active` pill,
  `5-Min Revise` toggle), a collapsible left sidebar, and a main content pane.
- Sidebar: fixed width (about 280px), with the tree grouped into Projects,
  Resume, Handbooks and Notes, a search input at the top, and a right border as
  the separator.
- Workflow view: a vertical list of numbered Step Cards with `file:line` code
  pills.
- Q&A view: one card per entry. Entries younger than 30 s get a green
  `Just Added via MCP` badge.
- Diagrams: inline previews that open a zoomable, pannable overlay (wheel,
  +/-, 0 to reset, Esc to close) with a download action.
- Resume: the folder lists Parsed Resume → Project Recall Map → Grill
  Questions → Resume PDF. Resume docs show a "Resume PDF" header button that
  opens an inline preview (open in new tab / download).
- Notes: flat list under Notes, newest first, showing the title plus date.
- 5-Min Revise: projects show the cheatsheet and the top 3 `03_interview_qa`
  questions per section; resumes show the recall map and grill questions.
  Answers start hidden (click to reveal).

- Local mode also has a `Connect AI` button. Its dialog shows stdio configs from
  `GET /api/connect`: this machine's Python, `PYTHONPATH`, the vault directory and a
  `PATH` that includes `mmdc`/`node`. No token is needed.
- Cloud mode (Phase 4):
  - Signed out: a centered sign-in card (email and password, a toggle between
    Sign in and Sign up) on `bg-base`.
  - Signed in: the top bar shows the user's email, a `Connect AI` button and
    Sign out. The live pill reads `Realtime Connected`.
  - Connect AI modal:
    - token list (label, created, last used, Revoke);
    - "Generate token", which shows the token once with a copy button;
    - tabs with ready-to-paste config for Claude Code, Claude Desktop
      (`mcp-remote`), Cursor and Gemini CLI.
  - Code pills link to GitHub only, with no inline snippet.

## Icons

Lucide React, stroke icons only: `h-4 w-4` inline and `h-5 w-5` in buttons.
