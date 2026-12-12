#!/usr/bin/env python3
"""Daily bot evolution: benchmark, remove failures, clone winners.

Run by .github/workflows/daily-update.yml. Writes only catalog data
(tokengraphrouter/bots.json + evolution.json); code is never auto-changed.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tokengraphrouter.evolve import run_evolution

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="write the new catalog and history")
    args = parser.parse_args()
    report = run_evolution(apply=args.apply)
    print(json.dumps(report, indent=2))
