import { ChevronRight, FileText, GitBranch, Loader2 } from "lucide-react";
import type { FolderNode, ProjectMeta } from "../api";
import { useData } from "../data/source";
import { useDoc } from "../hooks/useDoc";
import { DocContext } from "../lib/context";
import {
  fileKind,
  fileLabel,
  RESUME_PDF,
  relativeTime,
  selectionKey,
  shortSha,
  type Selection,
} from "../lib/vault";
import { Markdown } from "./Markdown";
import {
  buttonClass,
  CrossQuestionsView,
  DownloadView,
  ImageView,
  PdfView,
  QAView,
  WorkflowView,
} from "./views";

interface DocPaneProps {
  selection: Selection;
  folderNode: FolderNode | null;
  tick: number;
  navigate: (sel: Selection) => void;
}

export function DocPane({ selection, folderNode, tick, navigate }: DocPaneProps) {
  const { space, folder, path } = selection;
  const meta = space === "projects" ? (folderNode?.meta ?? null) : null;
  const data = useData();
  const ctx = { space, folder, path, meta, hasClone: data.codeSnippets && space === "projects", navigate };

  return (
    <DocContext.Provider value={ctx}>
      <DocHeader selection={selection} meta={meta} folderNode={folderNode} navigate={navigate} />
      <FileBody selection={selection} tick={tick} />
    </DocContext.Provider>
  );
}

function FileBody({ selection, tick }: { selection: Selection; tick: number }) {
  const { space, folder, path } = selection;
  switch (fileKind(path)) {
    case "pdf":
      return <PdfView space={space} folder={folder} path={path} />;
    case "image":
      return <ImageView space={space} folder={folder} path={path} />;
    case "download":
      return <DownloadView space={space} folder={folder} path={path} />;
    default:
      return <DocBody selection={selection} tick={tick} />;
  }
}

function DocBody({ selection, tick }: { selection: Selection; tick: number }) {
  const { space, folder, path } = selection;
  const { doc, error, loading } = useDoc(space, folder, path, tick);

  if (error) {
    return <p className="rounded-lg border border-danger/30 bg-danger/5 p-4 text-sm text-danger">{error}</p>;
  }
  if (!doc) {
    return loading ? (
      <p className="flex items-center gap-2 text-sm text-muted">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading…
      </p>
    ) : null;
  }
  if (doc.kind === "workflow" && doc.workflow && doc.workflow.steps.length > 0) {
    return <WorkflowView workflow={doc.workflow} />;
  }
  if (doc.kind === "cross_questions" && doc.entries) {
    return <CrossQuestionsView entries={doc.entries} docKey={selectionKey(space, folder, path)} />;
  }
  if (doc.kind === "interview_qa" && doc.qa && doc.qa.length > 0) {
    const title = /^#\s+(.+)$/m.exec(doc.content)?.[1] ?? fileLabel(path);
    return (
      <div>
        <h1 className="mb-6 text-2xl font-semibold tracking-tight">{title}</h1>
        <QAView sections={doc.qa} />
      </div>
    );
  }
  if (fileKind(path) === "text") {
    return (
      <div>
        <h1 className="mb-4 text-2xl font-semibold tracking-tight">{fileLabel(path)}</h1>
        <pre className="overflow-auto rounded-xl border border-line bg-surface p-4 font-mono text-[13px] leading-relaxed">
          {doc.content}
        </pre>
      </div>
    );
  }
  if (doc.kind === "manifest") {
    return (
      <pre className="overflow-auto rounded-lg border border-line bg-surface p-4 font-mono text-xs">{doc.content}</pre>
    );
  }
  return <Markdown content={doc.content} />;
}

function DocHeader({
  selection,
  meta,
  folderNode,
  navigate,
}: {
  selection: Selection;
  meta: ProjectMeta | null;
  folderNode: FolderNode | null;
  navigate: (sel: Selection) => void;
}) {
  const { space, folder, path } = selection;
  const hasPdf = space === "resume" && folderNode?.files.includes(RESUME_PDF) && path !== RESUME_PDF;
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-line pb-3">
      <nav className="flex min-w-0 flex-wrap items-center gap-1 text-sm text-muted" aria-label="Breadcrumb">
        <span className="capitalize">{space}</span>
        {folder && (
          <>
            <ChevronRight className="h-3.5 w-3.5 shrink-0 opacity-60" />
            <span className="max-w-[40vw] truncate text-ink/80 sm:max-w-none">{folder}</span>
          </>
        )}
        <ChevronRight className="h-3.5 w-3.5 shrink-0 opacity-60" />
        <span className="min-w-0 truncate font-medium text-ink">{fileLabel(path)}</span>
      </nav>
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
        {meta?.repo_url && (
          <a href={meta.repo_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-accent">
            <GitBranch className="h-3.5 w-3.5" />
            {meta.branch && meta.last_commit_sha ? (
              <>
                {meta.branch} @ <span className="font-mono">{shortSha(meta.last_commit_sha)}</span>
              </>
            ) : (
              "GitHub"
            )}
          </a>
        )}
        {meta?.updated_at && <span>synced {relativeTime(meta.updated_at)}</span>}
        {hasPdf && (
          <button
            type="button"
            data-testid="resume-pdf-button"
            onClick={() => navigate({ space, folder, path: RESUME_PDF })}
            className={buttonClass}
          >
            <FileText className="h-4 w-4" /> Resume PDF
          </button>
        )}
      </div>
    </div>
  );
}
