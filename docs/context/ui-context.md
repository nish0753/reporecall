# UI Context

The UI is built in Phase 3. The tokens below are a proposal that follows the
spec's "clean Linear/Cursor light aesthetic"; confirm them before Phase 3.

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
| UI text   | Inter | `--font-sans` |
| Code/mono | JetBrains Mono | `--font-mono` |

## Border Radius

| Context           | Value / class        |
| ----------------- | -------------------- |
| Inline / small UI | 4px / `rounded`      |
| Cards / panels    | 8px / `rounded-lg`   |
| Modals / overlays | 12px / `rounded-xl`  |

## Component Library

Plain React components styled with Tailwind, in `ui/src/components/`. Markdown
rendering uses `react-markdown` + `remark-gfm`. Add a new component only when a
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
- Diagrams: inline previews that open a zoomable overlay with a download action.

## Icons

Lucide React, stroke icons only: `h-4 w-4` inline and `h-5 w-5` in buttons.
