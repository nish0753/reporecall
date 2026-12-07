"""Resume text extraction from local PDFs (pypdf)."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from reporecall.harness.cloner import HarnessError

MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 100_000


class ResumeError(HarnessError):
    """The resume couldn't be read or contains no usable text."""


@dataclass(frozen=True)
class PdfText:
    text: str
    pages: int
    pdf_bytes: bytes


def looks_like_pdf_path(value: str) -> bool:
    stripped = value.strip()
    return "\n" not in stripped and stripped.lower().endswith(".pdf")


def extract_pdf_text(path_str: str) -> PdfText:
    path = Path(path_str.strip()).expanduser()
    if not path.is_absolute():
        raise ResumeError(f"Pass an absolute path to the PDF, got {path_str!r}.")
    if not path.is_file():
        raise ResumeError(f"No PDF found at {path}.")
    if path.stat().st_size > MAX_PDF_BYTES:
        raise ResumeError(f"PDF is larger than {MAX_PDF_BYTES // (1024 * 1024)} MB.")
    data = path.read_bytes()
    if not data.startswith(b"%PDF"):
        raise ResumeError(f"{path.name} is not a PDF file.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ResumeError(f"{path.name} is password-protected.")
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
    except PdfReadError as exc:
        raise ResumeError(f"Couldn't read {path.name}: {exc}") from exc

    text = "\n\n".join(
        f"[Page {i}]\n{body}" if len(pages) > 1 else body for i, body in enumerate(pages, 1) if body
    ).strip()
    if not text:
        raise ResumeError(
            f"{path.name} has no extractable text (it may be a scanned image). "
            "Paste the resume text instead."
        )
    return PdfText(text=text[:MAX_TEXT_CHARS], pages=len(pages), pdf_bytes=data)
