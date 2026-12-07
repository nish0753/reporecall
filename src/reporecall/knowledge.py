"""Phase 2 tool logic: diagram rendering and resume ingestion, over a StorageBackend."""

from __future__ import annotations

import re

from reporecall.harness.diagrams import render_mermaid_to_png
from reporecall.harness.resume import (
    MAX_TEXT_CHARS,
    ResumeError,
    extract_pdf_text,
    looks_like_pdf_path,
)
from reporecall.storage.base import StorageBackend
from reporecall.storage.paths import InvalidPathError, validate_folder, validate_space
from reporecall.vault import load_prompt

DIAGRAM_TYPES = ("hld", "lld")
_DIAGRAM_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
RESUME_PDF_NAME = "resume.pdf"


def render_diagram_png(
    storage: StorageBackend,
    space: str,
    folder: str,
    name: str,
    mermaid_code: str,
    diagram_type: str = "hld",
) -> str:
    validate_space(space)
    folder = validate_folder(space, folder)
    name = name.strip().removesuffix(".png")
    if not _DIAGRAM_NAME_RE.match(name):
        raise InvalidPathError(
            f"Invalid diagram name {name!r}: use lowercase letters, digits, '-' or '_' "
            "(e.g. 'hld', 'lld-checkout-sequence')."
        )
    if diagram_type not in DIAGRAM_TYPES:
        raise InvalidPathError(f"diagram_type must be one of {', '.join(DIAGRAM_TYPES)}.")

    png = render_mermaid_to_png(mermaid_code)
    rel = f"diagrams/{name}.png"
    storage.save_binary(space, folder, rel, png)

    where = f"{space}/{folder}/{rel}" if folder else f"{space}/{rel}"
    alt = f"{diagram_type.upper()}: {name.replace('-', ' ').replace('_', ' ')}"
    return (
        f"Saved {where} ({len(png)} bytes).\n"
        f"Embed it in a document at the folder root (e.g. 01_architecture.md):\n"
        f"![{alt}]({rel})\n"
        f"From a subfolder such as 02_workflows/, use: ![{alt}](../{rel})"
    )


def _existing_projects(storage: StorageBackend) -> str:
    items = []
    for folder in storage.list_folders("projects"):
        manifest = storage.get_manifest(folder) or {}
        url = manifest.get("repo_url")
        items.append(f"`{folder}` ({url})" if url else f"`{folder}`")
    return ", ".join(items) if items else "(none yet)"


def ingest_resume(
    storage: StorageBackend,
    name: str,
    resume_text_or_pdf_path: str,
    *,
    allow_pdf_path: bool = True,
) -> str:
    """`allow_pdf_path=False` (the hosted server) accepts resume text only."""
    folder = validate_folder("resume", name.strip())
    value = resume_text_or_pdf_path.strip()
    if not value:
        raise ResumeError("Pass the resume text or an absolute path to a .pdf file.")

    if looks_like_pdf_path(value) and not allow_pdf_path:
        raise ResumeError(
            "This hosted server can't read files from your computer. Pass the resume "
            "text instead (copy it from the resume the user shared in the chat)."
        )
    if looks_like_pdf_path(value):
        pdf = extract_pdf_text(value)
        storage.save_binary("resume", folder, RESUME_PDF_NAME, pdf.pdf_bytes)
        text = pdf.text
        source = (
            f"Extracted from a {pdf.pages}-page PDF; a copy is saved at "
            f"`resume/{folder}/{RESUME_PDF_NAME}`."
        )
    else:
        if len(value) > MAX_TEXT_CHARS:
            raise ResumeError(f"Resume text exceeds {MAX_TEXT_CHARS} characters.")
        text = value
        source = "Provided as text."

    contract = load_prompt(
        "resume_contract.md", name=folder, existing_projects=_existing_projects(storage)
    )
    return (
        f"## Resume `{folder}` → vault folder `resume/{folder}`\n{source}\n\n"
        f"### Resume text\n````text\n{text}\n````\n\n---\n{contract}"
    )
