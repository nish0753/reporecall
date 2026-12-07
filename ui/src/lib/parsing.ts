// TypeScript port of src/reporecall/web/parsing.py, for cloud mode (the UI reads InsForge
// directly, so there is no Python API to parse for it). Keep the two in step:
// tests/fixtures/parsing/expected.json is produced by the Python parser and checked by
// both test suites.

import type { CodeRef, CrossQuestion, DocKind, QASection, Step, Workflow } from "../api";

const H1_RE = /^#\s+(.+?)\s*$/m;
const STEP_RE = /^##\s+Step\s+(\d+)\s*[:.\-–—]\s*(.+?)\s*$/gm;
const CODE_LINE_RE = /^\s*\*\*Code:?\*\*:?\s*(.*)$/;
const CODE_REF_RE = /`([^`\s]+?):(\d+)(?:\s*-\s*(\d+))?`/g;
const H2_RE = /^##\s+(.+?)\s*$/gm;
const QA_Q_RE = /^###\s+Q[:.]\s*(.+?)\s*$/gm;
const CQ_HEAD_RE = /^##\s+\[([^\]]+)\]\s*(.*?)\s*$/gm;
const CQ_Q_RE = /\*\*Q:\*\*\s*([\s\S]*?)\s*(?=\*\*A:\*\*|$(?![\s\S]))/;
const CQ_A_RE = /\*\*A:\*\*\s*([\s\S]*)/;
const TRAILING_RULE_RE = /\n-{3,}\s*$(?![\s\S])/;
// Python's str.splitlines() boundaries.
const LINE_BREAK_RE = /\r\n|[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]/;

export interface ParsedFields {
  kind: DocKind;
  workflow?: Workflow;
  qa?: QASection[];
  entries?: CrossQuestion[];
}

export function docKind(path: string): DocKind {
  if (path.startsWith("02_workflows/") && path.endsWith(".md")) return "workflow";
  if (path === "03_interview_qa.md" || path === "grill_questions.md") return "interview_qa";
  if (path === "04_cross_questions.md") return "cross_questions";
  if (path === "manifest.json") return "manifest";
  return "markdown";
}

/** Python's str.strip() (whitespace at both ends). */
const strip = (s: string): string => s.trim();

function matchAll(re: RegExp, text: string): RegExpExecArray[] {
  return [...text.matchAll(re)] as RegExpExecArray[];
}

/** Pair each heading match with the text up to the next heading. */
function blocks(text: string, matches: RegExpExecArray[]): [RegExpExecArray, string][] {
  return matches.map((m, i) => {
    const end = i + 1 < matches.length ? matches[i + 1].index : text.length;
    return [m, text.slice(m.index + m[0].length, end)];
  });
}

export function parseCodeRefs(text: string): CodeRef[] {
  return matchAll(CODE_REF_RE, text).map((m) => {
    const start = Number(m[2]);
    const end = m[3] ? Number(m[3]) : start;
    return { path: m[1], start, end: Math.max(start, end), raw: m[0].slice(1, -1) };
  });
}

export function parseWorkflow(text: string): Workflow {
  const h1 = H1_RE.exec(text);
  let title = "";
  if (h1) {
    const raw = h1[1];
    title = strip(raw.startsWith("Workflow:") ? raw.slice("Workflow:".length) : raw);
  }
  const stepMatches = matchAll(STEP_RE, text);
  const headEnd = stepMatches.length ? stepMatches[0].index : text.length;
  const summary = strip(text.slice(h1 ? h1.index + h1[0].length : 0, headEnd));

  const steps: Step[] = blocks(text, stepMatches).map(([m, block]) => {
    const codeRefs: CodeRef[] = [];
    const bodyLines: string[] = [];
    const lines = strip(block) ? strip(block).split(LINE_BREAK_RE) : [];
    for (const line of lines) {
      const code = CODE_LINE_RE.exec(line);
      if (code) codeRefs.push(...parseCodeRefs(code[1]));
      else bodyLines.push(line);
    }
    return {
      number: Number(m[1]),
      title: m[2],
      body: strip(bodyLines.join("\n")),
      code_refs: codeRefs,
    };
  });
  return { title, summary, steps };
}

export function parseInterviewQA(text: string): QASection[] {
  const h2s = matchAll(H2_RE, text);
  // No `## Section` headings: treat the whole document as one section.
  const sectionBlocks: [RegExpExecArray | null, string][] = h2s.length
    ? blocks(text, h2s)
    : [[null, text]];
  const sections: QASection[] = [];
  for (const [m, block] of sectionBlocks) {
    const items = blocks(block, matchAll(QA_Q_RE, block)).map(([q, answer]) => ({
      question: q[1],
      answer: strip(answer.replace(TRAILING_RULE_RE, "")),
    }));
    if (items.length) sections.push({ title: m ? m[1] : "Questions", items });
  }
  return sections;
}

export function parseCrossQuestions(text: string): CrossQuestion[] {
  return blocks(text, matchAll(CQ_HEAD_RE, text)).map(([m, block]) => {
    const body = strip(strip(block).replace(TRAILING_RULE_RE, ""));
    const q = CQ_Q_RE.exec(body);
    const a = CQ_A_RE.exec(body);
    return {
      timestamp: strip(m[1]),
      step_ref: m[2],
      question: q ? strip(q[1]) : "",
      answer: a ? strip(a[1].replace(TRAILING_RULE_RE, "")) : body,
    };
  });
}

/** Mirror of parsing.parse_document: the kind plus its structured field. */
export function parseDocument(path: string, content: string): ParsedFields {
  const kind = docKind(path);
  if (kind === "workflow") return { kind, workflow: parseWorkflow(content) };
  if (kind === "interview_qa") return { kind, qa: parseInterviewQA(content) };
  if (kind === "cross_questions") return { kind, entries: parseCrossQuestions(content) };
  return { kind };
}

export interface RevisionRow {
  created_at: string;
  step_ref: string;
  question: string;
  answer: string;
}

/** `2026-12-07T10:00:00.000+00:00` (Postgres) → `2026-12-07T10:00:00Z`, like storage/revision.py. */
export function isoZ(value: string): string {
  return new Date(value).toISOString().replace(/\.\d{3}Z$/, "Z");
}

/** Mirror of storage/revision.py render_cross_questions: rows → 04_cross_questions.md. */
export function renderCrossQuestions(folder: string, rows: RevisionRow[]): string {
  const entries = rows.map(
    (r) => `## [${isoZ(r.created_at)}] ${r.step_ref}\n\n**Q:** ${r.question}\n\n**A:** ${r.answer}\n\n---\n\n`,
  );
  return `# Cross-Questions: ${folder}\n\n${entries.join("")}`;
}
