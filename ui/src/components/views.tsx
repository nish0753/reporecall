import { ChevronDown, Download, ExternalLink, Eye, FileDown, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { CrossQuestion, QASection, Space, Workflow } from "../api";
import { useNow } from "../hooks/useNow";
import { useAssetUrl } from "../hooks/useAssetUrl";
import { useData } from "../data/source";
import { entryKey, fileLabel, isJustAdded, trackNewEntries } from "../lib/vault";
import { CodePill } from "./CodePill";
import { Markdown } from "./Markdown";

// -- 02_workflows/*.md -------------------------------------------------------

export function WorkflowView({ workflow }: { workflow: Workflow }) {
  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">{workflow.title || "Workflow"}</h1>
      {workflow.summary && <Markdown content={workflow.summary} className="mt-2 text-muted" />}
      <ol className="relative mt-6 space-y-4">
        {workflow.steps.map((step, i) => (
          <li key={`${step.number}-${i}`} className="relative flex gap-4">
            <div className="flex flex-col items-center">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-sm font-semibold text-on-accent shadow-sm">
                {step.number}
              </span>
              {i < workflow.steps.length - 1 && <span className="mt-1 w-px flex-1 bg-line" />}
            </div>
            <article
              data-testid="step-card"
              className="mb-1 min-w-0 flex-1 rounded-xl border border-line bg-surface p-5 shadow-sm"
            >
              <h3 className="text-[1.0625rem] leading-snug font-semibold">
                <Markdown content={step.title} inline />
              </h3>
              {step.body && <Markdown content={step.body} className="mt-1.5" />}
              {step.code_refs.length > 0 && (
                <div className="mt-3 flex flex-wrap items-start gap-1.5">
                  {step.code_refs.map((ref, j) => (
                    <CodePill key={`${ref.raw}-${j}`} refInfo={ref} />
                  ))}
                </div>
              )}
            </article>
          </li>
        ))}
      </ol>
      {workflow.steps.length === 0 && (
        <p className="mt-4 text-sm text-muted">No `## Step N:` sections found in this workflow.</p>
      )}
    </div>
  );
}

// -- 03_interview_qa.md / grill_questions.md ---------------------------------

/** Q&A cards. With `recall`, answers start hidden for active recall (5-Min Revise). */
export function QAView({
  sections,
  recall = false,
  limit,
}: {
  sections: QASection[];
  recall?: boolean;
  limit?: number;
}) {
  return (
    <div className="space-y-6">
      {sections.map((section) => (
        <section key={section.title}>
          <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">{section.title}</h2>
          <div className="space-y-2">
            {section.items.slice(0, limit).map((item, i) => (
              <QACard key={`${section.title}-${i}`} question={item.question} answer={item.answer} recall={recall} />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

function QACard({ question, answer, recall }: { question: string; answer: string; recall: boolean }) {
  const [shown, setShown] = useState(!recall);
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-sm">
      <button
        type="button"
        onClick={() => setShown((s) => !s)}
        className="flex w-full items-start justify-between gap-3 px-5 py-4 text-left transition-colors hover:bg-subtle/60"
      >
        <span className="text-[1rem] font-semibold leading-snug">
          <Markdown content={question} inline />
        </span>
        <ChevronDown className={`mt-0.5 h-4 w-4 shrink-0 text-muted transition-transform ${shown ? "rotate-180" : ""}`} />
      </button>
      {shown ? (
        <div className="border-t border-line px-5 py-4">
          <Markdown content={answer} />
        </div>
      ) : (
        <div className="flex items-center gap-1.5 border-t border-dashed border-line px-5 py-2.5 text-sm text-muted">
          <Eye className="h-3.5 w-3.5" /> Answer it in your head, then click to reveal
        </div>
      )}
    </div>
  );
}

// -- 04_cross_questions.md -------------------------------------------------

export function CrossQuestionsView({ entries, docKey }: { entries: CrossQuestion[]; docKey: string }) {
  const added = useRef<{ key: string; map: Map<string, number> | null }>({ key: docKey, map: null });
  if (added.current.key !== docKey) added.current = { key: docKey, map: null };
  const [addedAt, setAddedAt] = useState<Map<string, number>>(new Map());

  useEffect(() => {
    const next = trackNewEntries(added.current.map, entries, Date.now());
    added.current.map = next;
    setAddedAt(next);
  }, [entries, docKey]);

  const anyFresh = [...addedAt.values()].some((t) => isJustAdded(t, Date.now()));
  const now = useNow(anyFresh);
  const ordered = [...entries].reverse(); // newest first

  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">Cross-Questions</h1>
      <p className="mt-1 text-sm text-muted">
        {entries.length} {entries.length === 1 ? "exchange" : "exchanges"} saved with save_revision_note, newest first.
      </p>
      <div className="mt-6 space-y-3">
        {ordered.map((e) => {
          const fresh = isJustAdded(addedAt.get(entryKey(e)), now);
          return (
            <article
              key={entryKey(e)}
              data-testid="qa-card"
              className={`rounded-lg border bg-surface p-4 transition-colors duration-700 ${
                fresh ? "border-live/60 bg-live/[0.04] ring-1 ring-live/30" : "border-line"
              }`}
            >
              <header className="mb-2 flex flex-wrap items-center gap-2 text-xs text-muted">
                <span className="rounded bg-subtle px-1.5 py-0.5 font-mono text-ink">{e.step_ref}</span>
                <time dateTime={e.timestamp}>{new Date(e.timestamp).toLocaleString()}</time>
                {fresh && (
                  <span
                    data-testid="just-added"
                    className="inline-flex items-center gap-1 rounded-full bg-live px-2 py-0.5 text-xs font-medium text-surface"
                  >
                    <Sparkles className="h-3 w-3" /> Just Added via MCP
                  </span>
                )}
              </header>
              <p className="text-sm font-medium">
                <Markdown content={e.question} inline />
              </p>
              <Markdown content={e.answer} className="mt-1.5 text-muted" />
            </article>
          );
        })}
      </div>
      {entries.length === 0 && <p className="mt-4 text-sm text-muted">No cross-questions yet.</p>}
    </div>
  );
}

// -- PDFs, images and download-only files --------------------------------------

function FileTitle({ path }: { path: string }) {
  return <h1 className="text-2xl font-semibold tracking-tight">{fileLabel(path)}</h1>;
}

function DownloadButton({ space, folder, path }: { space: Space; folder: string; path: string }) {
  const data = useData();
  const [error, setError] = useState<string | null>(null);
  return (
    <span className="inline-flex items-center gap-2">
      <button
        type="button"
        data-testid="file-download"
        className={buttonClass}
        onClick={() => {
          setError(null);
          data.download(space, folder, path).catch((e: unknown) => setError(String((e as Error).message ?? e)));
        }}
      >
        <Download className="h-4 w-4" /> Download
      </button>
      {error && <span className="text-sm text-danger">{error}</span>}
    </span>
  );
}

export function PdfView({ space, folder, path }: { space: Space; folder: string; path: string }) {
  const url = useAssetUrl(space, folder, path) ?? undefined;
  return (
    <div className="flex h-full flex-col">
      <div className="mb-3 flex items-center justify-between gap-3">
        <FileTitle path={path} />
        <div className="flex gap-2">
          <a href={url} target="_blank" rel="noreferrer" className={buttonClass}>
            <ExternalLink className="h-4 w-4" /> Open in new tab
          </a>
          <DownloadButton space={space} folder={folder} path={path} />
        </div>
      </div>
      <iframe
        title={fileLabel(path)}
        src={url}
        className="min-h-[70vh] w-full flex-1 rounded-lg border border-line bg-surface"
      />
    </div>
  );
}

export function ImageView({ space, folder, path }: { space: Space; folder: string; path: string }) {
  const url = useAssetUrl(space, folder, path);
  return (
    <div>
      <div className="mb-4 flex items-center justify-between gap-3">
        <FileTitle path={path} />
        <DownloadButton space={space} folder={folder} path={path} />
      </div>
      {url && (
        <img
          src={url}
          alt={fileLabel(path)}
          className="max-h-[75vh] max-w-full rounded-xl border border-line bg-white p-2 shadow-sm"
        />
      )}
    </div>
  );
}

/** HTML, audio, video and anything else the viewer won't render: offered as a download only. */
export function DownloadView({ space, folder, path }: { space: Space; folder: string; path: string }) {
  const name = path.split("/").pop() ?? path;
  const isHtml = /\.html?$/i.test(name);
  return (
    <div data-testid="download-view">
      <FileTitle path={path} />
      <div className="mt-6 flex items-start gap-4 rounded-xl border border-line bg-surface p-5 shadow-sm">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-subtle text-accent">
          <FileDown className="h-5 w-5" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate font-mono text-sm text-ink">{name}</p>
          <p className="mt-1 text-sm text-muted">
            {isHtml
              ? "Web pages aren't opened inside RepoRecall, so their scripts can't touch your vault. Download it and open it from your computer."
              : "This file type isn't previewed here. Download it to open it."}
          </p>
          <div className="mt-4">
            <DownloadButton space={space} folder={folder} path={path} />
          </div>
        </div>
      </div>
    </div>
  );
}

export const buttonClass =
  "inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-2.5 py-1.5 text-sm text-ink shadow-sm hover:border-accent hover:text-accent";
