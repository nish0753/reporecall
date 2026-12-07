# UI Context

Implemented in Phase 3 (`ui/`), restyled on 2026-12-07 (warm theme, dark mode, larger
type). The tokens below are defined in `ui/src/index.css` and exposed to Tailwind under
short names: `base`, `surface`, `subtle`, `ink`, `muted`, `accent`, `on-accent`, `line`,
`danger`, `live`, `warn`, `scrim`. Components never hardcode hex values. Because `text-base`
would be read as the base colour, sizes use explicit classes (`text-sm`, `text-[1rem]`) and
"text on dark fill" uses `text-surface` / `text-on-accent`.

## Theme

Warm and friendly, but still a reading surface: cream and paper layers, soft borders, a
terracotta accent for interactive elements, green only for live / just-added states.

Light and dark both exist. The preference (`system` → `light` → `dark`, cycled by
`ThemeToggle` in the top bar and on the sign-in page) is stored in localStorage
`reporecall-theme` (`lib/theme.ts`, `hooks/useTheme.ts`). An inline script in `index.html`
sets `<html data-theme>` before first paint to avoid a flash. Tailwind's `dark:` variant
targets `[data-theme="dark"]`. The server-rendered OAuth `/login` page (`oauth.py`
`PAGE_CSS`) uses the same palette and follows `prefers-color-scheme`.

## Colors

| Role            | CSS Variable       | Light     | Dark      |
| --------------- | ------------------ | --------- | --------- |
| Page background | `--bg-base`        | `#faf6f0` | `#171412` |
| Surface         | `--bg-surface`     | `#fffdf9` | `#1f1b18` |
| Subtle surface  | `--bg-subtle`      | `#f3ece2` | `#2a2420` |
| Primary text    | `--text-primary`   | `#2b2420` | `#f1eae1` |
| Muted text      | `--text-muted`     | `#6f6257` | `#b3a596` |
| Primary accent  | `--accent-primary` | `#a94c25` | `#e9875a` |
| Text on accent  | `--on-accent`      | `#ffffff` | `#1a1411` |
| Border          | `--border-default` | `#e7ddd0` | `#3a322b` |
| Error           | `--state-error`    | `#b93a32` | `#f07a6e` |
| Success / live  | `--state-success`  | `#2a7349` | `#5cc98f` |
| Warning         | `--state-warning`  | `#8c5a0f` | `#e3b04b` |
| Shadow / scrim  | `--shadow-color`   | `32 24 16` | `0 0 0`  |

## Typography

| Role      | Font | Variable |
| --------- | ---- | -------- |
| UI text   | Figtree Variable (`@fontsource-variable/figtree`, bundled) | `--font-sans` |
| Code/mono | JetBrains Mono Variable (`@fontsource-variable/jetbrains-mono`, bundled) | `--font-mono` |

Fonts are bundled into the build, so the viewer still makes no third-party requests.
Scale: xs 13px, sm 15px, base 16px, lg 19px, xl 22px, 2xl 28px. Rendered Markdown
(`.prose-vault`) is 16px with line-height 1.75. Nothing in the UI is below 13px.

## Border Radius

| Context           | Value / class        |
| ----------------- | -------------------- |
| Inline / small UI | 6px / `rounded-md`   |
| Cards / panels    | 12px / `rounded-xl`  |
| Modals / sign-in  | 16px / `rounded-2xl` |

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
- Files by type (`fileKind` in `lib/vault.ts`): Markdown/JSON are parsed views; `.txt`
  / `.csv` show verbatim in a mono block; PDFs embed with Open / Download; images show
  inline with Download; anything else (HTML, audio, video) gets a download-only card that
  explains why web pages aren't opened. Non-Markdown labels carry their type ("Paper ·
  PDF"); dated names show without the date in headings.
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
