"""Project scanner: turns source files into a small knowledge graph.

Original implementation using only the Python standard library.
"""

from __future__ import annotations

import ast
import re
from html.parser import HTMLParser
from pathlib import Path

from .graph import Graph

SKIP_DIRS = {
    ".git", "node_modules", "venv", ".venv", "dist", "build",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".tox",
    "tokengraphrouter-out", ".tokengraphrouter", ".idea", ".vscode",
}
TEXT_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".html", ".htm", ".md", ".markdown", ".css",
}
MAX_FILE_BYTES = 1_000_000


class Scanner:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.graph = Graph(root=str(self.root))
        # (source node id, simple name, edge type) resolved after all files parse
        self.pending_names: list[tuple[str, str, str]] = []
        # (source file node id, import specifier) resolved after all files parse
        self.pending_imports: list[tuple[str, str, str]] = []

    def scan(self) -> Graph:
        files = self._collect_files()
        for path in files:
            self._scan_file(path)
        self._resolve_pending()
        return self.graph

    def _collect_files(self) -> list[Path]:
        if self.root.is_file():
            return [self.root]
        found: list[Path] = []
        for path in sorted(self.root.rglob("*")):
            if any(part in SKIP_DIRS for part in path.relative_to(self.root).parts):
                continue
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
                try:
                    if path.stat().st_size <= MAX_FILE_BYTES:
                        found.append(path)
                except OSError:
                    continue
        return found

    def _rel(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.root))
        except ValueError:
            return path.name

    def _scan_file(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return
        rel = self._rel(path)
        self.graph.files_scanned += 1
        self.graph.total_source_chars += len(text)
        file_node = self.graph.add_node(
            "file", rel, path=rel, node_id=f"file:{rel}",
            meta={"suffix": path.suffix.lower(), "chars": len(text)},
        )
        suffix = path.suffix.lower()
        if suffix == ".py":
            self._scan_python(text, rel, file_node.id)
        elif suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            self._scan_javascript(text, rel, file_node.id)
        elif suffix in {".html", ".htm"}:
            self._scan_html(text, rel, file_node.id)
        elif suffix in {".md", ".markdown"}:
            self._scan_markdown(text, rel, file_node.id)
        elif suffix == ".css":
            self._scan_css(text, rel, file_node.id)

    # ------------------------------------------------------------------ Python
    def _scan_python(self, text: str, rel: str, file_id: str) -> None:
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return

        def visit(node: ast.AST, parent_id: str, prefix: str) -> None:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qual = f"{prefix}{child.name}"
                    fn = self.graph.add_node(
                        "function", qual, path=rel, line=child.lineno,
                        meta={"args": [a.arg for a in child.args.args]},
                    )
                    self.graph.add_edge(parent_id, fn.id, "contains")
                    for decorator in child.decorator_list:
                        route = self._flask_route(decorator)
                        if route:
                            method, url = route
                            route_node = self.graph.add_node(
                                "route", f"{method} {url}", path=rel,
                                line=child.lineno, meta={"url": url, "method": method},
                            )
                            self.graph.add_edge(route_node.id, fn.id, "handled_by")
                    for sub in ast.walk(child):
                        if isinstance(sub, ast.Call):
                            called = self._call_name(sub.func)
                            if called:
                                self.pending_names.append((fn.id, called, "calls"))
                    visit(child, fn.id, f"{qual}.")
                elif isinstance(child, ast.ClassDef):
                    qual = f"{prefix}{child.name}"
                    cls = self.graph.add_node(
                        "class", qual, path=rel, line=child.lineno,
                        meta={"bases": [self._call_name(b) or "" for b in child.bases]},
                    )
                    self.graph.add_edge(parent_id, cls.id, "contains")
                    visit(child, cls.id, f"{qual}.")
                elif isinstance(child, ast.Import):
                    for alias in child.names:
                        self._add_import(file_id, alias.name, rel, child.lineno)
                elif isinstance(child, ast.ImportFrom):
                    module = "." * child.level + (child.module or "")
                    if module:
                        self._add_import(file_id, module, rel, child.lineno)
                else:
                    visit(child, parent_id, prefix)

        visit(tree, file_id, "")

    @staticmethod
    def _call_name(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return None

    @staticmethod
    def _flask_route(decorator: ast.AST) -> tuple[str, str] | None:
        if not isinstance(decorator, ast.Call) or not decorator.args:
            return None
        func = decorator.func
        if not isinstance(func, ast.Attribute):
            return None
        first = decorator.args[0]
        if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
            return None
        if func.attr == "route":
            methods = ["GET"]
            for keyword in decorator.keywords:
                if keyword.arg == "methods" and isinstance(keyword.value, (ast.List, ast.Tuple)):
                    methods = [
                        elt.value for elt in keyword.value.elts
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                    ] or methods
            return ("/".join(methods), first.value)
        if func.attr in {"get", "post", "put", "patch", "delete"}:
            return (func.attr.upper(), first.value)
        return None

    def _add_import(self, file_id: str, specifier: str, rel: str, line: int) -> None:
        module = self.graph.add_node(
            "module", specifier, path=rel, line=line,
            node_id=f"module:{specifier}",
        )
        self.graph.add_edge(file_id, module.id, "imports")
        self.pending_imports.append((file_id, specifier, rel))

    # -------------------------------------------------------------- JavaScript
    def _scan_javascript(self, text: str, rel: str, file_id: str) -> None:
        lines = text.splitlines()

        def line_of(pos: int) -> int:
            return text.count("\n", 0, pos) + 1

        for match in re.finditer(r"""import\s+(?:[^'"]+?\s+from\s+)?['"]([^'"]+)['"]""", text):
            self._add_import(file_id, match.group(1), rel, line_of(match.start()))
        for match in re.finditer(r"""require\(\s*['"]([^'"]+)['"]\s*\)""", text):
            self._add_import(file_id, match.group(1), rel, line_of(match.start()))

        fn_patterns = [
            r"(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(",
            r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>",
            r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?function\s*\(",
        ]
        for pattern in fn_patterns:
            for match in re.finditer(pattern, text):
                fn = self.graph.add_node(
                    "function", match.group(1), path=rel, line=line_of(match.start())
                )
                self.graph.add_edge(file_id, fn.id, "contains")

        for match in re.finditer(r"(?:export\s+)?class\s+([A-Za-z_$][\w$]*)", text):
            cls = self.graph.add_node(
                "class", match.group(1), path=rel, line=line_of(match.start())
            )
            self.graph.add_edge(file_id, cls.id, "contains")

        # fetch('/api/...') and axios.get('/api/...')
        for match in re.finditer(r"""fetch\(\s*['"`]([^'"`]+)['"`]""", text):
            self._add_endpoint(file_id, "GET", match.group(1), rel, line_of(match.start()))
        for match in re.finditer(
            r"""axios\.(get|post|put|patch|delete)\(\s*['"`]([^'"`]+)['"`]""", text
        ):
            self._add_endpoint(
                file_id, match.group(1).upper(), match.group(2), rel, line_of(match.start())
            )

        # Express-style routes: app.get('/login', handler)
        for match in re.finditer(
            r"""\b(?:app|router)\.(get|post|put|patch|delete)\(\s*['"`]([^'"`]+)['"`]\s*(?:,\s*([A-Za-z_$][\w$]*))?""",
            text,
        ):
            method, url, handler = match.group(1).upper(), match.group(2), match.group(3)
            route = self.graph.add_node(
                "route", f"{method} {url}", path=rel, line=line_of(match.start()),
                meta={"url": url, "method": method},
            )
            self.graph.add_edge(file_id, route.id, "contains")
            if handler:
                self.pending_names.append((route.id, handler, "handled_by"))

        _ = lines  # kept for future line-based extractors

    def _add_endpoint(self, file_id: str, method: str, url: str, rel: str, line: int) -> None:
        endpoint = self.graph.add_node(
            "endpoint", f"{method} {url}", path=rel, line=line,
            node_id=f"endpoint:{method}:{url}",
            meta={"url": url, "method": method},
        )
        self.graph.add_edge(file_id, endpoint.id, "calls_endpoint")

    # -------------------------------------------------------------------- HTML
    def _scan_html(self, text: str, rel: str, file_id: str) -> None:
        scanner = self

        class Parser(HTMLParser):
            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                data = {k: (v or "") for k, v in attrs}
                line = self.getpos()[0]
                if tag == "a" and data.get("href"):
                    link = scanner.graph.add_node(
                        "link", data["href"], path=rel, line=line,
                        node_id=f"link:{data['href']}",
                    )
                    scanner.graph.add_edge(file_id, link.id, "links_to")
                elif tag == "form":
                    action = data.get("action") or "(self)"
                    method = (data.get("method") or "GET").upper()
                    form = scanner.graph.add_node(
                        "form", f"{method} {action}", path=rel, line=line,
                        meta={"action": action, "method": method,
                              "id": data.get("id", "")},
                    )
                    scanner.graph.add_edge(file_id, form.id, "contains")
                    scanner._add_endpoint(form.id, method, action, rel, line)
                elif tag == "button":
                    name = data.get("id") or data.get("name") or "button"
                    button = scanner.graph.add_node(
                        "button", name, path=rel, line=line,
                        meta={"onclick": data.get("onclick", "")},
                    )
                    scanner.graph.add_edge(file_id, button.id, "contains")
                    handler = re.search(r"([A-Za-z_$][\w$]*)\s*\(", data.get("onclick", ""))
                    if handler:
                        scanner.pending_names.append((button.id, handler.group(1), "calls"))
                elif tag == "script" and data.get("src"):
                    scanner._add_import(file_id, data["src"], rel, line)
                elif tag == "link" and data.get("href"):
                    scanner._add_import(file_id, data["href"], rel, line)

        Parser().feed(text)

    # ---------------------------------------------------------------- Markdown
    def _scan_markdown(self, text: str, rel: str, file_id: str) -> None:
        for index, line in enumerate(text.splitlines(), start=1):
            heading = re.match(r"^(#{1,6})\s+(.+)$", line)
            if heading:
                node = self.graph.add_node(
                    "heading", heading.group(2).strip(), path=rel, line=index,
                    meta={"level": len(heading.group(1))},
                )
                self.graph.add_edge(file_id, node.id, "contains")
            for match in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", line):
                link = self.graph.add_node(
                    "link", match.group(2), path=rel, line=index,
                    node_id=f"link:{match.group(2)}",
                    meta={"text": match.group(1)},
                )
                self.graph.add_edge(file_id, link.id, "links_to")

    def _scan_css(self, text: str, rel: str, file_id: str) -> None:
        for match in re.finditer(r"@import\s+(?:url\()?['\"]([^'\")]+)['\"]", text):
            line = text.count("\n", 0, match.start()) + 1
            self._add_import(file_id, match.group(1), rel, line)

    # -------------------------------------------------------------- Resolution
    def _resolve_pending(self) -> None:
        by_simple_name: dict[str, list[str]] = {}
        for node in self.graph.nodes.values():
            if node.type in {"function", "class"}:
                by_simple_name.setdefault(node.name.split(".")[-1], []).append(node.id)
        for source_id, name, edge_type in self.pending_names:
            for target_id in by_simple_name.get(name, []):
                if target_id != source_id:
                    self.graph.add_edge(source_id, target_id, edge_type)

        file_ids = {
            node.path: node.id for node in self.graph.nodes.values() if node.type == "file"
        }
        for source_id, specifier, rel in self.pending_imports:
            target_path = self._resolve_import_path(specifier, rel, file_ids)
            if target_path:
                self.graph.add_edge(source_id, file_ids[target_path], "imports_file")

    @staticmethod
    def _resolve_import_path(
        specifier: str, rel: str, file_ids: dict[str, str]
    ) -> str | None:
        candidates: list[str] = []
        if specifier.startswith("."):
            base = (Path(rel).parent / specifier).as_posix()
            # Normalise ../ segments without touching the filesystem.
            parts: list[str] = []
            for part in base.split("/"):
                if part == "..":
                    if parts:
                        parts.pop()
                elif part not in {"", "."}:
                    parts.append(part)
            base = "/".join(parts)
            candidates += [base, f"{base}.py", f"{base}.js", f"{base}.ts",
                           f"{base}/index.js", f"{base}/index.ts",
                           f"{base}/__init__.py"]
        else:
            dotted = specifier.replace(".", "/")
            candidates += [f"{dotted}.py", f"{dotted}/__init__.py",
                           f"{dotted}.js", f"{dotted}.ts"]
        for candidate in candidates:
            if candidate in file_ids:
                return candidate
        return None


def scan_project(root: str | Path) -> Graph:
    return Scanner(Path(root)).scan()
