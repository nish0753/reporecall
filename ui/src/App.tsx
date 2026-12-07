import { Inbox, PlugZap } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FolderNode, Tree, VaultEvent } from "./api";
import { DocPane } from "./components/DocPane";
import { LocalConnectModal } from "./components/LocalConnectModal";
import { ReviseView, revisePlan } from "./components/ReviseView";
import { Sidebar } from "./components/Sidebar";
import { TopBar, type AccountProps } from "./components/TopBar";
import { useData } from "./data/source";
import { useSidebar } from "./hooks/useSidebar";
import { useVaultEvents } from "./hooks/useVaultEvents";
import { fromHash, selectionKey, toHash, visibleFiles, type Selection } from "./lib/vault";

const TREE_REFRESH_DEBOUNCE_MS = 120;

export default function App({ account }: { account?: AccountProps }) {
  const data = useData();
  const [tree, setTree] = useState<Tree | null>(null);
  const [treeError, setTreeError] = useState<string | null>(null);
  const [selection, setSelection] = useState<Selection | null>(() => fromHash(window.location.hash));
  const [revise, setRevise] = useState(false);
  const [connectOpen, setConnectOpen] = useState(false);
  // Per-file counters bumped by SSE events; documents refetch when theirs changes.
  const [ticks, setTicks] = useState<Record<string, number>>({});
  const treeTimer = useRef<number | undefined>(undefined);
  const sidebar = useSidebar();
  const { closeDrawer } = sidebar;

  const loadTree = useCallback(() => {
    data
      .fetchTree()
      .then((t) => {
        setTree(t);
        setTreeError(null);
      })
      .catch((e: Error) => setTreeError(e.message));
  }, [data]);

  useEffect(loadTree, [loadTree]);

  useEffect(() => {
    const onHash = () => setSelection(fromHash(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const status = useVaultEvents((event: VaultEvent) => {
    if (event.space && event.filename !== undefined) {
      const key = selectionKey(event.space, event.folder ?? "", event.filename);
      setTicks((t) => ({ ...t, [key]: (t[key] ?? 0) + 1 }));
    }
    window.clearTimeout(treeTimer.current);
    treeTimer.current = window.setTimeout(loadTree, TREE_REFRESH_DEBOUNCE_MS);
  });

  // Reload everything after a reconnect, in case events were missed while offline.
  const wasLive = useRef(false);
  useEffect(() => {
    if (status === "live" && !wasLive.current) {
      if (tree) loadTree();
      setTicks((t) => Object.fromEntries(Object.entries(t).map(([k, v]) => [k, v + 1])));
    }
    wasLive.current = status === "live";
  }, [status]); // only on status transitions

  const navigate = useCallback(
    (sel: Selection) => {
      setRevise(false);
      closeDrawer();
      window.location.hash = toHash(sel);
    },
    [closeDrawer],
  );

  // Default view: the first project's cheatsheet (or first file anywhere).
  useEffect(() => {
    if (selection || !tree) return;
    for (const space of tree.spaces) {
      if (space.flat && space.files[0]) return navigate({ space: space.space, folder: "", path: space.files[0] });
      for (const folder of space.folders) {
        const files = visibleFiles(folder.files);
        const first = files.find((f) => f === "00_cheatsheet.md") ?? files[0];
        if (first) return navigate({ space: space.space, folder: folder.name, path: first });
      }
    }
  }, [tree, selection, navigate]);

  const folderNode: FolderNode | null = useMemo(() => {
    if (!tree || !selection || !selection.folder) return null;
    const space = tree.spaces.find((s) => s.space === selection.space);
    return space?.folders.find((f) => f.name === selection.folder) ?? null;
  }, [tree, selection]);

  const canRevise = Boolean(selection && folderNode && revisePlan(selection.space));
  const reviseOn = revise && canRevise;
  const isPdf = selection?.path.toLowerCase().endsWith(".pdf");
  const empty = tree && tree.spaces.every((s) => s.files.length === 0 && s.folders.length === 0);

  return (
    <div className="flex h-full flex-col">
      <TopBar
        selection={selection}
        status={status}
        revise={reviseOn}
        canRevise={canRevise}
        onToggleRevise={() => setRevise((r) => !r)}
        mode={data.mode}
        account={account}
        onConnectAI={data.mode === "local" ? () => setConnectOpen(true) : undefined}
        sidebar={{
          isDesktop: sidebar.isDesktop,
          collapsed: sidebar.collapsed,
          drawerOpen: sidebar.drawerOpen,
          onToggle: sidebar.toggle,
        }}
      />
      {connectOpen && <LocalConnectModal onClose={() => setConnectOpen(false)} />}
      <div className="flex min-h-0 flex-1">
        {sidebar.isDesktop && (
          <Sidebar
            tree={tree}
            selection={selection}
            onSelect={navigate}
            variant={sidebar.collapsed ? "rail" : "docked"}
            onExpand={sidebar.expand}
          />
        )}
        {!sidebar.isDesktop && sidebar.drawerOpen && (
          <div className="fixed inset-0 z-40 flex" role="dialog" aria-modal="true" aria-label="Vault">
            <div className="absolute inset-0 bg-scrim backdrop-blur-[2px]" onClick={sidebar.closeDrawer} />
            <div className="relative h-full animate-[drawer-in_180ms_ease-out]">
              <Sidebar
                tree={tree}
                selection={selection}
                onSelect={navigate}
                variant="drawer"
                onClose={sidebar.closeDrawer}
              />
            </div>
          </div>
        )}
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div
            className={`mx-auto px-4 py-6 sm:px-6 sm:py-8 lg:px-10 ${
              isPdf && !reviseOn ? "h-full max-w-5xl" : sidebar.collapsed && sidebar.isDesktop ? "max-w-4xl" : "max-w-3xl"
            }`}
          >
            {treeError && (
              <p className="mb-4 rounded-lg border border-danger/30 bg-danger/5 p-3 text-sm text-danger">
                {data.mode === "cloud" ? "Can't load your vault" : "Can't reach the viewer API"}: {treeError}
              </p>
            )}
            {reviseOn && selection && folderNode ? (
              <ReviseView
                space={selection.space as "projects" | "resume"}
                folderNode={folderNode}
                ticks={ticks}
                navigate={navigate}
              />
            ) : selection ? (
              <DocPane
                key={selectionKey(selection.space, selection.folder, selection.path)}
                selection={selection}
                folderNode={folderNode}
                tick={ticks[selectionKey(selection.space, selection.folder, selection.path)] ?? 0}
                navigate={navigate}
              />
            ) : empty ? (
              <EmptyVault onConnectAI={account?.onConnectAI ?? (data.mode === "local" ? () => setConnectOpen(true) : undefined)} />
            ) : null}
          </div>
        </main>
      </div>
    </div>
  );
}

function EmptyVault({ onConnectAI }: { onConnectAI?: () => void }) {
  return (
    <div className="mt-24 flex flex-col items-center text-center">
      <Inbox className="h-10 w-10 text-muted" />
      <h1 className="mt-4 text-lg font-semibold">Your vault is empty</h1>
      <p className="mt-2 max-w-md text-sm text-muted">
        Connect RepoRecall to your AI client and ask it to ingest a repo, for example
        “Ingest https://github.com/owner/repo and build my revision vault.” New files appear here
        live.
      </p>
      {onConnectAI && (
        <button
          type="button"
          onClick={onConnectAI}
          className="mt-6 inline-flex h-10 items-center gap-2 rounded-lg bg-accent px-4 text-sm font-semibold text-on-accent shadow-sm hover:bg-accent/90"
        >
          <PlugZap className="h-4 w-4" /> Connect your AI
        </button>
      )}
    </div>
  );
}
