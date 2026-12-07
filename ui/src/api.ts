// Vault data types, shared by the local API (web_server.py) and the cloud source (InsForge).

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
  event: "ready" | "file_updated" | "file_deleted" | "tree_changed";
  space?: Space;
  folder?: string;
  filename?: string;
  timestamp?: string;
}

/** How to launch the local stdio MCP server (GET /api/connect). */
export interface McpLaunch {
  command: string;
  args: string[];
  env: Record<string, string>;
  mmdc_found: boolean;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
