import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import type { McpLaunch } from "../api";
import { useData } from "../data/source";
import { localClientConfigs } from "../lib/tokens";
import { ConfigTabs } from "./ConfigTabs";
import { Modal } from "./Modal";

/** Local mode: how to connect an AI client to this machine's stdio MCP server. */
export function LocalConnectModal({ onClose }: { onClose: () => void }) {
  const data = useData();
  const [launch, setLaunch] = useState<McpLaunch | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    data
      .localLaunch()
      .then(setLaunch)
      .catch((e: Error) => setError(e.message));
  }, [data]);

  return (
    <Modal
      title="Connect AI (MCP)"
      subtitle="Add RepoRecall to your AI client. It runs on this computer and writes to the vault shown here, so no token is needed."
      onClose={onClose}
    >
      {error && <p className="mt-4 text-sm text-danger">{error}</p>}
      {!launch && !error && (
        <p className="mt-4 flex items-center gap-2 text-sm text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading…
        </p>
      )}
      {launch && (
        <>
          <h3 className="mt-5 text-sm font-semibold">Client config</h3>
          <ConfigTabs configs={localClientConfigs(launch)} />
          <ol className="mt-4 list-decimal space-y-1 pl-5 text-sm text-muted">
            <li>Paste the config (or run the command), then restart the client.</li>
            <li>
              Ask it: <span className="text-ink">“Ingest https://github.com/owner/repo and build my revision vault.”</span>
            </li>
            <li>New notes appear here live.</li>
          </ol>
          {!launch.mmdc_found && (
            <p className="mt-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-700">
              Diagrams need mermaid-cli, which isn't installed: run <code>npm install -g @mermaid-js/mermaid-cli</code>,
              then reopen this dialog so the config includes its path.
            </p>
          )}
          <p className="mt-3 text-xs text-muted">
            Web chat apps (claude.ai, ChatGPT) can't start local programs; use a desktop or CLI client.
          </p>
        </>
      )}
    </Modal>
  );
}
