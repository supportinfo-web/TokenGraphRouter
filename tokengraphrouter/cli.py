"""TokenGraphRouter command line interface."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import __version__
from .bots import get_bot, load_bots
from .evolve import run_evolution
from .video import SECTIONS, all_video_bots, load_section_bots, plan_video
from .compress import compress_context
from .graph import estimate_tokens
from .query import load_or_build_graph, query_graph
from .router import (call_with_fallback, choose_model, example_config,
                     detect_kind, load_models, route_chain)
from .scanner import scan_project


def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.path)
    graph = scan_project(root)
    out_dir = Path(args.out) if args.out else root / "tokengraphrouter-out"
    graph_path = out_dir / "graph.json"
    report_path = out_dir / "GRAPH_REPORT.md"
    graph.save(graph_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(graph.report_markdown(), encoding="utf-8")
    stats = graph.stats()
    print(f"Scanned {stats['files_scanned']} files: "
          f"{stats['nodes']} nodes, {stats['edges']} edges")
    print(f"Estimated tokens: graph map ~{stats['estimated_graph_tokens']:,} vs "
          f"reading everything ~{stats['estimated_full_tokens']:,} "
          f"({stats['estimated_saving_percent']}% less)")
    print(f"Wrote {graph_path}")
    print(f"Wrote {report_path}")
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    graph = load_or_build_graph(args.path)
    context, _info = query_graph(graph, args.question, limit=args.limit)
    print(context, end="")
    return 0


def cmd_route(args: argparse.Namespace) -> int:
    models = load_models(args.config)
    model, reason, _score = choose_model(args.task, models)
    chain = route_chain(args.task, models)

    context = ""
    if args.path:
        graph = load_or_build_graph(args.path)
        context, _info = query_graph(graph, args.task)
    if context:
        context = compress_context(context, budget_tokens=args.budget)
    prompt = (context + "\nTask: " + args.task) if context else args.task

    print(f"Chosen model: {model.name} ({model.provider}, {model.tier} tier)")
    print(f"Why: {reason}")
    print("Fallback chain: " + " -> ".join(
        f"{m.name} ({m.provider})" for m in chain))
    print(f"Task kind: {detect_kind(args.task)}")
    print(f"Prompt size: ~{estimate_tokens(prompt)} tokens"
          + (f" (budget {args.budget})" if args.budget else ""))
    if args.dry_run or not any(m.has_key for m in chain):
        if not any(m.has_key for m in chain) and not args.dry_run:
            print("Note: no API key is set for any model in the chain, so "
                  "nothing was sent. Showing the prompt that would be sent:")
        print("\n--- prompt that would be sent ---")
        print(prompt)
        return 0
    cache_path = Path.home() / ".cache" / "tokengraphrouter" / "cache.json"
    cache_key = hashlib.sha256(
        (model.tier + "\n" + prompt).encode("utf-8")).hexdigest()
    cache = {}
    if not args.no_cache and cache_path.is_file():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except ValueError:
            cache = {}
    if cache_key in cache:
        print("\n--- cached reply (0 tokens spent) ---")
        print(cache[cache_key]["reply"])
        return 0
    try:
        answered, reply, failures = call_with_fallback(prompt, chain)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    for failure in failures:
        print(f"Fallback: {failure} -- trying next model")
    print(f"\n--- reply from {answered.name} ({answered.provider}) ---")
    print(reply)
    if not args.no_cache:
        cache[cache_key] = {"model": answered.name, "reply": reply}
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    return 0


def cmd_bots(args: argparse.Namespace) -> int:
    bots = load_bots()
    if args.category:
        bots = [b for b in bots if b.category.lower() == args.category.lower()]
    print(f"{len(bots)} bots")
    current = None
    for bot in bots:
        if bot.category != current:
            current = bot.category
            print(f"\n{current}:")
        print(f"- {bot.name}: {bot.purpose} [{bot.kind}, {bot.tier}]")
    return 0


def cmd_bot(args: argparse.Namespace) -> int:
    try:
        bot = get_bot(args.name)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Bot: {bot.title} ({bot.category}) -- {bot.purpose}")
    route_args = argparse.Namespace(
        task=f"{bot.system_prompt}\n\nTask: {args.task}",
        path=args.path, config=args.config,
        budget=args.budget or bot.budget_tokens,
        no_cache=args.no_cache, dry_run=args.dry_run)
    return cmd_route(route_args)


def cmd_evolve(args: argparse.Namespace) -> int:
    report = run_evolution(apply=args.apply)
    print(f"Generation {report['generation']}: "
          f"{report['population_before']} -> {report['population_after']} bots")
    print(f"Removed: {len(report['removed'])}, cloned: {len(report['cloned'])}")
    print("Leaderboard:")
    for entry in report["leaderboard"]:
        print(f"- {entry['name']}: {entry['score']}")
    if not args.apply:
        print("Dry run: catalog not changed (use --apply to write).")
    return 0


def cmd_video(args: argparse.Namespace) -> int:
    try:
        plan = plan_video(args.topic, args.format, args.category)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Video plan: {plan['topic']} ({plan['format']}, "
          f"~{plan['minutes']} min, {plan['script_chunks']} script chunks, "
          f"{plan['shorts']} Shorts)")
    print(f"Category: {plan['category']} -- {plan['continuity']}")
    print(f"Research cache key: {plan['research_cache_key']} "
          "(research once, reuse everywhere)")
    for stage in plan["stages"]:
        print(f"- {stage['stage']}: bot {stage['bot']}, {stage['tier']} tier, "
              f"budget {stage['budget_tokens']} tokens -- {stage['purpose']}")
    print(f"Planned budget: ~{plan['planned_budget_tokens']:,} tokens vs "
          f"naive ~{plan['naive_estimate_tokens']:,} "
          f"({plan['estimated_saving_percent']}% less)")
    return 0


def cmd_video_bots(args: argparse.Namespace) -> int:
    if args.section:
        bots = load_section_bots(args.section)
        print(f"{len(bots)} bots in section {args.section} "
              f"(cap 60, floor 25 per section)")
        for bot in bots:
            print(f"- {bot.name}: {bot.purpose}")
    else:
        total = 0
        for section in SECTIONS:
            count = len(load_section_bots(section))
            total += count
            print(f"{section}: {count} bots")
        print(f"Total video bots: {total}")
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    models = load_models(args.config)
    providers = sorted({m.provider for m in models})
    print(f"{len(models)} models from {len(providers)} providers: "
          + ", ".join(providers))
    for m in models:
        key = "key set" if m.has_key else f"set {m.api_key_env}"
        free = ", free tier" if m.free else ""
        print(f"- {m.name} ({m.provider}, {m.tier} tier{free}) [{key}]")
    return 0


def cmd_init_config(args: argparse.Namespace) -> int:
    target = Path(args.path)
    if target.exists() and not args.force:
        print(f"{target} already exists; use --force to overwrite", file=sys.stderr)
        return 1
    target.write_text(example_config(), encoding="utf-8")
    print(f"Wrote {target}")
    print("Edit the model list, then set the API key environment variables it names. "
          "Never put keys in the config file.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tokengraphrouter",
        description="Turn a codebase into a tiny map, then send only the "
                    "relevant slice to the cheapest capable model.",
    )
    parser.add_argument("--version", action="version", version=f"tokengraphrouter {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan a project and write graph.json + GRAPH_REPORT.md")
    scan.add_argument("path", nargs="?", default=".")
    scan.add_argument("--out", help="output directory (default: <path>/tokengraphrouter-out)")
    scan.set_defaults(func=cmd_scan)

    query = sub.add_parser("query", help="print only the graph slice relevant to a question")
    query.add_argument("path")
    query.add_argument("question")
    query.add_argument("--limit", type=int, default=30)
    query.set_defaults(func=cmd_query)

    route = sub.add_parser("route", help="pick a model for a task (cheap first)")
    route.add_argument("task")
    route.add_argument("--path", help="project path; adds the relevant graph slice as context")
    route.add_argument("--config", help="path to tokengraphrouter.json model config")
    route.add_argument("--budget", type=int,
                       help="token budget for graph context (compresses to fit)")
    route.add_argument("--no-cache", action="store_true",
                       help="do not read or write the answer cache")
    route.add_argument("--dry-run", action="store_true",
                       help="print the chosen model and prompt without calling any API")
    route.set_defaults(func=cmd_route)

    bots_cmd = sub.add_parser("bots", help="list the 100 built-in specialist bots")
    bots_cmd.add_argument("--category", help="only this category")
    bots_cmd.set_defaults(func=cmd_bots)

    bot_cmd = sub.add_parser("bot", help="run a specialist bot through the router")
    bot_cmd.add_argument("name", help="bot name, e.g. code-reviewer")
    bot_cmd.add_argument("task")
    bot_cmd.add_argument("--path", help="project path; adds graph slice context")
    bot_cmd.add_argument("--config", help="path to tokengraphrouter.json")
    bot_cmd.add_argument("--budget", type=int, help="token budget override")
    bot_cmd.add_argument("--no-cache", action="store_true")
    bot_cmd.add_argument("--dry-run", action="store_true")
    bot_cmd.set_defaults(func=cmd_bot)

    evolve_cmd = sub.add_parser(
        "evolve", help="benchmark bots: remove failures, clone winners")
    evolve_cmd.add_argument("--apply", action="store_true",
                            help="write the new catalog and history")
    evolve_cmd.set_defaults(func=cmd_evolve)

    video_cmd = sub.add_parser(
        "video", help="plan a documentary/long/short video with low tokens")
    video_cmd.add_argument("topic")
    video_cmd.add_argument("--format", default="documentary",
                           choices=["documentary", "long", "short"])
    video_cmd.add_argument("--category", default="general",
                           choices=["general", "documentary", "cartoon",
                                    "3d-animation", "web-series",
                                    "biography", "military"])
    video_cmd.set_defaults(func=cmd_video)

    vb_cmd = sub.add_parser("video-bots",
                            help="list per-section video bots (50 each)")
    vb_cmd.add_argument("--section", choices=SECTIONS)
    vb_cmd.set_defaults(func=cmd_video_bots)

    models_cmd = sub.add_parser(
        "models", help="list the model/provider catalog and key status")
    models_cmd.add_argument("--config", help="path to tokengraphrouter.json model config")
    models_cmd.set_defaults(func=cmd_models)

    init = sub.add_parser("init-config", help="write an example tokengraphrouter.json")
    init.add_argument("path", nargs="?", default="tokengraphrouter.json")
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init_config)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
