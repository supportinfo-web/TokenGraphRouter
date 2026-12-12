"""TokenGraphRouter command line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .graph import estimate_tokens
from .query import load_or_build_graph, query_graph
from .router import call_model, choose_model, example_config, load_models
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

    context = ""
    if args.path:
        graph = load_or_build_graph(args.path)
        context, _info = query_graph(graph, args.task)
    prompt = (context + "\nTask: " + args.task) if context else args.task

    print(f"Chosen model: {model.name} ({model.provider}, {model.tier} tier)")
    print(f"Why: {reason}")
    print(f"Prompt size: ~{estimate_tokens(prompt)} tokens")
    if args.dry_run or not model.has_key:
        if not model.has_key and not args.dry_run:
            print(f"Note: {model.api_key_env} is not set, so nothing was sent. "
                  "Showing the prompt that would be sent:")
        print("\n--- prompt that would be sent ---")
        print(prompt)
        return 0
    print("\n--- model reply ---")
    print(call_model(model, prompt))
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
    route.add_argument("--dry-run", action="store_true",
                       help="print the chosen model and prompt without calling any API")
    route.set_defaults(func=cmd_route)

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
