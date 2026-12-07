"""The shared parser fixtures: Python output must equal expected.json.

ui/src/lib/parsing.test.ts checks the TypeScript port against the same file.
Regenerate after an intended parser change with:
    REPORECALL_UPDATE_FIXTURES=1 uv run pytest tests/test_parsing_fixtures.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from reporecall.web.parsing import parse_document

FIXTURES = Path(__file__).parent / "fixtures" / "parsing"


def _actual() -> dict[str, Any]:
    cases = json.loads((FIXTURES / "cases.json").read_text())
    return {
        case["path"]: parse_document(case["path"], (FIXTURES / case["file"]).read_bytes().decode())
        for case in cases
    }


def test_python_parser_matches_fixtures() -> None:
    expected_file = FIXTURES / "expected.json"
    actual = _actual()
    if os.environ.get("REPORECALL_UPDATE_FIXTURES"):
        expected_file.write_text(json.dumps(actual, indent=2, ensure_ascii=False) + "\n")
    assert json.loads(expected_file.read_text()) == actual
