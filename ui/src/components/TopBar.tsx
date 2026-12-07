import { BrainCircuit, LogOut, Menu, PanelLeftClose, PanelLeftOpen, PlugZap, Timer } from "lucide-react";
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
  "inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface px-2.5 text-sm font-medium text-ink shadow-sm transition-colors hover:border-accent/60 hover:text-accent md:px-3.5";

const iconButton =
  "inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted transition-colors hover:bg-subtle hover:text-ink";

export interface SidebarToggleProps {
  isDesktop: boolean;
  collapsed: boolean;
  drawerOpen: boolean;
  onToggle: () => void;
}

interface TopBarProps {
  selection: Selection | null;
  status: LiveStatus;
  revise: boolean;
  canRevise: boolean;
  onToggleRevise: () => void;
  mode: "local" | "cloud";
  account?: AccountProps;
  onConnectAI?: () => void; // local mode (cloud uses account.onConnectAI)
  sidebar: SidebarToggleProps;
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
  sidebar,
}: TopBarProps) {
  const connect = account?.onConnectAI ?? onConnectAI;
  const s = STATUS[status];
  const label = status === "live" ? LIVE_LABEL[mode] : status === "offline" ? OFFLINE_LABEL[mode] : s.label;
  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 border-b border-line bg-surface/85 px-3 backdrop-blur-md sm:gap-3 sm:px-4 lg:h-16 lg:px-5">
      <SidebarToggle {...sidebar} />
      <div className="flex min-w-0 items-center gap-2.5 text-lg font-semibold tracking-tight">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-accent/20 to-accent/5 text-accent ring-1 ring-accent/15">
          <BrainCircuit className="h-5 w-5" />
        </span>
        <span className="hidden min-[400px]:inline">RepoRecall</span>
      </div>
      {selection && (
        <span data-testid="active-space" className="ml-1 hidden min-w-0 truncate rounded-lg bg-subtle px-2.5 py-1 text-sm text-muted md:inline">
          <span className="capitalize">{selection.space}</span>
          {selection.folder && <span className="text-ink"> / {selection.folder}</span>}
        </span>
      )}
      <div className="flex-1" />
      <span
        data-testid="live-status"
        title={label}
        className={`inline-flex items-center gap-2 rounded-full border p-2 text-xs font-medium xl:px-3 xl:py-1 ${s.pill}`}
      >
        <span className="relative flex h-2 w-2">
          {status === "live" && <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${s.dot}`} />}
          <span className={`relative inline-flex h-2 w-2 rounded-full ${s.dot}`} />
        </span>
        <span className="hidden xl:inline">{label}</span>
      </span>
      <button
        type="button"
        data-testid="revise-toggle"
        onClick={onToggleRevise}
        disabled={!canRevise}
        aria-pressed={revise}
        title={canRevise ? "Cheatsheet + key Q&A" : "Open a project or resume first"}
        aria-label={revise ? "Exit Revise" : "5-Min Revise"}
        className={`inline-flex h-9 shrink-0 items-center gap-2 rounded-lg px-2.5 text-sm font-semibold shadow-sm transition-colors disabled:cursor-not-allowed disabled:opacity-40 sm:px-3.5 ${
          revise ? "bg-ink text-surface hover:bg-ink/90" : "bg-accent text-on-accent hover:bg-accent/90"
        }`}
      >
        <Timer className="h-4 w-4" />
        <span className="hidden sm:inline">{revise ? "Exit Revise" : "5-Min Revise"}</span>
      </button>
      {connect && (
        <button type="button" data-testid="connect-ai" onClick={connect} aria-label="Connect AI" className={connectClass}>
          <PlugZap className="h-4 w-4" />
          <span className="hidden md:inline">Connect AI</span>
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
            className={iconButton}
          >
            <LogOut className="h-[18px] w-[18px]" />
          </button>
        </>
      )}
    </header>
  );
}

function SidebarToggle({ isDesktop, collapsed, drawerOpen, onToggle }: SidebarToggleProps) {
  const keys = /Mac|iPhone|iPad/.test(navigator.userAgent) ? "⌘B" : "Ctrl+B";
  const label = isDesktop
    ? `${collapsed ? "Expand" : "Collapse"} sidebar (${keys})`
    : drawerOpen
      ? "Close vault menu"
      : "Open vault menu";
  const Icon = !isDesktop ? Menu : collapsed ? PanelLeftOpen : PanelLeftClose;
  return (
    <button
      type="button"
      data-testid="sidebar-toggle"
      onClick={onToggle}
      title={label}
      aria-label={label}
      aria-expanded={isDesktop ? !collapsed : drawerOpen}
      className={iconButton}
    >
      <Icon className="h-5 w-5" />
    </button>
  );
}
