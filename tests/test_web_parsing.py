from __future__ import annotations

from reporecall.web.parsing import (
    doc_kind,
    parse_code_refs,
    parse_cross_questions,
    parse_interview_qa,
    parse_workflow,
)

WORKFLOW = """\
# Workflow: Fetch User

Handles GET /users/{user_id} and returns the stored user.

## Step 1: Route handler
FastAPI dispatches to `get_user`.
**Code:** `app/main.py:8`

## Step 2: Lookup
The service reads from its in-memory dict.

- falls back to `{}`
**Code:** `app/service.py:5-6`, `app/service.py:12 - 13`

## Step 3: No code line
Just prose.
"""


def test_parse_workflow_steps_and_refs() -> None:
    wf = parse_workflow(WORKFLOW)
    assert wf.title == "Fetch User"
    assert wf.summary == "Handles GET /users/{user_id} and returns the stored user."
    assert [(s.number, s.title) for s in wf.steps] == [
        (1, "Route handler"),
        (2, "Lookup"),
        (3, "No code line"),
    ]
    step2 = wf.steps[1]
    assert step2.body == "The service reads from its in-memory dict.\n\n- falls back to `{}`"
    assert [(r.path, r.start, r.end) for r in step2.code_refs] == [
        ("app/service.py", 5, 6),
        ("app/service.py", 12, 13),
    ]
    assert wf.steps[0].code_refs[0].raw == "app/main.py:8"
    assert wf.steps[2].code_refs == []


def test_code_refs_ignore_non_refs() -> None:
    assert parse_code_refs("`not a ref` `x.py:` `a/b.ts:7`")[0].path == "a/b.ts"
    assert len(parse_code_refs("`not a ref` `x.py:` `a/b.ts:7`")) == 1


def test_parse_interview_qa() -> None:
    text = """\
# demo: Interview Q&A

## Architecture
### Q: Why FastAPI?
Async and typed.

### Q: Why a vault?
Revision without an LLM.
---

## Failure Modes
### Q: GitHub is down?
Re-sync later; the clone cache still serves slices.
"""
    sections = parse_interview_qa(text)
    assert [s.title for s in sections] == ["Architecture", "Failure Modes"]
    assert [i.question for i in sections[0].items] == ["Why FastAPI?", "Why a vault?"]
    assert sections[0].items[1].answer == "Revision without an LLM."
    assert sections[1].items[0].answer.startswith("Re-sync later")


def test_parse_cross_questions_matches_save_revision_note_format() -> None:
    text = """\
# Cross-Questions: demo

## [2026-12-07T13:24:19Z] fetch-user#Step 2

**Q:** Why an in-memory dict?

**A:** Demo only; swap for Postgres.
Multi-line answers are kept.

---

## [2026-12-07T13:25:00Z] General

**Q:** What if the user is missing?

**A:** Returns {} (app/service.py:13).

---

"""
    entries = parse_cross_questions(text)
    assert [(e.timestamp, e.step_ref) for e in entries] == [
        ("2026-12-07T13:24:19Z", "fetch-user#Step 2"),
        ("2026-12-07T13:25:00Z", "General"),
    ]
    assert entries[0].answer == "Demo only; swap for Postgres.\nMulti-line answers are kept."
    assert entries[1].question == "What if the user is missing?"


def test_doc_kind() -> None:
    assert doc_kind("02_workflows/login.md") == "workflow"
    assert doc_kind("03_interview_qa.md") == "interview_qa"
    assert doc_kind("grill_questions.md") == "interview_qa"
    assert doc_kind("04_cross_questions.md") == "cross_questions"
    assert doc_kind("manifest.json") == "manifest"
    assert doc_kind("00_cheatsheet.md") == "markdown"
