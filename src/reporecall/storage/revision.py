"""The cross-question log format, shared by every StorageBackend.

Local vaults append these entries to `04_cross_questions.md`. The Supabase backend
stores one `revision_notes` row per entry and renders the same document on read, so
`read_vault`, the viewer parsers and the UI see identical Markdown everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

CROSS_QUESTIONS_FILE = "04_cross_questions.md"


@dataclass(frozen=True)
class RevisionNote:
    timestamp: str  # UTC ISO-8601 with Z, seconds precision
    step_ref: str
    question: str
    answer: str


def cross_questions_header(folder: str) -> str:
    return f"# Cross-Questions: {folder}\n\n"


def format_entry(note: RevisionNote) -> str:
    return (
        f"## [{note.timestamp}] {note.step_ref}\n\n"
        f"**Q:** {note.question}\n\n**A:** {note.answer}\n\n---\n\n"
    )


def render_cross_questions(folder: str, notes: list[RevisionNote]) -> str:
    return cross_questions_header(folder) + "".join(format_entry(n) for n in notes)


def iso_z(value: str) -> str:
    """Normalise a Postgres/ISO timestamp to `YYYY-MM-DDTHH:MM:SSZ`."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
