import { Check, Copy } from "lucide-react";
import { useState } from "react";
import type { ClientConfig, ClientId } from "../lib/tokens";

/** Tabs of ready-to-paste MCP client configs, each with a copy button. */
export function ConfigTabs({ configs, note }: { configs: ClientConfig[]; note?: string }) {
  const [tab, setTab] = useState<ClientId>("claude-code");
  const active = configs.find((c) => c.id === tab) ?? configs[0];
  return (
    <div>
      <div className="mt-2 flex flex-wrap gap-1" role="tablist">
        {configs.map((c) => (
          <button
            key={c.id}
            type="button"
            role="tab"
            aria-selected={c.id === active.id}
            onClick={() => setTab(c.id)}
            className={`rounded-md px-2.5 py-1 text-sm ${
              c.id === active.id ? "bg-ink text-surface" : "text-muted hover:bg-subtle hover:text-ink"
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>
      <p className="mt-2 text-xs text-muted">
        {active.where}
        {note && ` · ${note}`}
      </p>
      <div className="relative mt-1.5">
        <pre className="max-h-72 overflow-auto rounded-lg border border-line bg-subtle p-3 pr-12 font-mono text-xs leading-5">
          {active.snippet}
        </pre>
        <span className="absolute right-2 top-2">
          <CopyButton text={active.snippet} />
        </span>
      </div>
    </div>
  );
}

export function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      aria-label="Copy"
      onClick={() =>
        void navigator.clipboard.writeText(text).then(() => {
          setDone(true);
          window.setTimeout(() => setDone(false), 1500);
        })
      }
      className="rounded-md border border-line bg-surface p-1.5 text-muted hover:border-accent hover:text-accent"
    >
      {done ? <Check className="h-3.5 w-3.5 text-live" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  );
}
