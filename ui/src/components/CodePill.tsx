import { Code2, ExternalLink, Loader2, X } from "lucide-react";
import { useState } from "react";
import type { CodeRef, CodeSnippet } from "../api";
import { useData } from "../data/source";
import { useDocContext } from "../lib/context";
import { githubUrl } from "../lib/vault";

const CONTEXT_LINES = 3;

/**
 * A clickable `path:line` reference. Locally it expands the exact source from the clone; in the
 * cloud (no clone is kept) it links straight to the line on GitHub at the ingested commit.
 */
export function CodePill({ refInfo }: { refInfo: CodeRef }) {
  const ctx = useDocContext();
  const data = useData();
  const [open, setOpen] = useState(false);
  const [snippet, setSnippet] = useState<CodeSnippet | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const gh = githubUrl(ctx.meta, refInfo);

  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (next && !snippet && ctx.hasClone) {
      setLoading(true);
      setError(null);
      data
        .fetchCode(
        ctx.folder,
        refInfo.path,
        Math.max(1, refInfo.start - CONTEXT_LINES),
        refInfo.end + CONTEXT_LINES,
      )
        .then(setSnippet)
        .catch((e: Error) => setError(e.message))
        .finally(() => setLoading(false));
    }
  };

  if (!ctx.hasClone && gh) {
    return (
      <a
        href={gh}
        target="_blank"
        rel="noreferrer"
        title="Open on GitHub"
        className="inline-flex items-center gap-1 rounded border border-line bg-subtle px-1.5 py-0.5 align-baseline font-mono text-[12px] leading-none text-ink no-underline transition-colors hover:border-accent hover:text-accent"
      >
        <Code2 className="h-3 w-3" />
        {refInfo.raw}
        <ExternalLink className="h-3 w-3" />
      </a>
    );
  }

  return (
    <span className="inline">
      <button
        type="button"
        onClick={toggle}
        title={ctx.hasClone ? "Show source" : refInfo.raw}
        className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 align-baseline font-mono text-[12px] leading-none transition-colors ${
          open
            ? "border-accent bg-accent/10 text-accent"
            : "border-line bg-subtle text-ink hover:border-accent hover:text-accent"
        }`}
      >
        <Code2 className="h-3 w-3" />
        {refInfo.raw}
      </button>
      {open && (
        <span className="my-2 block overflow-hidden rounded-lg border border-line bg-surface">
          <span className="flex items-center justify-between border-b border-line bg-subtle px-3 py-1.5 text-xs text-muted">
            <span className="font-mono">{refInfo.path}</span>
            <span className="flex items-center gap-3">
              {gh && (
                <a href={gh} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-accent">
                  GitHub <ExternalLink className="h-3 w-3" />
                </a>
              )}
              <button type="button" onClick={() => setOpen(false)} aria-label="Close" className="hover:text-ink">
                <X className="h-3.5 w-3.5" />
              </button>
            </span>
          </span>
          {loading && (
            <span className="flex items-center gap-2 px-3 py-2 text-xs text-muted">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading source…
            </span>
          )}
          {error && <span className="block px-3 py-2 text-xs text-danger">{error}</span>}
          {!ctx.hasClone && !gh && (
            <span className="block px-3 py-2 text-xs text-muted">No local clone for this reference.</span>
          )}
          {snippet && (
            <span className="block max-h-80 overflow-auto py-1 font-mono text-[12px] leading-5">
              {snippet.lines.map((text, i) => {
                const n = snippet.start + i;
                const hit = n >= refInfo.start && n <= refInfo.end;
                return (
                  <span key={n} className={`flex whitespace-pre ${hit ? "bg-accent/10" : ""}`}>
                    <span className={`w-12 shrink-0 select-none pr-3 text-right ${hit ? "text-accent" : "text-muted"}`}>
                      {n}
                    </span>
                    <span className="pr-3">{text || " "}</span>
                  </span>
                );
              })}
            </span>
          )}
        </span>
      )}
    </span>
  );
}
