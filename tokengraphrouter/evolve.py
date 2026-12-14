"""Bot evolution: daily benchmark, failing bots removed, winners cloned.

Every day the workflow benchmarks each bot profile against the repo itself:
routing tasks for its kind, prompt-quality checks, budget sanity, and graph
queries. Then natural selection applies, with hard safety rails:

- bots scoring below FAIL_THRESHOLD are removed from the active catalog
  (archived in the history file, never silently lost);
- bots scoring at or above CLONE_THRESHOLD clone into two variants with
  small mutations (sharper prompt focus, tuned token budget);
- population is capped (MAX_POPULATION) and floored (MIN_POPULATION), so
  one bad day can neither explode the catalog nor wipe it out;
- every generation is recorded in evolution.json (leaderboard + history).

Only catalog data changes automatically, and only after tests pass.
Code changes always go through a human-reviewed pull request.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from .bots import Bot, load_bots
from .research import generate_report, research_bonus, score_report
from .router import detect_kind, load_models, route_chain

FAIL_THRESHOLD = 50
CLONE_THRESHOLD = 80
MAX_POPULATION = 150
MAX_PARENTS_PER_GENERATION = 10
MIN_POPULATION = 50

# Benchmark tasks per kind: a bot should route sensibly for its own kind.
KIND_TASKS = {
    "chat": ["summarize the story", "write a friendly reply"],
    "code": ["debug this function code", "fix the code bug"],
    "vision": ["describe this screenshot image", "read the photo"],
    "reasoning": ["prove this math logic", "reasoning about the algorithm"],
    "embedding": ["make embeddings for semantic-search", "vector embedding index"],
}
PROMPT_ESSENTIALS = ("step-by-step", "honest", "smallest useful", "never invent")

# Clone variants created by clone_bot(): "<parent>-focus" / "<parent>-deep",
# with a numeric suffix when the plain name was already taken.
_CLONE_SUFFIX = re.compile(r"-(?:focus|deep)\d*$")


def _is_clone_variant(name: str) -> bool:
    return bool(_CLONE_SUFFIX.search(name))


def score_bot(bot: Bot, models=None) -> int:
    """Deterministic 0-100 benchmark score for one bot profile."""
    models = models if models is not None else load_models()
    score = 0
    # Prompt quality (40): essentials present + reasonable length.
    prompt = bot.system_prompt.lower()
    score += 8 * sum(1 for phrase in PROMPT_ESSENTIALS if phrase in prompt)
    if 120 <= len(bot.system_prompt) <= 600:
        score += 8
    # Purpose clarity (10).
    if bot.purpose and len(bot.purpose) >= 15:
        score += 10
    # Routing fitness (30): its kind tasks detect correctly and a model
    # in the catalog can actually serve them.
    tasks = KIND_TASKS.get(bot.kind, KIND_TASKS["chat"])
    for task in tasks:
        if detect_kind(task) == bot.kind:
            score += 10
        chain = route_chain(task, models, kind=bot.kind)
        if chain and any(m.supports(bot.kind) for m in chain):
            score += 5
    # Budget efficiency (20): leaner bots score higher, wasteful ones less.
    if 150 <= bot.budget_tokens <= 1500:
        score += max(0, round(20 * (1 - (bot.budget_tokens - 150) / 1350)))
    # Cheap-tier bots are more token-efficient by default.
    if bot.tier == "cheap":
        score += 5
    return min(score, 100)


def clone_bot(bot: Bot, existing_names: set[str]) -> list[Bot]:
    """Two mutated variants of a successful bot."""
    variants = []
    mutations = [
        ("focus", " Focus on the single most valuable next action first.",
         max(300, int(bot.budget_tokens * 0.8))),
        ("deep", " Go deeper: show alternatives, trade-offs, and risks.",
         min(1500, int(bot.budget_tokens * 1.25))),
    ]
    for suffix, extra, budget in mutations:
        name = f"{bot.name}-{suffix}"
        counter = 2
        while name in existing_names:
            name = f"{bot.name}-{suffix}{counter}"
            counter += 1
        existing_names.add(name)
        variant = copy.deepcopy(bot)
        variant.name = name
        variant.title = f"{bot.title} ({suffix.title()})"
        variant.system_prompt = bot.system_prompt + extra
        variant.budget_tokens = budget
        variants.append(variant)
    return variants


def evolve(bots: list[Bot], models=None) -> tuple[list[Bot], dict]:
    """One generation of selection. Returns (new population, report)."""
    models = models if models is not None else load_models()
    report_score = score_report(generate_report(models, bots))
    scored = sorted(((min(100, score_bot(b, models)
                           + research_bonus(b, report_score)), b)
                     for b in bots),
                    key=lambda pair: -pair[0])
    survivors: list[Bot] = []
    removed: list[dict] = []
    for score, bot in scored:
        if score < FAIL_THRESHOLD and len(scored) - len(removed) > MIN_POPULATION:
            removed.append({"name": bot.name, "score": score})
        else:
            survivors.append(bot)
    # Winners clone into two, until the population cap is reached.
    names = {b.name for b in survivors}
    cloned: list[dict] = []
    population = list(survivors)
    score_of = {b.name: s for s, b in scored}
    parents = 0
    for bot in survivors:  # survivors are sorted best-first
        if parents >= MAX_PARENTS_PER_GENERATION:
            break
        if score_of[bot.name] >= CLONE_THRESHOLD:
            parents += 1
            for variant in clone_bot(bot, names):
                population.append(variant)
                cloned.append({"from": bot.name, "new": variant.name,
                               "score": score_of[bot.name]})
    # Survival of the fittest: if cloning pushed past the cap, the weakest
    # are archived out so the population keeps improving instead of freezing.
    # Clone variants are culled before original/core bots: strong-tier
    # originals score lower than cheap clones (no cheap-tier bonus, larger
    # budgets), so pure score ranking deleted core bots such as
    # security-auditor and broke the catalog every daily run.
    if len(population) > MAX_POPULATION:
        excess = len(population) - MAX_POPULATION
        cull_order = sorted(
            population,
            key=lambda b: (not _is_clone_variant(b.name),
                           score_bot(b, models)))
        culled_names = set()
        for culled in cull_order[:excess]:
            culled_names.add(culled.name)
            removed.append({"name": culled.name,
                            "score": score_bot(culled, models),
                            "reason": "outcompeted"})
        ranked = sorted(population, key=lambda b: -score_bot(b, models))
        population = [b for b in ranked if b.name not in culled_names]
    report = {
        "population_before": len(bots),
        "population_after": len(population),
        "removed": removed,
        "cloned": cloned,
        "leaderboard": [{"name": b.name, "score": s} for s, b in scored[:10]],
    }
    return population, report


def run_evolution(apply: bool = False) -> dict:
    """Benchmark all bots; optionally write the new catalog + history."""
    bots = load_bots()
    population, report = evolve(bots)
    history_path = Path(__file__).with_name("evolution.json")
    history = {"generation": 0, "generations": []}
    if history_path.is_file():
        try:
            history = json.loads(history_path.read_text(encoding="utf-8"))
        except ValueError:
            pass
    report = {"generation": history.get("generation", 0) + 1, **report}
    if apply:
        bots_path = Path(__file__).with_name("bots.json")
        bots_path.write_text(json.dumps(
            {"bots": [vars(b) for b in population]}, indent=2) + "\n",
            encoding="utf-8")
        history["generation"] = report["generation"]
        history["generations"] = (history.get("generations", []) + [report])[-90:]
        history_path.write_text(json.dumps(history, indent=2) + "\n",
                                encoding="utf-8")
    return report
