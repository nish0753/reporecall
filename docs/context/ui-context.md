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

### Landing page (cloud, signed out; 2026-12-08)

- `cloud/Landing.tsx` is the front page for signed-out visitors: nav (How it works,
  Features, Privacy, FAQ, Sign in, Get started), a hero with a product illustration built
  in HTML/CSS, four "how it works" steps, features, privacy/trust points, supported
  chatbots as plain text (no logos), FAQ, a final call to action and a footer.
- Facts only: what the tools really do. No invented numbers, testimonials or prices.
- Connecting needs an account: every "connect" call to action goes to sign-up; the MCP
  server URL is shown only after sign-in (Connect AI dialog). A new account opens Connect
  AI right after verification.
- Routing while signed out: `#/signup` and `#/signin` show the auth card (with a link back
  home); anything else shows the landing page. A vault deep link (`#/projects/...`) goes
  straight to sign-in and is kept for after it.

### Responsive shell (2026-12-08)

| Width | Sidebar | Top bar |
| --- | --- | --- |
| ≥ 1024px (`lg`) | Docked (288px). A toggle in the top bar (and ⌘/Ctrl+B) collapses it to a 64px rail of space icons with counts; clicking a rail icon expands it. The choice persists in localStorage `reporecall-sidebar`. | Full labels |
| < 1024px | Hidden. A menu button opens it as a drawer (85vw, max 320px) over a scrim; it closes on selection, the scrim, Esc or its X. | Revise / Connect AI become icon buttons below `sm`/`md`; the live pill becomes a dot; the email hides |

- Content padding grows with width (`px-4` → `px-6` → `px-10`); tables and code blocks
  scroll sideways inside the document instead of widening the page.
- Dialogs are bottom sheets on phones (full width, rounded top) and centered cards from `sm`.
- Tap targets in the sidebar and top bar are at least 36px tall.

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

### Motion and hover (2026-12-08)

- Cards use the `.lift` class (`src/index.css`): on hover they rise 5px and scale to 1.02,
  with `--shadow-lift`, an accent-tinted border and a soft accent glow that follows the
  cursor (`--mx`/`--my`, set by `lib/spotlight.ts` on pointermove). Applied to workflow
  step cards, Q&A cards, cross-question entries, download cards and the landing's step,
  feature and chatbot cards. New card-like surfaces should use `.lift` too.
- Only for `(hover: hover) and (pointer: fine)`: touch screens get static cards.
  `prefers-reduced-motion` turns off the lift, press and modal animations.
- Buttons press to 0.97 on `:active` (not full-width rows). Modals fade and scale in
  (`modal-in`); `Modal` takes `size="sm"` for confirmations.
- Sign out asks first (`cloud/SignOutDialog.tsx`): Cancel is focused, the danger button
  signs out this browser only (`scope: "local"`) and returns to the landing page.

## Icons

Lucide React, stroke icons only: `h-4 w-4` inline and `h-5 w-5` in buttons.
