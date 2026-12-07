"""Best-effort JavaScript/TypeScript analysis with regexes.

There is no tree-sitter dependency. A small scanner strips comments and masks
string contents first, so brace matching and symbol regexes don't trip over code
that sits inside strings or comments. Results are approximate but every
reported line number is real.
"""

from __future__ import annotations

import re

from reporecall.harness.models import EntryPoint, FileInfo, Language, Symbol

_IDENT = r"[A-Za-z_$][\w$]*"
_KEYWORDS = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "function",
    "return",
    "super",
    "new",
    "typeof",
    "await",
    "with",
    "do",
    "else",
    "try",
    "throw",
    "delete",
    "void",
    "yield",
    "in",
    "of",
    "import",
    "export",
    "class",
    "const",
    "let",
    "var",
    "constructor",
}

_CLASS_RE = re.compile(rf"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+({_IDENT})")
_FUNC_RE = re.compile(
    rf"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*({_IDENT})\s*[<(]"
)
_ARROW_RE = re.compile(
    rf"^\s*(?:export\s+)?(?:const|let|var)\s+({_IDENT})\s*(?::[^=]+)?=\s*(?:async\s+)?"
    rf"(?:function\b|\([^)]*\)\s*(?::\s*[^=]+)?=>|{_IDENT}\s*=>)"
)
_METHOD_RE = re.compile(
    r"^\s*(?:(?:public|private|protected|static|async|override|readonly|get|set)\s+)*\*?"
    rf"(#?{_IDENT})\s*(?:<[^>]*>)?\("
)
_CALL_RE = re.compile(rf"(?<![\w$.])((?:{_IDENT}\.)*{_IDENT})\s*\(")
_IMPORT_RES = (
    re.compile(r"""\bimport\s+(?:[^'";]*?\s+from\s+)?['"]([^'"]+)['"]"""),
    re.compile(r"""\bexport\s+[^'";]*?\s+from\s+['"]([^'"]+)['"]"""),
    re.compile(r"""\brequire\(\s*['"]([^'"]+)['"]\s*\)"""),
    re.compile(r"""\bimport\(\s*['"]([^'"]+)['"]\s*\)"""),
)
_SERVER_OBJ = r"(?:app|server|routes?|api[Rr]outer|\w*[Rr]outer|\w*App)"
_ROUTE_RE = re.compile(
    rf"\b({_SERVER_OBJ})\.(get|post|put|patch|delete|all|head|options)\(\s*(['\"`])(/[^'\"`]*)\3"
    rf"((?:\s*,\s*[\w$.]+)*)"
)
_LISTEN_RE = re.compile(rf"\b({_SERVER_OBJ})\.listen\(")
_REQUIRE_MAIN_RE = re.compile(r"require\.main\s*===?\s*module")
_COMMAND_RE = re.compile(r"\.command\(\s*['\"]([^'\"]+)['\"]")


def _scan(source: str) -> tuple[str, str]:
    """Return (source without comments, source without comments or string contents).

    Both keep the original length and newlines, so offsets and line numbers line up.
    """
    no_comments: list[str] = []
    masked: list[str] = []
    i, n = 0, len(source)
    state = "code"
    quote = ""
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if state == "code":
            if ch == "/" and nxt == "/":
                state = "line"
            elif ch == "/" and nxt == "*":
                state = "block"
            elif ch in "'\"`":
                state, quote = "string", ch
                no_comments.append(ch)
                masked.append(ch)
                i += 1
                continue
            else:
                no_comments.append(ch)
                masked.append(ch)
                i += 1
                continue
        if state == "line":
            if ch == "\n":
                state = "code"
                no_comments.append(ch)
                masked.append(ch)
            else:
                no_comments.append(" ")
                masked.append(" ")
            i += 1
        elif state == "block":
            if ch == "*" and nxt == "/":
                no_comments.append("  ")
                masked.append("  ")
                state = "code"
                i += 2
                continue
            keep = "\n" if ch == "\n" else " "
            no_comments.append(keep)
            masked.append(keep)
            i += 1
        elif state == "string":
            if ch == "\\" and i + 1 < n:
                no_comments.append(source[i : i + 2])
                masked.append("  " if nxt != "\n" else " \n")
                i += 2
                continue
            no_comments.append(ch)
            if ch == quote or (ch == "\n" and quote != "`"):
                state = "code"
                masked.append(ch)
            else:
                masked.append("\n" if ch == "\n" else " ")
            i += 1
    return "".join(no_comments), "".join(masked)


def _block_end(masked_lines: list[str], start_idx: int) -> int:
    """0-based index of the line closing the first '{' at or after start_idx.

    Returns start_idx when no block opens on the declaration line (e.g. `x => x + 1`).
    """
    depth = 0
    opened = False
    for idx in range(start_idx, len(masked_lines)):
        for ch in masked_lines[idx]:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}" and opened:
                depth -= 1
                if depth == 0:
                    return idx
        if not opened and idx > start_idx + 1:
            return start_idx
    return len(masked_lines) - 1 if opened else start_idx


def _calls(masked_lines: list[str], start: int, end: int, own_name: str) -> list[str]:
    seen: dict[str, None] = {}
    for idx in range(start, end + 1):
        for m in _CALL_RE.finditer(masked_lines[idx]):
            name = m.group(1)
            if name.split(".")[0] in _KEYWORDS:
                continue
            if idx == start and name == own_name:
                continue
            seen.setdefault(name, None)
    return list(seen)


def parse_js(path: str, source: str) -> FileInfo:
    language: Language = "typescript" if path.endswith((".ts", ".tsx")) else "javascript"
    no_comments, masked = _scan(source)
    lines = no_comments.split("\n")
    mlines = masked.split("\n")
    line_count = len(lines) - (1 if source.endswith("\n") else 0)

    depth_at: list[int] = []
    depth = 0
    for mline in mlines:
        depth_at.append(depth)
        depth += mline.count("{") - mline.count("}")

    symbols: list[Symbol] = []
    classes: list[tuple[str, int, int, int]] = []  # name, start_idx, end_idx, body depth

    for idx, line in enumerate(lines):
        if m := _CLASS_RE.match(line):
            end = _block_end(mlines, idx)
            classes.append((m.group(1), idx, end, depth_at[idx] + 1))
            symbols.append(Symbol(name=m.group(1), kind="class", line=idx + 1, end_line=end + 1))
            continue
        owner = next(
            (c for c in reversed(classes) if c[1] < idx <= c[2] and depth_at[idx] == c[3]), None
        )
        if owner is not None:
            mm = _METHOD_RE.match(line)
            if mm and mm.group(1) not in _KEYWORDS and "{" in mlines[idx]:
                end = _block_end(mlines, idx)
                symbols.append(
                    Symbol(
                        name=f"{owner[0]}.{mm.group(1)}",
                        kind="method",
                        line=idx + 1,
                        end_line=end + 1,
                        calls=_calls(mlines, idx, end, mm.group(1)),
                    )
                )
            continue
        fm = _FUNC_RE.match(line) or _ARROW_RE.match(line)
        if fm:
            end = _block_end(mlines, idx)
            symbols.append(
                Symbol(
                    name=fm.group(1),
                    kind="function",
                    line=idx + 1,
                    end_line=end + 1,
                    calls=_calls(mlines, idx, end, fm.group(1)),
                )
            )

    imports: dict[str, None] = {}
    for rx in _IMPORT_RES:
        for m in rx.finditer(no_comments):
            imports.setdefault(m.group(1), None)

    entries: list[EntryPoint] = []
    for idx, line in enumerate(lines):
        for m in _ROUTE_RE.finditer(line):
            handlers = [h.strip() for h in m.group(5).split(",") if h.strip()]
            entries.append(
                EntryPoint(
                    kind="http_route",
                    file=path,
                    line=idx + 1,
                    name=handlers[-1] if handlers else "<inline handler>",
                    detail=f"{m.group(2).upper()} {m.group(4)}",
                )
            )
        if lm := _LISTEN_RE.search(line):
            entries.append(
                EntryPoint(
                    kind="main",
                    file=path,
                    line=idx + 1,
                    name="listen",
                    detail=f"{lm.group(1)}.listen()",
                )
            )
        if _REQUIRE_MAIN_RE.search(line):
            entries.append(
                EntryPoint(
                    kind="main",
                    file=path,
                    line=idx + 1,
                    name="__main__",
                    detail="require.main === module",
                )
            )
        for m in _COMMAND_RE.finditer(line):
            entries.append(
                EntryPoint(
                    kind="cli_command",
                    file=path,
                    line=idx + 1,
                    name=m.group(1).split()[0],
                    detail=f"cli: {m.group(1)}",
                )
            )

    return FileInfo(
        path=path,
        language=language,
        lines=line_count,
        imports=list(imports),
        symbols=symbols,
        entry_points=entries,
    )
