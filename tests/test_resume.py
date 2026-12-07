"""ingest_resume (PDF + text) and handbook/notes support in save_document."""

from __future__ import annotations

from pathlib import Path

import pytest

from reporecall import knowledge, vault
from reporecall.harness.resume import ResumeError
from reporecall.storage.local import LocalStorageBackend
from reporecall.storage.paths import InvalidPathError
from tests.helpers import make_pdf

RESUME_LINES = [
    "Jane Doe - Backend Engineer",
    "Built RepoRecall (Python, FastAPI) serving 1,200 users",
    "Cut p95 latency by 38% with Redis caching",
]


def test_pdf_resume_is_extracted_and_copied(storage: LocalStorageBackend, tmp_path: Path) -> None:
    pdf_path = tmp_path / "Jane Doe CV.pdf"
    pdf_path.write_bytes(make_pdf(RESUME_LINES))
    storage.save_manifest("sample-app", {"repo_url": "https://github.com/jane/sample-app"})

    out = knowledge.ingest_resume(storage, "jane-doe", str(pdf_path))

    for line in RESUME_LINES:
        assert line in out  # numbers preserved exactly
    assert storage.read_binary("resume", "jane-doe", "resume.pdf") == pdf_path.read_bytes()
    assert 'save_document(space="resume", folder="jane-doe"' in out
    assert "`sample-app` (https://github.com/jane/sample-app)" in out
    for filename in ("resume_parsed.md", "project_recall_map.md", "grill_questions.md"):
        assert filename in out
    assert "{name}" not in out and "{existing_projects}" not in out


def test_text_resume(storage: LocalStorageBackend) -> None:
    out = knowledge.ingest_resume(storage, "jane-doe", "\n".join(RESUME_LINES))
    assert "Provided as text." in out and RESUME_LINES[2] in out
    assert "(none yet)" in out
    assert storage.list_files("resume", "jane-doe") == []  # nothing to copy for text


def test_contract_requires_consent_before_saving(storage: LocalStorageBackend) -> None:
    out = knowledge.ingest_resume(storage, "jane-doe", "\n".join(RESUME_LINES))
    consent = out.index("## Consent (mandatory)")
    assert consent < out.index("## Files to write")
    assert "Save these revision notes to your RepoRecall vault" in out
    assert "`resume/jane-doe`?" in out[consent:]
    assert "If the user declines" in out and "Save our practice Q&A too?" in out


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda d: "relative/cv.pdf", "absolute path"),
        (lambda d: str(d / "missing.pdf"), "No PDF found"),
        (lambda d: (d / "fake.pdf").write_text("hello") and str(d / "fake.pdf"), "not a PDF"),
        (
            lambda d: (d / "blank.pdf").write_bytes(make_pdf([])) and str(d / "blank.pdf"),
            "no extractable text",
        ),
    ],
)
def test_bad_pdf_inputs(storage: LocalStorageBackend, tmp_path: Path, make, match: str) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ResumeError, match=match):
        knowledge.ingest_resume(storage, "jane-doe", make(tmp_path))


def test_resume_name_is_validated(storage: LocalStorageBackend) -> None:
    with pytest.raises(InvalidPathError):
        knowledge.ingest_resume(storage, "../escape", "text")


def test_handbook_chapters(storage: LocalStorageBackend) -> None:
    for chapter in ("00_overview.md", "01_consistent-hashing.md", "02_replication.md"):
        vault.save_document(storage, "handbooks", "system-design", chapter, f"# {chapter}\n")
    assert storage.list_files("handbooks", "system-design") == [
        "00_overview.md",
        "01_consistent-hashing.md",
        "02_replication.md",
    ]


@pytest.mark.parametrize("filename", ["2026-12-07_caching.md", "2026-02-28_cap-theorem-2.md"])
def test_note_filenames_accepted(storage: LocalStorageBackend, filename: str) -> None:
    vault.save_document(storage, "notes", "", filename, "# Note\n")
    assert storage.list_files("notes", "") == [filename]


@pytest.mark.parametrize(
    "filename",
    [
        "caching.md",
        "2026-13-01_caching.md",
        "2026-02-30_x.md",
        "2026-12-07_Caching.md",
        "2026-12-07-caching.md",
        "2026-12-07_.md",
    ],
)
def test_note_filenames_rejected(storage: LocalStorageBackend, filename: str) -> None:
    with pytest.raises(InvalidPathError, match="YYYY-MM-DD_lowercase-slug.md"):
        vault.save_document(storage, "notes", "", filename, "# Note\n")
