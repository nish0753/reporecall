import type { SupabaseClient } from "@supabase/supabase-js";
import { Check, Copy, KeyRound, Loader2, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { relativeTime } from "../lib/vault";
import { clientConfigs, generateToken, sha256Hex, type ClientId } from "../lib/tokens";

interface TokenRow {
  id: string;
  label: string;
  created_at: string;
  last_used_at: string | null;
}

const PLACEHOLDER = "<your-token>";

/** Create, list and revoke personal MCP tokens; copy a ready-to-paste client config. */
export function ConnectAIModal({
  client,
  mcpUrl,
  onClose,
}: {
  client: SupabaseClient;
  mcpUrl: string;
  onClose: () => void;
}) {
  const [tokens, setTokens] = useState<TokenRow[]>([]);
  const [label, setLabel] = useState("My AI client");
  const [fresh, setFresh] = useState<string | null>(null); // shown once, never stored
  const [tab, setTab] = useState<ClientId>("claude-code");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  const load = useCallback(async () => {
    const { data, error: err } = await client
      .from("mcp_tokens")
      .select("id,label,created_at,last_used_at")
      .order("created_at", { ascending: false });
    if (err) setError(err.message);
    else setTokens(data ?? []);
  }, [client]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const create = async () => {
    setBusy(true);
    setError(null);
    const token = generateToken();
    const { error: err } = await client
      .from("mcp_tokens")
      .insert({ token_hash: await sha256Hex(token), label: label.trim().slice(0, 64) || "default" });
    if (err) setError(err.message);
    else {
      setFresh(token);
      await load();
    }
    setBusy(false);
  };

  const revoke = async (id: string) => {
    if (!window.confirm("Revoke this token? Clients using it will stop working.")) return;
    const { error: err } = await client.from("mcp_tokens").delete().eq("id", id);
    if (err) setError(err.message);
    await load();
  };

  const copy = (text: string, key: string) => {
    void navigator.clipboard.writeText(text).then(() => {
      setCopied(key);
      window.setTimeout(() => setCopied(null), 1500);
    });
  };

  const configs = clientConfigs(mcpUrl, fresh ?? PLACEHOLDER);
  const active = configs.find((c) => c.id === tab) ?? configs[0];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="connect-ai-title"
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-line bg-surface p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between">
          <div>
            <h2 id="connect-ai-title" className="text-lg font-semibold">Connect AI (MCP)</h2>
            <p className="mt-1 text-sm text-muted">
              A personal token lets your AI client write to your vault. Treat it like a password.
            </p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted hover:bg-subtle">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-5 flex gap-2">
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
            className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:bg-accent/90 disabled:opacity-60"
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
              <CopyButton done={copied === "token"} onClick={() => copy(fresh, "token")} />
            </div>
          </div>
        )}
        {error && <p className="mt-3 text-sm text-danger">{error}</p>}

        <h3 className="mt-6 text-sm font-semibold">Client config</h3>
        <div className="mt-2 flex flex-wrap gap-1" role="tablist">
          {configs.map((c) => (
            <button
              key={c.id}
              type="button"
              role="tab"
              aria-selected={c.id === active.id}
              onClick={() => setTab(c.id)}
              className={`rounded-md px-2.5 py-1 text-sm ${
                c.id === active.id ? "bg-ink text-white" : "text-muted hover:bg-subtle hover:text-ink"
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>
        <p className="mt-2 text-xs text-muted">
          {active.where}
          {!fresh && ` · replace ${PLACEHOLDER} with a token you generated`}
        </p>
        <div className="relative mt-1.5">
          <pre className="overflow-x-auto rounded-lg border border-line bg-subtle p-3 pr-12 font-mono text-xs leading-5">
            {active.snippet}
          </pre>
          <span className="absolute right-2 top-2">
            <CopyButton done={copied === "config"} onClick={() => copy(active.snippet, "config")} />
          </span>
        </div>
        <p className="mt-2 text-xs text-muted">
          Web chat apps (claude.ai, ChatGPT) need OAuth connectors and can't send this header yet.
        </p>

        <h3 className="mt-6 text-sm font-semibold">Your tokens</h3>
        {tokens.length === 0 ? (
          <p className="mt-2 text-sm text-muted">No tokens yet.</p>
        ) : (
          <ul className="mt-2 divide-y divide-line rounded-lg border border-line">
            {tokens.map((t) => (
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
                  onClick={() => void revoke(t.id)}
                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-danger hover:bg-danger/10"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Revoke
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function CopyButton({ done, onClick }: { done: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label="Copy"
      className="rounded-md border border-line bg-surface p-1.5 text-muted hover:border-accent hover:text-accent"
    >
      {done ? <Check className="h-3.5 w-3.5 text-live" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  );
}
