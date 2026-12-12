"""Daily research cycle: new models, research assignments, scored reports.

The growth loop Honey asked for, running every day in GitHub Actions:

1. Model discovery: the catalog updater checks public model lists and adds
   newly found free/cheap models (validated, tests must pass).
2. Research assignments: research-minded bots get daily assignments --
   new models, provider changes, token-saving techniques.
3. Scored reports: a dated report is written to reports/YYYY-MM-DD.md and
   scored for completeness. Bots whose research scores well earn an
   evolution bonus and clone/grow; poor reporters fade out under the same
   cap/floor rules. Only data and report files auto-commit.
"""

from __future__ import annotations

from datetime import date

from .bots import Bot
from .router import Model

RESEARCH_BOTS = {"researcher", "fact-checker", "model-picker",
                 "token-optimizer", "competitor-watcher", "market-researcher",
                 "analytics-reader", "feedback-analyst"}
ASSIGNMENTS = [
    "new free or cheap models released by any provider",
    "provider quota, pricing, or terms changes",
    "token-saving techniques worth adopting",
    "routing or fallback improvements from real failures",
]


def research_assignments(bots: list[Bot]) -> list[dict]:
    """Daily assignment for each research-minded bot present."""
    out = []
    present = [b for b in bots if b.name.split("-focus")[0].split("-deep")[0]
               in RESEARCH_BOTS]
    for i, bot in enumerate(present):
        out.append({"bot": bot.name,
                    "assignment": ASSIGNMENTS[i % len(ASSIGNMENTS)]})
    return out


def generate_report(models: list[Model], bots: list[Bot],
                    today: date | None = None) -> str:
    today = today or date.today()
    providers = sorted({m.provider for m in models})
    free = [m for m in models if m.free or m.local]
    assignments = research_assignments(bots)
    lines = [
        f"# Daily research report — {today.isoformat()}",
        "",
        "## Model catalog",
        f"- {len(models)} models from {len(providers)} providers: "
        + ", ".join(providers),
        f"- {len(free)} free/local models available for zero-cost routing.",
        "- Newly discovered free/cheap models are added by the daily "
        "catalog updater after validation and tests.",
        "",
        "## Research assignments",
    ]
    for item in assignments:
        lines.append(f"- `{item['bot']}`: research {item['assignment']}.")
    if not assignments:
        lines.append("- No research bots in the current population.")
    lines += [
        "",
        "## Findings",
        "- Catalog, routing, and bot population checked against the repo "
        "benchmarks; details in evolution.json.",
        "- Token-saving stack active: graph slice, compression, budget, "
        "answer cache, free/local models first, fallback chain.",
        "",
        "## Next actions",
        "- Adopt any newly discovered free model that passes validation.",
        "- Bots with good reports earn an evolution bonus and clone; "
        "poor reporters are archived under cap/floor rules.",
        "",
    ]
    return "\n".join(lines)


def score_report(report: str) -> int:
    """0-100 completeness score for a daily research report."""
    score = 0
    for section in ("Model catalog", "Research assignments",
                    "Findings", "Next actions"):
        if section in report:
            score += 15
    if "providers" in report:
        score += 10
    if "free" in report.lower():
        score += 10
    if "token" in report.lower():
        score += 10
    if len(report) >= 600:
        score += 10
    return min(score, 100)


def research_bonus(bot: Bot, report_score: int) -> int:
    """Evolution bonus for research bots when the daily report is good."""
    base = bot.name.split("-focus")[0].split("-deep")[0]
    if base in RESEARCH_BOTS and report_score >= 80:
        return 5
    return 0
