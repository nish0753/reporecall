"""Render a compact, LLM-friendly symbol map from a manifest."""

from __future__ import annotations

from collections import defaultdict

from reporecall.harness.models import Manifest

DEFAULT_MAX_CHARS = 14_000


def render_symbol_map(manifest: Manifest, max_chars: int = DEFAULT_MAX_CHARS) -> str:
    out: list[str] = []
    s = manifest.stats
    out.append(
        f"Repo `{manifest.repo}` @ `{manifest.last_commit_sha[:12]}` ({manifest.branch}): "
        f"{s.files_parsed} files parsed, {s.symbols} symbols, {s.entry_points} entry points, "
        f"{s.call_edges} call edges."
    )

    out.append("\n### Entry points")
    if manifest.entry_points:
        out.extend(f"- {e.detail} → `{e.file}:{e.line}` ({e.name})" for e in manifest.entry_points)
    else:
        out.append("- (none detected)")

    callees: dict[str, list[str]] = defaultdict(list)
    for edge in manifest.call_edges:
        callees[edge.caller].append(edge.callee.split("::", 1)[1])

    out.append("\n### Files (symbol → start line; → resolved calls)")
    body: list[str] = []
    for path, info in manifest.files.items():
        header = f"\n**{path}** ({info.language}, {info.lines} lines)"
        if info.parse_error:
            header += f" (parse error: {info.parse_error})"
        body.append(header)
        for sym in info.symbols:
            line = f"- {sym.kind} `{sym.name}` L{sym.line}"
            if sym.end_line and sym.end_line != sym.line:
                line += f"-{sym.end_line}"
            calls = callees.get(f"{path}::{sym.name}")
            if calls:
                line += " → " + ", ".join(calls[:8]) + (" …" if len(calls) > 8 else "")
            body.append(line)

    text = "\n".join(out)
    budget = max_chars - len(text)
    kept: list[str] = []
    used = 0
    for line in body:
        if used + len(line) + 1 > budget:
            omitted = len(manifest.files) - sum(1 for k in kept if k.startswith("\n**"))
            kept.append(
                f"\n… truncated ({omitted} more files). The full map is in `manifest.json`: "
                f"call read_vault(space='projects', folder='{manifest.repo}', "
                "filename='manifest.json')."
            )
            break
        kept.append(line)
        used += len(line) + 1
    return text + "\n" + "\n".join(kept)
