import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tokengraphrouter.cli import main
from tokengraphrouter.query import query_graph
from tokengraphrouter.router import choose_model, load_models
from tokengraphrouter.scanner import scan_project

FIXTURE = Path(__file__).parent / "fixtures" / "tiny_project"


class ScannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = scan_project(FIXTURE)

    def names(self, node_type):
        return {n.name for n in self.graph.nodes.values() if n.type == node_type}

    def test_python_functions_and_classes(self):
        self.assertIn("UserService", self.names("class"))
        self.assertIn("UserService.authenticate", self.names("function"))
        self.assertIn("login_user", self.names("function"))

    def test_python_route_and_imports(self):
        self.assertIn("POST /login", self.names("route"))
        self.assertIn("auth", self.names("module"))
        edge_types = {e.type for e in self.graph.edges}
        self.assertIn("imports_file", edge_types)
        self.assertIn("handled_by", edge_types)
        self.assertIn("calls", edge_types)

    def test_javascript_functions_and_endpoints(self):
        self.assertIn("submitLogin", self.names("function"))
        self.assertIn("renderDashboard", self.names("function"))
        endpoints = self.names("endpoint")
        self.assertIn("GET /api/login", endpoints)

    def test_html_form_button_links(self):
        self.assertIn("POST /api/login", self.names("form"))
        self.assertIn("login-button", self.names("button"))
        self.assertIn("/about", self.names("link"))

    def test_markdown_headings(self):
        self.assertIn("Tiny Project", self.names("heading"))
        self.assertIn("Login flow", self.names("heading"))

    def test_stats(self):
        stats = self.graph.stats()
        self.assertGreaterEqual(stats["files_scanned"], 7)
        self.assertGreater(stats["nodes"], 15)
        self.assertGreater(stats["edges"], 10)
        self.assertGreater(stats["estimated_full_tokens"], 0)


class QueryTests(unittest.TestCase):
    def test_query_finds_login_slice(self):
        graph = scan_project(FIXTURE)
        context, info = query_graph(graph, "where is login handled?")
        self.assertIn("login", context.lower())
        self.assertGreater(info["matched_nodes"], 0)
        self.assertLessEqual(info["context_tokens"], info["full_tokens"] + 200)


class RouterTests(unittest.TestCase):
    def test_simple_task_uses_cheap_model(self):
        models = load_models()
        model, _reason, _score = choose_model("summarize what login does", models)
        self.assertEqual(model.tier, "cheap")

    def test_complex_task_uses_strong_model(self):
        models = load_models()
        task = ("redesign the architecture, audit security vulnerabilities, "
                "optimise performance and plan a production migration")
        model, _reason, _score = choose_model(task, models)
        self.assertEqual(model.tier, "strong")

    def test_config_file_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "tokengraphrouter.json"
            config.write_text(json.dumps({"models": [
                {"name": "tiny", "provider": "test",
                 "base_url": "https://example.com/v1",
                 "api_key_env": "TEST_KEY", "tier": "cheap"},
                {"name": "big", "provider": "test",
                 "base_url": "https://example.com/v1",
                 "api_key_env": "TEST_KEY", "tier": "strong"},
            ]}))
            models = load_models(str(config))
            self.assertEqual([m.name for m in models], ["tiny", "big"])


class CliTests(unittest.TestCase):
    def test_scan_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            code = main(["scan", str(FIXTURE), "--out", str(out)])
            self.assertEqual(code, 0)
            data = json.loads((out / "graph.json").read_text())
            self.assertGreater(len(data["nodes"]), 15)
            report = (out / "GRAPH_REPORT.md").read_text()
            self.assertIn("TokenGraphRouter report", report)
            self.assertIn("Estimated saving", report)

    def test_route_dry_run_without_keys(self):
        saved = {k: os.environ.pop(k, None) for k in
                 ("GROQ_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY")}
        try:
            code = main(["route", "explain the login flow",
                         "--path", str(FIXTURE), "--dry-run"])
            self.assertEqual(code, 0)
        finally:
            for key, value in saved.items():
                if value is not None:
                    os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
