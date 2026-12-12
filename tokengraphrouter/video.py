"""Video Production pack: documentary, long, and short video pipelines.

Documentary/video work is where AI agents burn millions of tokens:
researching the same topic again for the script, again for the shorts,
again for titles. This pack fixes that with one cached research core
reused across every output, chunked script generation, cheap models for
drafts, and a strong model only for final polish.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .bots import Bot

FORMATS = {
    "documentary": {"minutes": 20, "chunks": 10, "shorts": 5},
    "long": {"minutes": 10, "chunks": 5, "shorts": 3},
    "short": {"minutes": 1, "chunks": 1, "shorts": 0},
}

# stage -> (bot, tier, budget tokens, purpose)
STAGES = [
    ("research", "researcher", "cheap", 900,
     "Research the topic ONCE; cache the fact core for every later stage."),
    ("fact-check", "fact-checker", "strong", 700,
     "Verify dates, names, numbers before they enter the script."),
    ("script", "youtube-script", "cheap", 800,
     "Hook in the first 20 seconds, then chunked scenes from the fact core."),
    ("storyboard", "thumbnail-brief", "cheap", 500,
     "Scene list: visual, narration line, on-screen text per scene."),
    ("voiceover", "youtube-script", "cheap", 500,
     "Narration script with pauses and emphasis marked."),
    ("captions", "translator", "cheap", 400,
     "Captions/subtitles from the final narration, no re-research."),
    ("packaging", "title-maker", "cheap", 400,
     "Title, thumbnail brief, description, tags, SEO from the fact core."),
    ("chapters", "summarizer", "cheap", 300,
     "Chapter timestamps from the scene list."),
    ("shorts", "social-writer", "cheap", 500,
     "Cut-down Shorts scripts reusing the same fact core and hook."),
    ("polish", "code-reviewer", "strong", 700,
     "Final polish pass only: strong model, small input, big quality."),
]


# Category templates: extra stage + continuity rule per video kind.
CATEGORIES = {
    "documentary": {
        "extra_stage": ("archive", "researcher", "cheap", 500,
                        "Archive footage/photo list with sources and rights."),
        "continuity": "Fact core + source list shared across every part.",
    },
    "cartoon": {
        "extra_stage": ("characters", "thumbnail-brief", "cheap", 600,
                        "Character sheets: fixed look, voice, catchphrases "
                        "reused in every scene prompt for consistency."),
        "continuity": "Character/style bible cached; scene prompts only "
                      "reference it, never re-describe characters.",
    },
    "3d-animation": {
        "extra_stage": ("scene-prompts", "thumbnail-brief", "cheap", 700,
                        "3D scene prompts: camera, lighting, character "
                        "consistency tokens per shot."),
        "continuity": "Style + character bible cached across all shots.",
    },
    "web-series": {
        "extra_stage": ("episode-arc", "youtube-script", "cheap", 600,
                        "Episode arc, cliffhanger, continuity bible "
                        "(who knows what, open threads)."),
        "continuity": "Series bible cached; each episode loads only its "
                      "slice, so tokens stay flat as the series grows.",
    },
    "biography": {
        "extra_stage": ("timeline", "fact-checker", "strong", 600,
                        "Life timeline with verified dates and turning "
                        "points; no invented events."),
        "continuity": "Verified timeline is the single fact core.",
    },
    "military": {
        "extra_stage": ("accuracy", "fact-checker", "strong", 600,
                        "Ranks, units, battles, equipment accuracy check "
                        "against the fact core."),
        "continuity": "Rank/equipment reference cached and reused.",
    },
    "general": {"extra_stage": None,
                "continuity": "Fact core shared across outputs."},
}


def cache_key(topic: str) -> str:
    """One research cache key per topic, reused by long video + Shorts."""
    return hashlib.sha256(topic.strip().lower().encode()).hexdigest()[:16]


def plan_video(topic: str, fmt: str = "documentary",
               category: str = "general") -> dict:
    if fmt not in FORMATS:
        raise ValueError(f"unknown format '{fmt}'; use {sorted(FORMATS)}")
    if category not in CATEGORIES:
        raise ValueError(f"unknown category '{category}'; "
                         f"use {sorted(CATEGORIES)}")
    spec = FORMATS[fmt]
    stages = []
    for name, bot, tier, budget, purpose in STAGES:
        if name == "shorts" and spec["shorts"] == 0:
            continue
        stages.append({"stage": name, "bot": bot, "tier": tier,
                       "budget_tokens": budget, "purpose": purpose})
    extra = CATEGORIES[category]["extra_stage"]
    if extra:
        name, bot, tier, budget, purpose = extra
        stages.insert(2, {"stage": name, "bot": bot, "tier": tier,
                          "budget_tokens": budget, "purpose": purpose})
    planned = sum(s["budget_tokens"] for s in stages)
    # Naive agent flow re-researches per output (long + each Short) and
    # sends full context every time: roughly 6x the planned budget.
    naive = planned * (2 + spec["shorts"])
    return {
        "topic": topic, "format": fmt, "category": category,
        "continuity": CATEGORIES[category]["continuity"], "minutes": spec["minutes"],
        "script_chunks": spec["chunks"], "shorts": spec["shorts"],
        "research_cache_key": cache_key(topic),
        "stages": stages,
        "planned_budget_tokens": planned,
        "naive_estimate_tokens": naive,
        "estimated_saving_percent": round(100 * (1 - planned / naive), 1),
        "rules": [
            "Research once, cache the fact core, reuse for script, "
            "captions, packaging, chapters, and every Short.",
            "Generate the script in chunks from the fact core; never "
            "resend the whole research each time.",
            "Cheap/free models for drafts; strong model only for "
            "fact-check and final polish.",
            "Keep a graph/map of project assets (scenes, clips, audio) "
            "and query slices instead of reloading everything.",
        ],
    }


# Per-section bot packs: 50 specialist bots per video section, separate
# file per section. Evolution caps apply per section so the system cannot
# crash from bot growth: cap 60, floor 25, per section.
SECTION_CAP = 60
SECTION_FLOOR = 25
SECTIONS = ["documentary", "long-video", "short-video", "cartoon",
            "3d-animation", "web-series", "biography", "military"]


def load_section_bots(section: str) -> list[Bot]:
    if section not in SECTIONS:
        raise ValueError(f"unknown section '{section}'; use {SECTIONS}")
    path = Path(__file__).with_name("video_bots") / f"{section}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Bot(**b) for b in data["bots"]]


def all_video_bots() -> list[Bot]:
    bots: list[Bot] = []
    for section in SECTIONS:
        bots.extend(load_section_bots(section))
    return bots
