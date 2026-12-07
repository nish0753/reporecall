import { BrainCircuit, Timer } from "lucide-react";
import type { LiveStatus } from "../hooks/useVaultEvents";
import type { Selection } from "../lib/vault";

interface TopBarProps {
  selection: Selection | null;
  status: LiveStatus;
  revise: boolean;
  canRevise: boolean;
  onToggleRevise: () => void;
}

const STATUS: Record<LiveStatus, { label: string; dot: string; pill: string }> = {
  live: { label: "Live Watcher Active", dot: "bg-live", pill: "border-live/30 bg-live/10 text-live" },
  connecting: {
    label: "Reconnecting…",
    dot: "bg-amber-500",
    pill: "border-amber-500/30 bg-amber-500/10 text-amber-700",
  },
  offline: { label: "Watcher Offline", dot: "bg-danger", pill: "border-danger/30 bg-danger/10 text-danger" },
};

export function TopBar({ selection, status, revise, canRevise, onToggleRevise }: TopBarProps) {
  const s = STATUS[status];
  return (
    <header className="flex h-12 shrink-0 items-center gap-4 border-b border-line bg-surface px-4">
      <div className="flex items-center gap-2 font-semibold tracking-tight">
        <BrainCircuit className="h-5 w-5 text-accent" />
        RepoRecall
      </div>
      {selection && (
        <span data-testid="active-space" className="rounded-md bg-subtle px-2 py-0.5 text-xs text-muted">
          <span className="capitalize">{selection.space}</span>
          {selection.folder && <span className="text-ink"> / {selection.folder}</span>}
        </span>
      )}
      <div className="flex-1" />
      <span
        data-testid="live-status"
        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${s.pill}`}
      >
        <span className="relative flex h-2 w-2">
          {status === "live" && <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${s.dot}`} />}
          <span className={`relative inline-flex h-2 w-2 rounded-full ${s.dot}`} />
        </span>
        {s.label}
      </span>
      <button
        type="button"
        data-testid="revise-toggle"
        onClick={onToggleRevise}
        disabled={!canRevise}
        aria-pressed={revise}
        title={canRevise ? "Cheatsheet + key Q&A" : "Open a project or resume first"}
        className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium shadow-sm transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
          revise ? "bg-ink text-white hover:bg-ink/90" : "bg-accent text-white hover:bg-accent/90"
        }`}
      >
        <Timer className="h-4 w-4" />
        {revise ? "Exit Revise" : "5-Min Revise"}
      </button>
    </header>
  );
}
