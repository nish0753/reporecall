import {
  BookOpen,
  ChevronRight,
  FileText,
  FolderGit2,
  NotebookPen,
  Search,
  UserRound,
  Workflow,
  X,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import type { FolderNode, Space, SpaceNode, Tree } from "../api";
import { fileLabel, noteName, orderFiles, RESUME_PDF, visibleFiles, type Selection } from "../lib/vault";

const SPACE_META: Record<Space, { label: string; icon: LucideIcon; empty: string }> = {
  projects: { label: "Projects", icon: FolderGit2, empty: "Ingest a repo with ingest_repo" },
  resume: { label: "Resume", icon: UserRound, empty: "Add one with ingest_resume" },
  handbooks: { label: "Handbooks", icon: BookOpen, empty: "Ask your AI for a study handbook" },
  notes: { label: "Notes", icon: NotebookPen, empty: "Ask your AI to save a discussion" },
};

interface SidebarProps {
  tree: Tree | null;
  selection: Selection | null;
  onSelect: (sel: Selection) => void;
  /** docked: beside the content (desktop). rail: collapsed to icons. drawer: over the page. */
  variant: "docked" | "rail" | "drawer";
  onExpand?: () => void;
  onClose?: () => void;
}

export function Sidebar({ tree, selection, onSelect, variant, onExpand, onClose }: SidebarProps) {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();

  if (variant === "rail") {
    return (
      <aside
        data-testid="sidebar-rail"
        className="flex w-16 shrink-0 flex-col items-center gap-1.5 border-r border-line bg-surface py-3"
        aria-label="Vault (collapsed)"
      >
        <RailButton icon={Search} label="Search vault" onClick={onExpand} />
        <div className="my-1.5 h-px w-8 bg-line" />
        {tree?.spaces.map((node) => {
          const meta = SPACE_META[node.space];
          const count = node.flat ? node.files.length : node.folders.length;
          return (
            <RailButton
              key={node.space}
              icon={meta.icon}
              label={`${meta.label} (${count})`}
              active={selection?.space === node.space}
              badge={count}
              onClick={onExpand}
            />
          );
        })}
      </aside>
    );
  }

  return (
    <aside
      data-testid={variant === "drawer" ? "sidebar-drawer" : "sidebar"}
      className={`flex shrink-0 flex-col bg-surface ${
        variant === "drawer" ? "h-full w-[85vw] max-w-80 shadow-xl" : "w-72 border-r border-line"
      }`}
    >
      {variant === "drawer" && (
        <div className="flex h-14 items-center justify-between border-b border-line px-4">
          <span className="font-semibold tracking-tight">Your vault</span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close sidebar"
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-muted hover:bg-subtle hover:text-ink"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
      )}
      <div className="p-3">
        <label className="flex h-10 items-center gap-2 rounded-lg border border-line bg-base px-3 transition-colors focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15">
          <Search className="h-4 w-4 shrink-0 text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search vault…"
            aria-label="Search vault"
            className="w-full bg-transparent text-sm outline-none placeholder:text-muted"
          />
        </label>
      </div>
      <nav className="flex-1 overflow-y-auto px-2 pb-4 text-sm" aria-label="Vault">
        {tree?.spaces.map((node) => (
          <SpaceGroup key={node.space} node={node} query={q} selection={selection} onSelect={onSelect} />
        ))}
      </nav>
    </aside>
  );
}

function RailButton({
  icon: Icon,
  label,
  active,
  badge,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  active?: boolean;
  badge?: number;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      aria-label={label}
      className={`relative inline-flex h-10 w-10 items-center justify-center rounded-xl transition-colors ${
        active ? "bg-accent/12 text-accent" : "text-muted hover:bg-subtle hover:text-ink"
      }`}
    >
      <Icon className="h-[18px] w-[18px]" />
      {badge !== undefined && badge > 0 && (
        <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-subtle px-1 text-center text-[11px] font-semibold leading-4 text-muted ring-2 ring-surface">
          {badge}
        </span>
      )}
    </button>
  );
}

function matches(q: string, ...texts: string[]): boolean {
  return !q || texts.some((t) => t.toLowerCase().includes(q));
}

function SpaceGroup({
  node,
  query,
  selection,
  onSelect,
}: {
  node: SpaceNode;
  query: string;
  selection: Selection | null;
  onSelect: (sel: Selection) => void;
}) {
  const [open, setOpen] = useState(true);
  const meta = SPACE_META[node.space];
  const Icon = meta.icon;

  // Notes are flat YYYY-MM-DD_slug.md files directly under the space (no folders).
  const notes = node.flat
    ? node.files.filter((f) => {
        const n = noteName(f);
        return matches(query, f, n.title);
      })
    : [];
  const folders = node.flat
    ? []
    : node.folders.filter(
        (f) => matches(query, f.name) || visibleFiles(f.files).some((p) => matches(query, p, fileLabel(p))),
      );
  const count = node.flat ? node.files.length : node.folders.length;
  if (query && notes.length === 0 && folders.length === 0) return null;

  return (
    <div className="mb-1" data-testid={`space-${node.space}`}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="mt-2 flex w-full items-center gap-2 rounded-lg px-2 py-2 text-xs font-semibold uppercase tracking-wider text-muted transition-colors hover:bg-subtle hover:text-ink"
      >
        <ChevronRight className={`h-3.5 w-3.5 transition-transform ${open || query ? "rotate-90" : ""}`} />
        <Icon className="h-4 w-4" />
        <span className="flex-1 text-left">{meta.label}</span>
        <span className="rounded-full bg-subtle px-2 py-0.5 text-xs font-medium normal-case tracking-normal">{count}</span>
      </button>
      {(open || query) && (
        <div className="ml-3 border-l border-line pl-2">
          {count === 0 && <p className="px-2 py-1 text-xs text-muted">{meta.empty}</p>}
          {notes.map((file) => {
            const n = noteName(file);
            const active = selection?.space === "notes" && selection.path === file;
            return (
              <FileRow
                key={file}
                active={active}
                onClick={() => onSelect({ space: "notes", folder: "", path: file })}
                label={n.title}
                hint={n.date ?? undefined}
              />
            );
          })}
          {folders.map((folder) => (
            <FolderGroup
              key={folder.name}
              space={node.space}
              folder={folder}
              query={query}
              selection={selection}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function FolderGroup({
  space,
  folder,
  query,
  selection,
  onSelect,
}: {
  space: Space;
  folder: FolderNode;
  query: string;
  selection: Selection | null;
  onSelect: (sel: Selection) => void;
}) {
  const isActiveFolder = selection?.space === space && selection.folder === folder.name;
  const [open, setOpen] = useState(isActiveFolder);
  const expanded = open || isActiveFolder || Boolean(query);
  const folderHit = matches(query, folder.name);
  const files = visibleFiles(folder.files).filter((p) => folderHit || matches(query, p, fileLabel(p)));
  const top = files.filter((f) => !f.startsWith("02_workflows/"));
  const workflows = files.filter((f) => f.startsWith("02_workflows/"));
  // Projects: 00, 01, [workflows], 03, 04. Resume: reading order with the PDF last.
  const before = space === "projects" ? top.filter((f) => f < "02") : [];
  const after = orderFiles(space, space === "projects" ? top.filter((f) => f >= "02") : top);

  const row = (path: string) => (
    <FileRow
      key={path}
      active={isActiveFolder && selection?.path === path}
      onClick={() => onSelect({ space, folder: folder.name, path })}
      label={fileLabel(path)}
      icon={path === RESUME_PDF ? FileText : undefined}
      testId={path === RESUME_PDF ? "sidebar-resume-pdf" : undefined}
    />
  );

  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={`flex w-full items-center gap-1.5 rounded-lg px-2 py-2 text-left transition-colors hover:bg-subtle lg:py-1.5 ${
          isActiveFolder ? "font-medium text-ink" : "text-ink/90"
        }`}
      >
        <ChevronRight className={`h-3.5 w-3.5 shrink-0 text-muted transition-transform ${expanded ? "rotate-90" : ""}`} />
        <span className="truncate">{folder.name}</span>
      </button>
      {expanded && (
        <div className="ml-3 border-l border-line pl-2">
          {before.map(row)}
          {workflows.length > 0 && (
            <div className="mt-0.5">
              <p className="flex items-center gap-1.5 px-2 py-1 text-xs font-semibold uppercase tracking-wider text-muted">
                <Workflow className="h-3 w-3" /> Workflows
              </p>
              <div className="ml-2">{workflows.map(row)}</div>
            </div>
          )}
          {after.map(row)}
          {files.length === 0 && <p className="px-2 py-1 text-xs text-muted">Empty</p>}
        </div>
      )}
    </div>
  );
}

function FileRow({
  label,
  hint,
  active,
  onClick,
  icon: Icon,
  testId,
}: {
  label: string;
  hint?: string;
  active: boolean;
  onClick: () => void;
  icon?: LucideIcon;
  testId?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      data-testid={testId}
      aria-current={active ? "page" : undefined}
      className={`relative flex w-full items-center gap-1.5 rounded-lg px-2.5 py-2 text-left transition-colors lg:py-1.5 ${
        active ? "bg-accent/10 font-medium text-accent" : "text-ink/80 hover:bg-subtle hover:text-ink"
      }`}
    >
      {active && <span aria-hidden className="absolute -left-[9px] top-1.5 bottom-1.5 w-0.5 rounded-full bg-accent" />}
      {Icon && <Icon className="h-3.5 w-3.5 shrink-0" />}
      <span className="flex-1 truncate">{label}</span>
      {hint && <span className="shrink-0 font-mono text-xs text-muted">{hint}</span>}
    </button>
  );
}
