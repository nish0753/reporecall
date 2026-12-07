// Typed client for the viewer API (src/reporecall/web_server.py).

export type Space = "projects" | "resume" | "handbooks" | "notes";
export const SPACES: Space[] = ["projects", "resume", "handbooks", "notes"];

export interface ProjectMeta {
  repo_url: string | null;
  branch: string | null;
  last_commit_sha: string | null;
  updated_at: string | null;
}

export interface FolderNode {
  name: string;
  files: string[];
  meta: ProjectMeta | null;
}

export interface SpaceNode {
  space: Space;
  flat: boolean;
  folders: FolderNode[];
  files: string[];
}

export interface Tree {
  spaces: SpaceNode[];
}

export interface CodeRef {
  path: string;
  start: number;
  end: number;
  raw: string;
}

export interface Step {
  number: number;
  title: string;
  body: string;
  code_refs: CodeRef[];
}

export interface Workflow {
  title: string;
  summary: string;
  steps: Step[];
}

export interface QASection {
  title: string;
  items: { question: string; answer: string }[];
}

export interface CrossQuestion {
  timestamp: string;
  step_ref: string;
  question: string;
  answer: string;
}

export type DocKind = "workflow" | "interview_qa" | "cross_questions" | "manifest" | "markdown";

export interface Doc {
  space: Space;
  folder: string;
  path: string;
  kind: DocKind;
  content: string;
  workflow?: Workflow;
  qa?: QASection[];
  entries?: CrossQuestion[];
}

export interface CodeSnippet {
  repo: string;
  path: string;
  start: number;
  end: number;
  total: number;
  lines: string[];
}

export interface VaultEvent {
  event: "ready" | "file_updated" | "file_deleted";
  space?: Space;
  folder?: string;
  filename?: string;
  timestamp?: string;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url, { headers: { Accept: "application/json" } });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export function fetchTree(): Promise<Tree> {
  return getJson<Tree>("/api/vault/tree");
}

export function fetchDoc(space: Space, folder: string, path: string): Promise<Doc> {
  const q = new URLSearchParams({ space, folder, path, parse: "true" });
  return getJson<Doc>(`/api/vault/file?${q}`);
}

export function fetchCode(repo: string, path: string, start: number, end: number) {
  const q = new URLSearchParams({ repo, path, start: String(start), end: String(end) });
  return getJson<CodeSnippet>(`/api/vault/code?${q}`);
}
