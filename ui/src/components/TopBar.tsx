import { BrainCircuit, LogOut, PlugZap, Timer } from "lucide-react";
import { ThemeToggle } from "./ThemeToggle";
import type { LiveStatus } from "../hooks/useVaultEvents";
import type { Selection } from "../lib/vault";

/** Cloud mode only: the signed-in user and their actions. */
export interface AccountProps {
  email: string;
  onConnectAI: () => void;
  onSignOut: () => void;
}

const connectClass =
  "inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3.5 text-sm font-medium text-ink shadow-sm transition-colors hover:border-accent/60 hover:text-accent";

interface TopBarProps {
  selection: Selection | null;
  status: LiveStatus;
  revise: boolean;
  canRevise: boolean;
  onToggleRevise: () => void;
  mode: "local" | "cloud";
  account?: AccountProps;
  onConnectAI?: () => void; // local mode (cloud uses account.onConnectAI)
}

const LIVE_LABEL = { local: "Live Watcher Active", cloud: "Realtime Connected" };
const OFFLINE_LABEL = { local: "Watcher Offline", cloud: "Realtime Offline" };

const STATUS: Record<LiveStatus, { label: string; dot: string; pill: string }> = {
  live: { label: "", dot: "bg-live", pill: "border-live/30 bg-live/10 text-live" },
  connecting: {
    label: "Reconnecting…",
    dot: "bg-warn",
    pill: "border-warn/30 bg-warn/10 text-warn",
  },
  offline: { label: "", dot: "bg-danger", pill: "border-danger/30 bg-danger/10 text-danger" },
};

export function TopBar({
  selection,
  status,
  revise,
  canRevise,
  onToggleRevise,
  mode,
  account,
  onConnectAI,
}: TopBarProps) {
  const connect = account?.onConnectAI ?? onConnectAI;
  const s = STATUS[status];
  const label = status === "live" ? LIVE_LABEL[mode] : status === "offline" ? OFFLINE_LABEL[mode] : s.label;
  return (
    <header className="flex h-16 shrink-0 items-center gap-3 border-b border-line bg-surface/90 px-5 backdrop-blur">
      <div className="flex items-center gap-2.5 text-lg font-semibold tracking-tight">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent/12 text-accent">
          <BrainCircuit className="h-5 w-5" />
        </span>
        RepoRecall
      </div>
      {selection && (
        <span data-testid="active-space" className="ml-2 hidden rounded-lg bg-subtle px-2.5 py-1 text-sm text-muted sm:inline">
          <span className="capitalize">{selection.space}</span>
          {selection.folder && <span className="text-ink"> / {selection.folder}</span>}
        </span>
      )}
      <div className="flex-1" />
      <span
        data-testid="live-status"
        className={`hidden items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium md:inline-flex ${s.pill}`}
      >
        <span className="relative flex h-2 w-2">
          {status === "live" && <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${s.dot}`} />}
          <span className={`relative inline-flex h-2 w-2 rounded-full ${s.dot}`} />
        </span>
        {label}
      </span>
      <button
        type="button"
        data-testid="revise-toggle"
        onClick={onToggleRevise}
        disabled={!canRevise}
        aria-pressed={revise}
        title={canRevise ? "Cheatsheet + key Q&A" : "Open a project or resume first"}
        className={`inline-flex h-9 items-center gap-2 rounded-lg px-3.5 text-sm font-semibold shadow-sm transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
          revise ? "bg-ink text-surface hover:bg-ink/90" : "bg-accent text-on-accent hover:bg-accent/90"
        }`}
      >
        <Timer className="h-4 w-4" />
        {revise ? "Exit Revise" : "5-Min Revise"}
      </button>
      {connect && (
        <button type="button" data-testid="connect-ai" onClick={connect} className={connectClass}>
          <PlugZap className="h-4 w-4" />
          Connect AI
        </button>
      )}
      <ThemeToggle />
      {account && (
        <>
          <span className="hidden max-w-48 truncate text-sm text-muted lg:inline" title={account.email}>
            {account.email}
          </span>
          <button
            type="button"
            onClick={account.onSignOut}
            title="Sign out"
            aria-label="Sign out"
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-muted transition-colors hover:bg-subtle hover:text-ink"
          >
            <LogOut className="h-[18px] w-[18px]" />
          </button>
        </>
      )}
    </header>
  );
}
