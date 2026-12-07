// Sidebar layout: docked or collapsed to a rail on desktop, a drawer on small screens.

export const SIDEBAR_KEY = "reporecall-sidebar";
/** Tailwind's `lg`: at and above this width the sidebar docks beside the content. */
export const DESKTOP_QUERY = "(min-width: 1024px)";

export type SidebarPref = "expanded" | "collapsed";

export function parseSidebarPref(raw: string | null | undefined): SidebarPref {
  return raw === "collapsed" ? "collapsed" : "expanded";
}

/** The toggle shortcut: ⌘B on macOS, Ctrl+B elsewhere (no other modifiers). */
export function isSidebarShortcut(e: Pick<KeyboardEvent, "key" | "metaKey" | "ctrlKey" | "altKey" | "shiftKey">): boolean {
  return e.key.toLowerCase() === "b" && (e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey;
}
