// Pure helpers: selections, URLs, labels and "just added" tracking. Unit-tested in vault.test.ts.
import { SPACES, type CodeRef, type CrossQuestion, type ProjectMeta, type Space } from "../api";

export interface Selection {
  space: Space;
  folder: string; // "" for the flat notes space
  path: string;
}

export const FLAT_FOLDER_TOKEN = "_";
export const RESUME_PDF = "resume.pdf";
export const JUST_ADDED_MS = 30_000;

export function selectionKey(space: string, folder: string, path: string): string {
  return `${space}/${folder || FLAT_FOLDER_TOKEN}/${path}`;
}

// -- URL hash routing: #/<space>/<folder or _>/<path> ----------------------

export function toHash(sel: Selection | null): string {
  if (!sel) return "";
  const parts = [sel.space, sel.folder || FLAT_FOLDER_TOKEN, ...sel.path.split("/")];
  return "#/" + parts.map(encodeURIComponent).join("/");
}

export function fromHash(hash: string): Selection | null {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts.length < 3) return null;
  const [space, folder, ...rest] = parts;
  if (!["projects", "resume", "handbooks", "notes"].includes(space)) return null;
  return {
    space: space as Space,
    folder: folder === FLAT_FOLDER_TOKEN ? "" : folder,
    path: rest.join("/"),
  };
}

// -- assets and relative links ---------------------------------------------

export function assetUrl(space: Space, folder: string, path: string, download = false): string {
  const segs = [space, folder || FLAT_FOLDER_TOKEN, ...path.split("/")].map(encodeURIComponent);
  return `/api/vault/assets/${segs.join("/")}${download ? "?download=true" : ""}`;
}

/** Resolve `src` relative to the document's directory; null if it is external or escapes. */
export function resolveRelative(docPath: string, src: string): string | null {
  if (/^([a-z]+:)?\/\//i.test(src) || src.startsWith("/") || src.startsWith("data:")) return null;
  const parts = docPath.split("/").slice(0, -1);
  for (const seg of src.split("#")[0].split("?")[0].split("/")) {
    if (seg === "" || seg === ".") continue;
    if (seg === "..") {
      if (parts.length === 0) return null;
      parts.pop();
    } else parts.push(seg);
  }
  return parts.join("/");
}

export function githubUrl(meta: ProjectMeta | null | undefined, ref: CodeRef): string | null {
  if (!meta?.repo_url || !meta.last_commit_sha) return null;
  const lines = ref.end > ref.start ? `#L${ref.start}-L${ref.end}` : `#L${ref.start}`;
  return `${meta.repo_url}/blob/${meta.last_commit_sha}/${ref.path}${lines}`;
}

export const CODE_REF_RE = /^([^\s`]+?):(\d+)(?:\s*-\s*(\d+))?$/;

export function parseCodeRef(text: string): CodeRef | null {
  const m = CODE_REF_RE.exec(text.trim());
  if (!m || !m[1].includes(".")) return null; // require a file extension: avoids "host:8080"
  const start = Number(m[2]);
  const end = m[3] ? Math.max(start, Number(m[3])) : start;
  return { path: m[1], start, end, raw: text.trim() };
}

// -- Markdown pre-processing -------------------------------------------------

const DUNDER_RE = /(^|[^\w\\])__([A-Za-z0-9]\w*?)__(?!\w)/g;

/**
 * Keep Python dunders (`__init__`, `__html__`) literal outside code: Markdown would render
 * `__x__` as bold, which garbles code-centric notes. `**bold**` is unaffected.
 */
export function protectDunders(markdown: string): string {
  // Split out fenced blocks and inline code spans; only touch the prose in between.
  return markdown
    .split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/g)
    .map((part, i) => (i % 2 === 1 ? part : part.replace(DUNDER_RE, "$1\\_\\_$2\\_\\_")))
    .join("");
}

// -- labels ------------------------------------------------------------------

const KNOWN_LABELS: Record<string, string> = {
  "00_cheatsheet.md": "Cheatsheet",
  "01_architecture.md": "Architecture",
  "03_interview_qa.md": "Interview Q&A",
  "04_cross_questions.md": "Cross-Questions",
  "manifest.json": "Manifest",
  "resume_parsed.md": "Parsed Resume",
  "project_recall_map.md": "Project Recall Map",
  "grill_questions.md": "Grill Questions",
  [RESUME_PDF]: "Resume PDF",
};

function humanize(slug: string): string {
  const words = slug.replace(/[-_]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** " · PDF" for files that aren't Markdown, so attachments show what they are. */
function typeSuffix(ext: string): string {
  return ext === "md" ? "" : ` · ${ext.toUpperCase()}`;
}

export function fileLabel(path: string): string {
  if (KNOWN_LABELS[path]) return KNOWN_LABELS[path];
  const name = path.split("/").pop()!;
  const m = /^(.+)\.([a-z0-9]+)$/i.exec(name);
  const base = m ? m[1] : name;
  const suffix = m ? typeSuffix(m[2].toLowerCase()) : "";
  const dated = /^\d{4}-\d{2}-\d{2}_(.+)$/.exec(base);
  if (dated) return humanize(dated[1]) + suffix;
  const numbered = /^(\d+)[_-](.+)$/.exec(base);
  if (numbered) return `${numbered[1]} · ${humanize(numbered[2])}${suffix}`;
  return humanize(base) + suffix;
}

export interface NoteName {
  date: string | null;
  title: string;
}

export function noteName(filename: string): NoteName {
  const m = /^(\d{4}-\d{2}-\d{2})_(.+)\.([a-z0-9]+)$/.exec(filename);
  return m
    ? { date: m[1], title: humanize(m[2]) + typeSuffix(m[3]) }
    : { date: null, title: fileLabel(filename) };
}

// -- how a file is shown -------------------------------------------------------

/**
 * document: parsed and rendered (Markdown, manifest). text: shown verbatim. pdf / image: shown
 * inline from the asset URL. download: never rendered (HTML, audio, video...), only offered as
 * a download, so stored markup can't run on the viewer's origin.
 */
export type FileKind = "document" | "text" | "pdf" | "image" | "download";

export function fileKind(path: string): FileKind {
  const ext = /\.([a-z0-9]+)$/i.exec(path)?.[1]?.toLowerCase() ?? "";
  if (ext === "md" || ext === "json") return "document";
  if (ext === "txt" || ext === "csv") return "text";
  if (ext === "pdf") return "pdf";
  if (["png", "jpg", "jpeg", "gif", "webp", "svg"].includes(ext)) return "image";
  return "download";
}

/** Files shown in the sidebar for a folder: diagrams render inline, so they're hidden. */
export function visibleFiles(files: string[]): string[] {
  return files.filter((f) => !f.startsWith("diagrams/") && f !== "manifest.json");
}

const RESUME_ORDER = ["resume_parsed.md", "project_recall_map.md", "grill_questions.md"];

/** Sidebar order: resume files in reading order with the PDF last; others keep name order. */
export function orderFiles(space: string, files: string[]): string[] {
  if (space !== "resume") return files;
  const rank = (f: string) => {
    if (f === RESUME_PDF) return RESUME_ORDER.length + 1;
    const i = RESUME_ORDER.indexOf(f);
    return i === -1 ? RESUME_ORDER.length : i;
  };
  return [...files].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}

export function shortSha(sha: string | null | undefined): string {
  return sha ? sha.slice(0, 7) : "";
}

// -- "Just Added via MCP" tracking ------------------------------------------

export function entryKey(e: CrossQuestion): string {
  return `${e.timestamp}\u0000${e.question}`;
}

/**
 * Returns the updated added-at map for cross-question entries.
 * First load: everything is "known" (no badge) unless its own timestamp is under 30 s old.
 * Later loads (after an SSE event): entries not seen before are stamped with `now`.
 */
export function trackNewEntries(
  previous: Map<string, number> | null,
  entries: CrossQuestion[],
  now: number,
): Map<string, number> {
  const next = new Map<string, number>();
  for (const e of entries) {
    const key = entryKey(e);
    if (previous?.has(key)) {
      next.set(key, previous.get(key)!);
    } else if (previous) {
      next.set(key, now);
    } else {
      const written = Date.parse(e.timestamp);
      next.set(key, Number.isFinite(written) && now - written < JUST_ADDED_MS ? written : 0);
    }
  }
  return next;
}

export function isJustAdded(addedAt: number | undefined, now: number): boolean {
  return addedAt !== undefined && addedAt > 0 && now - addedAt < JUST_ADDED_MS;
}

export function relativeTime(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "";
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return "";
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

/**
 * Where a cloud bucket object sits in the tree: keys are `<user>/<space>/<folder or _>/<path>`
 * (storage/cloud.py). Null for anything that isn't this user's or doesn't parse.
 */
export function objectCoords(
  key: string,
  userId: string,
): { space: Space; folder: string; path: string } | null {
  const parts = key.split("/");
  if (parts.length < 4 || parts[0] !== userId) return null;
  const space = SPACES.find((sp) => sp === parts[1]);
  if (!space) return null;
  const folder = parts[2] === FLAT_FOLDER_TOKEN ? "" : parts[2];
  const path = parts.slice(3).join("/");
  if (!path || parts.slice(3).some((seg) => !seg || seg === "." || seg === "..")) return null;
  return { space, folder, path };
}
