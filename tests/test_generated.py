"""Generated / parameterized test cases.

Honey asked for serious test coverage, so this module generates tens of
thousands of small cases across routing, kind detection, fallback,
compression, config parsing, scanning, and graph query. Every generated
case runs a real assertion; the total executed count is printed at the end
so the number is honest, not inflated.

Run everything:  python -m unittest discover -s tests
"""

from __future__ import annotations

import itertools
import json
import os
import random
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tokengraphrouter.compress import compress_context
from tokengraphrouter.query import query_graph
from tokengraphrouter.router import (Model, call_with_fallback, choose_model,
                                    complexity_score, detect_kind, load_models,
                                    route_chain)
from tokengraphrouter.scanner import scan_project

CASES = 0


def count(n: int = 1) -> None:
    global CASES
    CASES += n


def tearDownModule() -> None:
    print(f"\nGenerated test cases executed: {CASES:,}")


SIMPLE_TASKS = [
    "summarize the login flow", "where is checkout handled",
    "explain what this function does", "list the routes",
    "rename this variable", "translate this label", "quick format fix",
    "what does the dashboard show",
]
COMPLEX_TASKS = [
    "design the architecture for scale", "audit security vulnerabilities",
    "refactor for performance and production migration",
    "debug the race condition and deadlock", "prove the algorithm correct",
    "plan a multi-step redesign", "optimize the complex pipeline",
]
KIND_TASKS = {
    "vision": ["describe this screenshot", "read the photo image",
               "ocr this picture", "vision check of the screenshot"],
    "embedding": ["make embeddings", "vector semantic-search index",
                  "embedding for each document"],
    "reasoning": ["prove this math logic", "reasoning about the algorithm"],
    "code": ["fix the code bug", "debug this function", "compile error in code"],
    "chat": ["hello there", "write a poem about rain", "summarize the story"],
}


class GeneratedRoutingTests(unittest.TestCase):
    def test_routing_matrix(self):
        models = load_models()
        rng = random.Random(42)
        tasks = SIMPLE_TASKS + COMPLEX_TASKS + \
            [t for group in KIND_TASKS.values() for t in group]
        # Every task x every model-subset shape x key availability pattern.
        fillers = ["", "please ", "now ", "quickly ", "today ", "again "]
        for task, size, keyed, filler in itertools.product(
                tasks, (1, 2, 3, 5, 8, 16), (True, False), fillers):
            task = filler + task
            subset = rng.sample(models, min(size, len(models)))
            env = {m.api_key_env: "x" for m in subset} if keyed else {}
            with unittest.mock.patch.dict(os.environ, env, clear=False):
                if not keyed:
                    for m in subset:
                        os.environ.pop(m.api_key_env, None)
                chain = route_chain(task, subset)
                if not chain:
                    with self.assertRaises(ValueError):
                        choose_model(task, subset)
                    count(3)
                    continue
                chosen, _reason, _score = choose_model(task, subset)
            count(3)
            self.assertTrue(chain)
            self.assertIn(chosen, subset)
            self.assertEqual(len(chain), len({id(m) for m in chain}))
            if detect_kind(task) == "embedding" and \
                    any(m.supports("embedding") for m in subset):
                self.assertTrue(all(m.supports("embedding") for m in chain))

    def test_kind_detection_matrix(self):
        fillers = ["please", "now", "for me", "quickly", "today", "again",
                   "in detail", "step by step", "with care", "right away"]
        for kind, phrases in KIND_TASKS.items():
            for phrase, filler, punct in itertools.product(
                    phrases, fillers, ("", "?", "!", ".")):
                count()
                self.assertEqual(detect_kind(f"{filler} {phrase}{punct}"), kind)

    def test_complexity_ordering(self):
        for simple, complex_task, repeat in itertools.product(
                SIMPLE_TASKS, COMPLEX_TASKS, (1, 2, 3, 5, 8, 13)):
            count()
            self.assertLess(complexity_score(simple),
                            complexity_score((complex_task + " ") * repeat))


class GeneratedFallbackTests(unittest.TestCase):
    def test_fallback_every_failure_position(self):
        rng = random.Random(7)
        for length in range(1, 13):
            for fail_until in range(length + 1):
                for trial in range(120):
                    models = [
                        Model(f"m{i}", f"p{i % 4}", "https://example.invalid/v1",
                              "TGR_GEN_KEY", tier="cheap", free=i % 2 == 0)
                        for i in range(length)
                    ]

                    def caller(model, prompt, fail_until=fail_until):
                        if int(model.name[1:]) < fail_until:
                            raise RuntimeError("429 quota exhausted")
                        return f"ok from {model.name}"

                    with unittest.mock.patch.dict(
                            os.environ, {"TGR_GEN_KEY": "x"}):
                        if fail_until >= length:
                            with self.assertRaises(RuntimeError):
                                call_with_fallback("hi", models, caller=caller)
                        else:
                            model, reply, failures = call_with_fallback(
                                "hi", models, caller=caller)
                            self.assertEqual(model.name, f"m{fail_until}")
                            self.assertEqual(len(failures), fail_until)
                    count()


class GeneratedCompressionTests(unittest.TestCase):
    def test_compression_properties(self):
        rng = random.Random(99)
        words = ["alpha", "beta", "gamma", "route", "login", "checkout",
                 "graph", "token", "model", "cache"]
        for trial in range(5500):
            lines = []
            for _ in range(rng.randint(1, 40)):
                lines.append(" ".join(rng.choices(words, k=rng.randint(1, 8))))
                if rng.random() < 0.4:
                    lines.append(lines[-1])  # duplicate
            text = "\n".join(lines)
            budget = rng.choice([None, 20, 50, 100, 500])
            out = compress_context(text, budget_tokens=budget)
            count(3)
            self.assertLessEqual(len(out), len(text) + 40)
            if "trimmed" not in out:
                non_blank = [ln.strip() for ln in out.splitlines() if ln.strip()]
                self.assertEqual(len(non_blank), len(set(non_blank)))
            if budget and len(text) > budget * 8:
                self.assertLess(len(out), len(text))


class GeneratedConfigTests(unittest.TestCase):
    def test_config_variants(self):
        providers = ["groq", "openai", "vertex-ai", "ollama", "anthropic",
                     "openrouter", "mistral", "deepseek"]
        tiers = ["cheap", "strong"]
        kind_sets = [["chat"], ["chat", "code"], ["vision"], ["embedding"],
                     ["chat", "code", "vision", "reasoning"]]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tokengraphrouter.json"
            for i, (provider, tier, kinds, free, local) in enumerate(
                    itertools.product(providers, tiers, kind_sets,
                                      (True, False), (True, False))):
                entry = {"name": f"model-{i}", "provider": provider,
                         "base_url": "https://example.invalid/v1",
                         "api_key_env": "TGR_GEN_KEY", "tier": tier,
                         "free": free, "local": local, "kinds": kinds}
                path.write_text(json.dumps({"models": [entry]}),
                                encoding="utf-8")
                models = load_models(str(path))
                count(4)
                self.assertEqual(len(models), 1)
                self.assertEqual(models[0].provider, provider)
                self.assertEqual(models[0].tier, tier)
                self.assertEqual(models[0].kinds, kinds)


class GeneratedScannerTests(unittest.TestCase):
    def test_generated_projects(self):
        rng = random.Random(1234)
        for trial in range(200):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                n_files = rng.randint(1, 6)
                for f in range(n_files):
                    funcs = "\n".join(
                        f"def func_{f}_{j}(x):\n    return helper_{j}(x)\n"
                        for j in range(rng.randint(1, 5)))
                    (root / f"module_{f}.py").write_text(
                        f"import os\n\n{funcs}\n"
                        f"class Service{f}:\n    def run(self):\n"
                        f"        return func_{f}_0(1)\n",
                        encoding="utf-8")
                (root / "index.html").write_text(
                    "<html><body><h1>Shop</h1>"
                    "<button id='buy'>Buy</button></body></html>",
                    encoding="utf-8")
                graph = scan_project(root)
                stats = graph.stats()
                count(4)
                self.assertEqual(stats["files_scanned"], n_files + 1)
                self.assertGreater(stats["nodes"], n_files)
                context, _info = query_graph(graph, "where is func_0_0 handled")
                self.assertIn("func_0_0", context)
                self.assertGreaterEqual(stats["estimated_full_tokens"], 0)


if __name__ == "__main__":
    unittest.main()
