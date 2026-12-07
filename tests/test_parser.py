from __future__ import annotations

import textwrap

from reporecall.harness.js_parser import parse_js
from reporecall.harness.parser import is_parseable, resolve_call_edges
from reporecall.harness.python_parser import parse_python
from tests.conftest import SAMPLE_FILES


def _py(path: str) -> str:
    return textwrap.dedent(SAMPLE_FILES[path])


def test_python_symbols_entry_points_and_imports() -> None:
    info = parse_python("app/main.py", _py("app/main.py"))
    names = {s.name: s for s in info.symbols}
    assert names["get_user"].line == 9 and names["get_user"].kind == "function"
    assert names["get_user"].calls == ["service.fetch"]  # decorator call excluded
    details = {(e.detail, e.line) for e in info.entry_points}
    assert ("GET /users/{user_id}", 8) in details
    assert ("POST /users", 13) in details
    assert any(e.kind == "main" and e.line == 18 for e in info.entry_points)
    assert info.imports == ["fastapi", "app.service", "uvicorn"]


def test_python_methods_and_self_calls() -> None:
    info = parse_python("app/service.py", _py("app/service.py"))
    by_name = {s.name: s for s in info.symbols}
    assert by_name["UserService"].kind == "class"
    assert (by_name["UserService"].line, by_name["UserService"].end_line) == (1, 13)
    assert by_name["UserService.fetch"].kind == "method"
    assert by_name["UserService.fetch"].calls == ["self._lookup"]


def test_python_flask_and_click_entry_points() -> None:
    src = textwrap.dedent("""\
        @bp.route("/login", methods=["GET", "POST"])
        def login():
            pass

        @click.command()
        def sync_all():
            pass

        @cli.command("rebuild")
        def rebuild():
            pass
        """)
    details = [e.detail for e in parse_python("x.py", src).entry_points]
    assert details == ["GET,POST /login", "cli: sync-all", "cli: rebuild"]


def test_python_syntax_error_is_recorded_not_raised() -> None:
    info = parse_python("bad.py", "def broken(:\n")
    assert info.parse_error and info.symbols == []


def test_js_ignores_comments_and_strings() -> None:
    info = parse_js("web/server.js", textwrap.dedent(SAMPLE_FILES["web/server.js"]))
    by_name = {s.name: s for s in info.symbols}
    assert by_name["Cache"].kind == "class" and by_name["Cache"].line == 7
    assert by_name["Cache.get"].line == 12 and by_name["Cache.get"].kind == "method"
    # The '{' inside a string literal must not break the function's end line.
    assert (by_name["listUsers"].line, by_name["listUsers"].end_line) == (19, 22)
    assert "formatUser" in by_name["listUsers"].calls
    routes = [e for e in info.entry_points if e.kind == "http_route"]
    assert [(r.detail, r.line, r.name) for r in routes] == [("GET /api/users", 24, "listUsers")]
    assert any(e.kind == "main" and e.line == 26 for e in info.entry_points)
    assert info.imports == ["express", "./format"]


def test_ts_arrow_and_function_symbols() -> None:
    info = parse_js("web/format.ts", textwrap.dedent(SAMPLE_FILES["web/format.ts"]))
    assert info.language == "typescript"
    assert [(s.name, s.line) for s in info.symbols] == [("formatUser", 1), ("shout", 3)]


def test_is_parseable_filters() -> None:
    assert is_parseable("app/main.py")
    assert is_parseable("src/index.tsx")
    assert not is_parseable("package-lock.json")
    assert not is_parseable("node_modules/x/index.js")
    assert not is_parseable("dist/app.min.js")
    assert not is_parseable("README.md")


def test_call_edges_resolve_across_files() -> None:
    files = {
        "app/main.py": parse_python("app/main.py", _py("app/main.py")),
        "app/service.py": parse_python("app/service.py", _py("app/service.py")),
    }
    edges = {(e.caller, e.callee) for e in resolve_call_edges(files)}
    assert ("app/main.py::get_user", "app/service.py::UserService.fetch") in edges
    assert ("app/service.py::UserService.fetch", "app/service.py::UserService._lookup") in edges


def test_self_calls_never_resolve_to_other_classes() -> None:
    src = textwrap.dedent("""\
        class A:
            def run(self):
                self.__class__()
                self.helper()
                return self.own()

            def own(self):
                pass

        class B:
            def helper(self):
                pass

            def __class__(self):
                pass
        """)
    edges = {(e.caller, e.callee) for e in resolve_call_edges({"m.py": parse_python("m.py", src)})}
    assert edges == {("m.py::A.run", "m.py::A.own")}
