import type { InsForgeClient } from "@insforge/sdk";
import { KeyRound, Loader2, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { ConfigTabs, CopyButton } from "../components/ConfigTabs";
import { Modal } from "../components/Modal";
import { relativeTime } from "../lib/vault";
import { chatbotGuides, clientConfigs, generateToken, sha256Hex } from "../lib/tokens";

interface TokenRow {
  id: string;
  label: string;
  kind: "manual" | "access" | "refresh";
  client_id: string | null;
  created_at: string;
  last_used_at: string | null;
}

interface ConnectedApp {
  clientId: string;
  label: string;
  since: string;
  lastUsed: string | null;
}

const PLACEHOLDER = "<your-token>";

/** Group a user's OAuth tokens into one row per connected chatbot. */
function connectedApps(rows: TokenRow[]): ConnectedApp[] {
  const apps = new Map<string, ConnectedApp>();
  for (const r of rows) {
    if (!r.client_id) continue;
    const app = apps.get(r.client_id) ?? { clientId: r.client_id, label: r.label, since: r.created_at, lastUsed: null };
    if (r.created_at < app.since) app.since = r.created_at;
    if (r.last_used_at && (!app.lastUsed || r.last_used_at > app.lastUsed)) app.lastUsed = r.last_used_at;
    apps.set(r.client_id, app);
  }
  return [...apps.values()].sort((a, b) => (a.since < b.since ? 1 : -1));
}

/** Connect a chatbot (OAuth, just the URL) or a header-based client (personal token). */
export function ConnectAIModal({
  client,
  mcpUrl,
  onClose,
}: {
  client: InsForgeClient;
  mcpUrl: string;
  onClose: () => void;
}) {
  const db = client.database;
  const [rows, setRows] = useState<TokenRow[]>([]);
  const [label, setLabel] = useState("My AI client");
  const [fresh, setFresh] = useState<string | null>(null); // shown once, never stored
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const guides = chatbotGuides(mcpUrl);
  const [guide, setGuide] = useState(guides[0].id);

  const load = useCallback(async () => {
    const { data, error: err } = await db
      .from("mcp_tokens")
      .select("id,label,kind,client_id,created_at,last_used_at")
      .order("created_at", { ascending: false })
      .limit(500);
    if (err) setError(err.message);
    else setRows((data ?? []) as TokenRow[]);
  }, [db]);

  useEffect(() => {
    void load();
  }, [load]);

  const create = async () => {
    setBusy(true);
    setError(null);
    const token = generateToken();
    const { error: err } = await db
      .from("mcp_tokens")
      .insert([{ token_hash: await sha256Hex(token), label: label.trim().slice(0, 64) || "default" }]);
    if (err) setError(err.message);
    else {
      setFresh(token);
      await load();
    }
    setBusy(false);
  };

  const remove = async (column: "id" | "client_id", value: string, what: string) => {
    if (!window.confirm(`Disconnect ${what}? It will lose access to your vault.`)) return;
    const { error: err } = await db.from("mcp_tokens").delete().eq(column, value);
    if (err) setError(err.message);
    await load();
  };

  const apps = connectedApps(rows);
  const manual = rows.filter((r) => r.kind === "manual");
  const active = guides.find((g) => g.id === guide) ?? guides[0];

  return (
    <Modal
      title="Connect AI (MCP)"
      subtitle="Your chatbot signs in to this account and then reads and writes your vault."
      onClose={onClose}
    >
      <h3 className="mt-5 text-sm font-semibold">Server URL</h3>
      <div className="mt-1.5 flex items-center gap-2">
        <code className="flex-1 truncate rounded-md border border-line bg-subtle px-2 py-1.5 font-mono text-xs">
          {mcpUrl}
        </code>
        <CopyButton text={mcpUrl} />
      </div>

      <div className="mt-4 flex flex-wrap gap-1" role="tablist">
        {guides.map((g) => (
          <button
            key={g.id}
            type="button"
            role="tab"
            aria-selected={g.id === active.id}
            onClick={() => setGuide(g.id)}
            className={`rounded-md px-2.5 py-1 text-xs font-medium ${
              g.id === active.id ? "bg-accent text-on-accent" : "bg-subtle text-muted hover:text-ink"
            }`}
          >
            {g.label}
          </button>
        ))}
      </div>
      <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">
        {active.steps.map((step) => (
          <li key={step} className="break-words">
            {step}
          </li>
        ))}
      </ol>

      <h3 className="mt-6 text-sm font-semibold">Connected apps</h3>
      {apps.length === 0 ? (
        <p className="mt-2 text-sm text-muted">None yet. Connect a chatbot with the URL above.</p>
      ) : (
        <ul className="mt-2 divide-y divide-line rounded-lg border border-line">
          {apps.map((a) => (
            <li key={a.clientId} className="flex items-center justify-between px-3 py-2 text-sm">
              <span className="min-w-0">
                <span className="font-medium">{a.label}</span>
                <span className="ml-2 text-xs text-muted">
                  {a.lastUsed ? `used ${relativeTime(a.lastUsed)}` : `connected ${relativeTime(a.since)}`}
                </span>
              </span>
              <button
                type="button"
                onClick={() => void remove("client_id", a.clientId, a.label)}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-danger hover:bg-danger/10"
              >
                <Trash2 className="h-3.5 w-3.5" /> Disconnect
              </button>
            </li>
          ))}
        </ul>
      )}

      <details className="mt-6">
        <summary className="cursor-pointer text-sm font-semibold">Use a personal token instead</summary>
        <p className="mt-2 text-xs text-muted">
          For clients that send an Authorization header (Cursor, mcp-remote). Treat it like a password.
        </p>
        <div className="mt-3 flex gap-2">
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            maxLength={64}
            aria-label="Token label"
            className="flex-1 rounded-md border border-line bg-surface px-3 py-1.5 text-sm outline-none focus:border-accent"
          />
          <button
            type="button"
            onClick={() => void create()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3 py-1.5 text-sm font-semibold text-on-accent shadow-sm hover:bg-accent/90 disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
            Generate token
          </button>
        </div>
        {fresh && (
          <div className="mt-3 rounded-lg border border-live/30 bg-live/5 p-3">
            <p className="text-xs font-medium text-live">Copy it now: it won't be shown again.</p>
            <div className="mt-1.5 flex items-center gap-2">
              <code className="flex-1 truncate rounded bg-surface px-2 py-1 font-mono text-xs">{fresh}</code>
              <CopyButton text={fresh} />
            </div>
          </div>
        )}
        <ConfigTabs
          configs={clientConfigs(mcpUrl, fresh ?? PLACEHOLDER)}
          note={fresh ? undefined : `replace ${PLACEHOLDER} with a token you generated`}
        />
        {manual.length > 0 && (
          <ul className="mt-3 divide-y divide-line rounded-lg border border-line">
            {manual.map((t) => (
              <li key={t.id} className="flex items-center justify-between px-3 py-2 text-sm">
                <span className="min-w-0">
                  <span className="font-medium">{t.label}</span>
                  <span className="ml-2 text-xs text-muted">
                    created {relativeTime(t.created_at)} ·{" "}
                    {t.last_used_at ? `used ${relativeTime(t.last_used_at)}` : "never used"}
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => void remove("id", t.id, `the token "${t.label}"`)}
                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-danger hover:bg-danger/10"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Revoke
                </button>
              </li>
            ))}
          </ul>
        )}
      </details>
      {error && <p className="mt-3 text-sm text-danger">{error}</p>}
    </Modal>
  );
}
