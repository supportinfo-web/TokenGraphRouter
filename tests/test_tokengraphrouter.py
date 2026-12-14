import json
import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tokengraphrouter.cli import main
from tokengraphrouter.query import query_graph
from tokengraphrouter.compress import compress_context
from tokengraphrouter.router import (Model, call_with_fallback, choose_model,
                                    detect_kind,
                                    load_models, route_chain)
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


class FallbackTests(unittest.TestCase):
    def make_models(self):
        return [
            Model("paid-cheap", "p1", "https://example.invalid/v1",
                  "TGR_TEST_KEY", tier="cheap", free=False),
            Model("free-cheap", "p2", "https://example.invalid/v1",
                  "TGR_TEST_KEY", tier="cheap", free=True),
            Model("big", "p3", "https://example.invalid/v1",
                  "TGR_TEST_KEY", tier="strong", free=False),
        ]

    def test_chain_puts_free_cheap_first_then_strong_safety_net(self):
        with unittest.mock.patch.dict(os.environ, {"TGR_TEST_KEY": "x"}):
            chain = route_chain("summarize what login does", self.make_models())
        self.assertEqual([m.name for m in chain],
                         ["free-cheap", "paid-cheap", "big"])

    def test_fallback_moves_to_next_model_on_failure(self):
        def flaky(model, prompt):
            if model.name == "free-cheap":
                raise RuntimeError("429 rate limited")
            return f"answered by {model.name}"

        with unittest.mock.patch.dict(os.environ, {"TGR_TEST_KEY": "x"}):
            chain = route_chain("summarize what login does", self.make_models())
            model, reply, failures = call_with_fallback("hi", chain, caller=flaky)
        self.assertEqual(model.name, "paid-cheap")
        self.assertEqual(reply, "answered by paid-cheap")
        self.assertEqual(len(failures), 1)
        self.assertIn("429", failures[0])

    def test_default_catalog_has_many_providers(self):
        models = load_models()
        self.assertGreaterEqual(len({m.provider for m in models}), 6)
        self.assertTrue(any(m.free for m in models))
        self.assertTrue(any(m.tier == "strong" for m in models))


class UpdaterTests(unittest.TestCase):
    def test_merge_refreshes_openrouter_free_models_keeps_curated(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from update_catalog import merge_catalog

        existing = [
            {"name": "llama-3.3-70b-versatile", "provider": "groq",
             "base_url": "https://api.groq.com/openai/v1",
             "api_key_env": "GROQ_API_KEY", "tier": "cheap", "free": True},
            {"name": "old/free-model", "provider": "openrouter",
             "base_url": "https://openrouter.ai/api/v1",
             "api_key_env": "OPENROUTER_API_KEY", "tier": "cheap", "free": True},
            {"name": "anthropic/claude-sonnet-4", "provider": "openrouter",
             "base_url": "https://openrouter.ai/api/v1",
             "api_key_env": "OPENROUTER_API_KEY", "tier": "strong", "free": False},
        ]
        fetched = [
            {"id": "new/free-model:free", "context_length": 128000,
             "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "paid/model", "context_length": 128000,
             "pricing": {"prompt": "0.001", "completion": "0.002"}},
        ]
        merged = merge_catalog(existing, fetched)
        names = [m["name"] for m in merged]
        self.assertIn("llama-3.3-70b-versatile", names)      # curated kept
        self.assertIn("new/free-model:free", names)          # fresh free added
        self.assertIn("anthropic/claude-sonnet-4", names)    # strong kept
        self.assertNotIn("old/free-model", names)            # stale removed
        self.assertNotIn("paid/model", names)                # paid not added

    def test_packaged_catalog_loads(self):
        models = load_models()
        self.assertGreaterEqual(len(models), 11)


class AllModelsTests(unittest.TestCase):
    def test_catalog_covers_major_families(self):
        providers = {m.provider for m in load_models()}
        for expected in ("vertex-ai", "google", "openai", "anthropic",
                         "groq", "openrouter", "ollama"):
            self.assertIn(expected, providers)

    def test_local_ollama_needs_no_key(self):
        ollama = [m for m in load_models() if m.provider == "ollama"][0]
        self.assertTrue(ollama.has_key)

    def test_kind_detection_and_chain(self):
        self.assertEqual(detect_kind("describe this screenshot image"), "vision")
        self.assertEqual(detect_kind("make embeddings for semantic-search"), "embedding")
        chain = route_chain("describe this screenshot image", load_models())
        self.assertTrue(chain[0].supports("vision"))
        emb = route_chain("make embeddings for semantic-search", load_models())
        self.assertTrue(all(m.supports("embedding") for m in emb))

    def test_compress_dedupes_and_respects_budget(self):
        text = "a -> b\na -> b\n\n\n" + ("word " * 500)
        out = compress_context(text, budget_tokens=50)
        self.assertEqual(out.count("a -> b"), 1)
        self.assertLess(len(out), len(text))


class BotTests(unittest.TestCase):
    def test_bot_population_unique_valid(self):
        from tokengraphrouter.bots import get_bot, load_bots
        bots = load_bots()
        self.assertGreaterEqual(len(bots), 50)  # evolution floor
        self.assertLessEqual(len(bots), 150)  # evolution cap
        self.assertEqual(len({b.name for b in bots}), len(bots))
        self.assertGreaterEqual(len({b.category for b in bots}), 10)
        for bot in bots:
            self.assertTrue(bot.purpose and bot.system_prompt)
            self.assertIn(bot.kind, {"chat", "code", "vision", "reasoning", "embedding"})
            self.assertIn(bot.tier, {"cheap", "strong"})
            self.assertGreater(bot.budget_tokens, 0)
        self.assertEqual(get_bot("security-auditor").tier, "strong")
        with self.assertRaises(ValueError):
            get_bot("no-such-bot")

    def test_bot_cli_dry_run(self):
        code = main(["bot", "code-reviewer", "review the login flow",
                     "--path", str(FIXTURE), "--dry-run"])
        self.assertEqual(code, 0)


class EvolutionTests(unittest.TestCase):
    def test_failing_bot_removed_winner_cloned_twice(self):
        from tokengraphrouter.bots import Bot
        from tokengraphrouter.evolve import evolve, score_bot
        good = Bot("good-bot", "Good", "Code Quality",
                   "Helps with reviewing code carefully.",
                   "You are Good. Be step-by-step, honest, smallest useful "
                   "answer first, never invent facts. " * 2,
                   kind="code", tier="cheap", budget_tokens=500)
        bad = Bot("bad-bot", "Bad", "Code Quality", "x", "do stuff",
                  kind="code", tier="strong", budget_tokens=5000)
        self.assertGreaterEqual(score_bot(good), 80)
        self.assertLess(score_bot(bad), 50)
        from tokengraphrouter.bots import load_bots
        population, report = evolve(load_bots() + [bad])
        names = [b.name for b in population]
        self.assertNotIn("bad-bot", names)
        self.assertTrue(report["cloned"])
        self.assertLessEqual(len(population), 150)

    def test_evolution_preserves_core_bots_at_cap(self):
        # Regression: cap-culling by score alone deleted strong-tier
        # originals (security-auditor etc.), failing the daily update.
        from tokengraphrouter.bots import load_bots
        from tokengraphrouter.evolve import evolve
        population, report = evolve(load_bots())
        names = {b.name for b in population}
        self.assertLessEqual(len(population), 150)
        for core in ("security-auditor", "model-picker",
                     "scaling-advisor", "disaster-recovery",
                     "pricing-advisor"):
            self.assertIn(core, names)

    def test_population_floor_and_cap_over_generations(self):
        from tokengraphrouter.bots import load_bots
        from tokengraphrouter.evolve import evolve
        population = load_bots()
        for _ in range(5):
            population, report = evolve(population)
            self.assertGreaterEqual(len(population), 50)
            self.assertLessEqual(len(population), 150)
            self.assertEqual(len({b.name for b in population}), len(population))


class ResearchTests(unittest.TestCase):
    def test_daily_report_and_bonus(self):
        from tokengraphrouter.bots import load_bots
        from tokengraphrouter.research import (generate_report,
                                              research_assignments,
                                              research_bonus, score_report)
        from tokengraphrouter.router import load_models
        bots = load_bots()
        report = generate_report(load_models(), bots)
        self.assertGreaterEqual(score_report(report), 80)
        self.assertTrue(research_assignments(bots))
        researcher = next(b for b in bots if b.name.startswith("researcher"))
        self.assertEqual(research_bonus(researcher, 90), 5)
        self.assertEqual(research_bonus(researcher, 50), 0)


class ClaudeIntegrationTests(unittest.TestCase):
    def test_claude_anthropic_routing(self):
        import os
        import unittest.mock
        from tokengraphrouter.router import load_models, route_chain
        models = load_models()
        claude = [m for m in models if m.provider == "anthropic"]
        self.assertTrue(claude)
        self.assertTrue(claude[0].supports("code"))
        with unittest.mock.patch.dict(os.environ,
                                      {"ANTHROPIC_API_KEY": "test"}):
            chain = route_chain("audit security architecture", models)
            self.assertIn(claude[0], chain)


class VideoPackTests(unittest.TestCase):
    def test_documentary_plan_reuses_research(self):
        from tokengraphrouter.video import cache_key, plan_video
        plan = plan_video("Sajek documentary", "documentary")
        stages = [s["stage"] for s in plan["stages"]]
        for expected in ("research", "fact-check", "script", "storyboard",
                         "voiceover", "captions", "packaging", "chapters",
                         "shorts", "polish"):
            self.assertIn(expected, stages)
        self.assertEqual(plan["research_cache_key"],
                         cache_key("Sajek documentary"))
        self.assertGreater(plan["estimated_saving_percent"], 50)
        strong = [s for s in plan["stages"] if s["tier"] == "strong"]
        self.assertEqual({s["stage"] for s in strong},
                         {"fact-check", "polish"})
        short = plan_video("Sajek", "short")
        self.assertNotIn("shorts", [s["stage"] for s in short["stages"]])


    def test_video_categories(self):
        from tokengraphrouter.video import CATEGORIES, plan_video
        for category in CATEGORIES:
            plan = plan_video("Test topic", "long", category)
            self.assertEqual(plan["category"], category)
            self.assertTrue(plan["continuity"])
        cartoon = plan_video("Cat cartoon", "short", "cartoon")
        self.assertIn("characters", [s["stage"] for s in cartoon["stages"]])
        military = plan_video("Army ranks", "long", "military")
        self.assertIn("accuracy", [s["stage"] for s in military["stages"]])
        with self.assertRaises(ValueError):
            plan_video("x", "long", "no-such-category")


    def test_section_bot_packs(self):
        from tokengraphrouter.video import (SECTIONS, all_video_bots,
                                            load_section_bots)
        self.assertEqual(len(SECTIONS), 8)
        for section in SECTIONS:
            bots = load_section_bots(section)
            self.assertEqual(len(bots), 50, section)
            self.assertEqual(len({b.name for b in bots}), 50)
        self.assertEqual(len(all_video_bots()), 400)
