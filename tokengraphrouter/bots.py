"""100 built-in specialist bots.

Each bot is a profile: name, purpose, system prompt, preferred model kind
and tier, and a token budget. Running a bot routes its task through the
same cheapest-capable-model + fallback + cache pipeline as `route`, with
the bot's system prompt and (optionally) the project graph slice.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Bot:
    name: str
    title: str
    category: str
    purpose: str
    system_prompt: str
    kind: str = "chat"
    tier: str = "cheap"
    budget_tokens: int = 700


def load_bots() -> list[Bot]:
    path = Path(__file__).with_name("bots.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Bot(**b) for b in data["bots"]]


def get_bot(name: str) -> Bot:
    for bot in load_bots():
        if bot.name == name:
            return bot
    names = ", ".join(b.name for b in load_bots()[:10])
    raise ValueError(f"unknown bot '{name}'. Try: {names}, ... "
                     "(full list: tokengraphrouter bots)")
