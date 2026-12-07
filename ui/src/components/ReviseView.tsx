import { Timer } from "lucide-react";
import type { FolderNode } from "../api";
import { useData } from "../data/source";
import { useDoc } from "../hooks/useDoc";
import { DocContext } from "../lib/context";
import { selectionKey, type Selection } from "../lib/vault";
import { Markdown } from "./Markdown";
import { QAView } from "./views";

const KEY_QUESTIONS_PER_SECTION = 3;

/** What "5-Min Revise" opens for each space: the summary page plus the key Q&A file. */
export function revisePlan(space: string): { summary: string; qa: string } | null {
  if (space === "projects") return { summary: "00_cheatsheet.md", qa: "03_interview_qa.md" };
  if (space === "resume") return { summary: "project_recall_map.md", qa: "grill_questions.md" };
  return null;
}

interface ReviseViewProps {
  space: "projects" | "resume";
  folderNode: FolderNode;
  ticks: Record<string, number>;
  navigate: (sel: Selection) => void;
}

export function ReviseView({ space, folderNode, ticks, navigate }: ReviseViewProps) {
  const data = useData();
  const plan = revisePlan(space)!;
  const folder = folderNode.name;
  const summary = useDoc(space, folder, plan.summary, ticks[selectionKey(space, folder, plan.summary)] ?? 0);
  const qa = useDoc(space, folder, plan.qa, ticks[selectionKey(space, folder, plan.qa)] ?? 0);
  const ctx = {
    space,
    folder,
    path: plan.summary,
    meta: folderNode.meta,
    hasClone: data.codeSnippets && space === "projects",
    navigate,
  };

  return (
    <DocContext.Provider value={ctx}>
      <div className="mb-6 flex items-center gap-2 rounded-lg border border-accent/30 bg-accent/5 px-4 py-2.5 text-sm">
        <Timer className="h-4 w-4 text-accent" />
        <span>
          <strong className="font-semibold">5-Min Revise</strong> · {folder}: the summary first, then
          the top {KEY_QUESTIONS_PER_SECTION} questions per section. Answer each one before revealing it.
        </span>
      </div>
      {summary.doc ? (
        <Markdown content={summary.doc.content} />
      ) : (
        <p className="text-sm text-muted">{summary.error ?? "Loading…"}</p>
      )}
      <h2 className="mb-4 mt-10 border-t border-line pt-6 text-lg font-semibold">Key Q&amp;A</h2>
      {qa.doc?.qa && qa.doc.qa.length > 0 ? (
        <QAView sections={qa.doc.qa} recall limit={KEY_QUESTIONS_PER_SECTION} />
      ) : (
        <p className="text-sm text-muted">{qa.error ?? (qa.loading ? "Loading…" : "No questions yet.")}</p>
      )}
    </DocContext.Provider>
  );
}
