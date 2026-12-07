"""Parse vault Markdown into structures for the viewer.

The formats come from prompts/vault_contract.md:
- workflows: `## Step N: <Title>` blocks, each with a `**Code:** \\`path:line\\`` line
- interview Q&A: `## <Section>` then `### Q: <question>` then the answer
- cross-questions: `## [<UTC ISO>] <step_ref>` then `**Q:** …` and `**A:** …`

Parsers are forgiving: if the client strays from the format, the result is empty or
partial and the UI falls back to plain Markdown.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel

DocKind = Literal["workflow", "interview_qa", "cross_questions", "manifest", "markdown"]

_H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.M)
_STEP_RE = re.compile(r"^##\s+Step\s+(\d+)\s*[:.\-–—]\s*(.+?)\s*$", re.M)
_CODE_LINE_RE = re.compile(r"^\s*\*\*Code:?\*\*:?\s*(.*)$", re.M)
_CODE_REF_RE = re.compile(r"`([^`\s]+?):(\d+)(?:\s*-\s*(\d+))?`")
_H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.M)
_QA_Q_RE = re.compile(r"^###\s+Q[:.]\s*(.+?)\s*$", re.M)
_CQ_HEAD_RE = re.compile(r"^##\s+\[([^\]]+)\]\s*(.*?)\s*$", re.M)
_CQ_Q_RE = re.compile(r"\*\*Q:\*\*\s*(.*?)\s*(?=\*\*A:\*\*|\Z)", re.S)
_CQ_A_RE = re.compile(r"\*\*A:\*\*\s*(.*)", re.S)
_TRAILING_RULE_RE = re.compile(r"\n-{3,}\s*$")


class CodeRef(BaseModel):
    path: str
    start: int
    end: int
    raw: str


class Step(BaseModel):
    number: int
    title: str
    body: str
    code_refs: list[CodeRef]


class Workflow(BaseModel):
    title: str
    summary: str
    steps: list[Step]


class QAItem(BaseModel):
    question: str
    answer: str


class QASection(BaseModel):
    title: str
    items: list[QAItem]


class CrossQuestion(BaseModel):
    timestamp: str
    step_ref: str
    question: str
    answer: str


def doc_kind(path: str) -> DocKind:
    if path.startswith("02_workflows/") and path.endswith(".md"):
        return "workflow"
    if path == "03_interview_qa.md" or path == "grill_questions.md":
        return "interview_qa"
    if path == "04_cross_questions.md":
        return "cross_questions"
    if path == "manifest.json":
        return "manifest"
    return "markdown"


def _blocks(text: str, matches: list[re.Match[str]]) -> list[tuple[re.Match[str], str]]:
    """Pair each heading match with the text up to the next heading."""
    out = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append((m, text[m.end() : end]))
    return out


def parse_code_refs(text: str) -> list[CodeRef]:
    refs = []
    for m in _CODE_REF_RE.finditer(text):
        start = int(m.group(2))
        end = int(m.group(3)) if m.group(3) else start
        refs.append(
            CodeRef(path=m.group(1), start=start, end=max(start, end), raw=m.group(0)[1:-1])
        )
    return refs


def parse_workflow(text: str) -> Workflow:
    h1 = _H1_RE.search(text)
    title = h1.group(1).removeprefix("Workflow:").strip() if h1 else ""
    steps_matches = list(_STEP_RE.finditer(text))
    head_end = steps_matches[0].start() if steps_matches else len(text)
    summary = text[h1.end() if h1 else 0 : head_end].strip()

    steps = []
    for m, block in _blocks(text, steps_matches):
        code_refs: list[CodeRef] = []
        body_lines = []
        for line in block.strip().splitlines():
            code = _CODE_LINE_RE.match(line)
            if code:
                code_refs.extend(parse_code_refs(code.group(1)))
            else:
                body_lines.append(line)
        steps.append(
            Step(
                number=int(m.group(1)),
                title=m.group(2),
                body="\n".join(body_lines).strip(),
                code_refs=code_refs,
            )
        )
    return Workflow(title=title, summary=summary, steps=steps)


def parse_interview_qa(text: str) -> list[QASection]:
    sections = []
    h2s = list(_H2_RE.finditer(text))
    # No `## Section` headings: treat the whole document as one section.
    h2s_blocks: list[tuple[re.Match[str] | None, str]] = (
        list(_blocks(text, h2s)) if h2s else [(None, text)]
    )
    for m, block in h2s_blocks:
        items = [
            QAItem(question=q.group(1), answer=_TRAILING_RULE_RE.sub("", answer).strip())
            for q, answer in _blocks(block, list(_QA_Q_RE.finditer(block)))
        ]
        if items:
            sections.append(QASection(title=m.group(1) if m else "Questions", items=items))
    return sections


def parse_cross_questions(text: str) -> list[CrossQuestion]:
    entries = []
    for m, block in _blocks(text, list(_CQ_HEAD_RE.finditer(text))):
        body = _TRAILING_RULE_RE.sub("", block.strip()).strip()
        q = _CQ_Q_RE.search(body)
        a = _CQ_A_RE.search(body)
        entries.append(
            CrossQuestion(
                timestamp=m.group(1).strip(),
                step_ref=m.group(2),
                question=q.group(1).strip() if q else "",
                answer=_TRAILING_RULE_RE.sub("", a.group(1)).strip() if a else body,
            )
        )
    return entries


def parse_document(path: str, content: str) -> dict[str, Any]:
    """`kind` plus the structured field for it (workflow, qa or entries), JSON-ready.

    `ui/src/lib/parsing.ts` mirrors this; tests/fixtures/parsing keeps them equal.
    """
    kind = doc_kind(path)
    out: dict[str, Any] = {"kind": kind}
    if kind == "workflow":
        out["workflow"] = parse_workflow(content).model_dump()
    elif kind == "interview_qa":
        out["qa"] = [s.model_dump() for s in parse_interview_qa(content)]
    elif kind == "cross_questions":
        out["entries"] = [e.model_dump() for e in parse_cross_questions(content)]
    return out
