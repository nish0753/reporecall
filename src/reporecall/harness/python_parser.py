"""Python source analysis with the stdlib `ast` module."""

from __future__ import annotations

import ast

from reporecall.harness.models import EntryPoint, FileInfo, Symbol

_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "websocket"}
_ROUTE_ATTRS = _HTTP_METHODS | {"route", "api_route"}
_CLI_ATTRS = {"command", "group"}


def dotted_name(node: ast.expr) -> str | None:
    """'a.b.c' for a Name/Attribute chain; None for anything else (e.g. `f().x`)."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _str_arg(call: ast.Call, index: int = 0) -> str | None:
    if len(call.args) > index:
        arg = call.args[index]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return arg.value
    return None


def _flask_methods(call: ast.Call) -> str:
    for kw in call.keywords:
        if kw.arg == "methods" and isinstance(kw.value, ast.List | ast.Tuple):
            names = [
                e.value.upper()
                for e in kw.value.elts
                if isinstance(e, ast.Constant) and isinstance(e.value, str)
            ]
            if names:
                return ",".join(names)
    return "GET"


def _decorator_entry(
    dec: ast.expr, func_name: str, qualname: str, path: str, line: int
) -> EntryPoint | None:
    call = dec if isinstance(dec, ast.Call) else None
    target = call.func if call else dec
    if not isinstance(target, ast.Attribute):
        if isinstance(target, ast.Name) and target.id == "command":
            return EntryPoint(
                kind="cli_command", file=path, line=line, name=qualname, detail=f"cli: {func_name}"
            )
        return None
    attr = target.attr
    if attr in _ROUTE_ATTRS and call is not None:
        route = _str_arg(call)
        if route is not None and route.startswith("/"):
            method = _flask_methods(call) if attr in {"route", "api_route"} else attr.upper()
            return EntryPoint(
                kind="http_route", file=path, line=line, name=qualname, detail=f"{method} {route}"
            )
    if attr in _CLI_ATTRS:
        cli_name = (_str_arg(call) if call else None) or func_name.replace("_", "-")
        return EntryPoint(
            kind="cli_command", file=path, line=line, name=qualname, detail=f"cli: {cli_name}"
        )
    return None


def _is_main_guard(node: ast.stmt) -> bool:
    if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
        return False
    test = node.test
    sides = [test.left, *test.comparators]
    has_name = any(isinstance(s, ast.Name) and s.id == "__name__" for s in sides)
    has_main = any(isinstance(s, ast.Constant) and s.value == "__main__" for s in sides)
    return has_name and has_main


def _collect_calls(func: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    seen: dict[str, None] = {}
    body_nodes = (n for stmt in func.body for n in ast.walk(stmt))  # skip decorators/defaults
    for node in body_nodes:
        if isinstance(node, ast.Call):
            name = dotted_name(node.func)
            if name:
                seen.setdefault(name, None)
    return list(seen)


def _collect_imports(tree: ast.Module) -> list[str]:
    seen: dict[str, None] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                seen.setdefault(alias.name, None)
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            seen.setdefault(module, None)
    return list(seen)


def parse_python(path: str, source: str) -> FileInfo:
    lines = source.count("\n") + (0 if source.endswith("\n") or not source else 1)
    try:
        tree = ast.parse(source, filename=path)
    except (SyntaxError, ValueError) as exc:
        return FileInfo(
            path=path, language="python", lines=lines, parse_error=f"{type(exc).__name__}: {exc}"
        )

    symbols: list[Symbol] = []
    entries: list[EntryPoint] = []

    def visit(body: list[ast.stmt], prefix: str, in_class: bool) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                qual = f"{prefix}{node.name}"
                symbols.append(
                    Symbol(name=qual, kind="class", line=node.lineno, end_line=node.end_lineno)
                )
                visit(node.body, f"{qual}.", in_class=True)
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                qual = f"{prefix}{node.name}"
                symbols.append(
                    Symbol(
                        name=qual,
                        kind="method" if in_class else "function",
                        line=node.lineno,
                        end_line=node.end_lineno,
                        calls=_collect_calls(node),
                    )
                )
                for dec in node.decorator_list:
                    entry = _decorator_entry(dec, node.name, qual, path, dec.lineno)
                    if entry:
                        entries.append(entry)

    visit(tree.body, "", in_class=False)
    for node in tree.body:
        if _is_main_guard(node):
            entries.append(
                EntryPoint(
                    kind="main",
                    file=path,
                    line=node.lineno,
                    name="__main__",
                    detail='if __name__ == "__main__"',
                )
            )

    return FileInfo(
        path=path,
        language="python",
        lines=lines,
        imports=_collect_imports(tree),
        symbols=symbols,
        entry_points=entries,
    )
