#!/usr/bin/env python3
"""Refresh the model catalog from public sources.

Run daily by .github/workflows/daily-update.yml. It fetches OpenRouter's
public model list (no API key needed), picks the free models, and merges
them into tokengraphrouter/models.json:

- curated entries from other providers are kept as-is;
- OpenRouter entries are refreshed from the live list (free models first);
- the file is rewritten only when something actually changed.

Only catalog *data* is ever changed by this script. Code changes are never
made automatically; they go through a normal pull request reviewed by a
human.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
CATALOG_PATH = Path(__file__).resolve().parents[1] / "tokengraphrouter" / "models.json"
MAX_FREE_MODELS = 20


def fetch_openrouter_models(url: str = OPENROUTER_MODELS_URL) -> list[dict]:
    request = urllib.request.Request(
        url, headers={"User-Agent": "TokenGraphRouter catalog updater"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data.get("data", [])


def is_free(model: dict) -> bool:
    pricing = model.get("pricing") or {}
    try:
        return float(pricing.get("prompt", 1)) == 0 and \
            float(pricing.get("completion", 1)) == 0
    except (TypeError, ValueError):
        return str(model.get("id", "")).endswith(":free")


def openrouter_entries(models: list[dict]) -> list[dict]:
    free = [m for m in models if is_free(m) and m.get("id")]
    # Prefer larger context windows; deterministic order for stable diffs.
    free.sort(key=lambda m: (-(m.get("context_length") or 0), m["id"]))
    return [{
        "name": m["id"],
        "provider": "openrouter",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "tier": "cheap",
        "free": True,
        "kinds": ["chat", "code"],
    } for m in free[:MAX_FREE_MODELS]]


def merge_catalog(existing: list[dict], fetched: list[dict]) -> list[dict]:
    """Keep curated non-OpenRouter entries; refresh OpenRouter entries.

    A curated strong-tier OpenRouter entry is preserved so hard tasks keep
    a strong option even though the live list only adds free models.
    """
    kept = [m for m in existing if m.get("provider") != "openrouter"]
    strong = [m for m in existing
              if m.get("provider") == "openrouter" and m.get("tier") == "strong"]
    fresh = openrouter_entries(fetched)
    fresh_names = {m["name"] for m in fresh}
    merged = kept + fresh + [m for m in strong if m["name"] not in fresh_names]
    return merged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=str(CATALOG_PATH))
    parser.add_argument("--source-file",
                        help="read OpenRouter JSON from a file instead of the network")
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would change without writing")
    args = parser.parse_args(argv)

    catalog_path = Path(args.catalog)
    existing = json.loads(catalog_path.read_text(encoding="utf-8"))["models"]

    if args.source_file:
        fetched = json.loads(Path(args.source_file).read_text(
            encoding="utf-8")).get("data", [])
    else:
        try:
            fetched = fetch_openrouter_models()
        except Exception as exc:
            print(f"Could not fetch model list, catalog unchanged: {exc}",
                  file=sys.stderr)
            return 1
    if not fetched:
        print("Empty model list from source, catalog unchanged", file=sys.stderr)
        return 1

    merged = merge_catalog(existing, fetched)
    if merged == existing:
        print("Catalog already up to date; no changes.")
        return 0

    old_names = {m["name"] for m in existing}
    new_names = {m["name"] for m in merged}
    print(f"Catalog update: {len(existing)} -> {len(merged)} models; "
          f"added {sorted(new_names - old_names)}, "
          f"removed {sorted(old_names - new_names)}")
    if args.dry_run:
        print("Dry run: not writing.")
        return 0
    catalog_path.write_text(
        json.dumps({"models": merged}, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {catalog_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
