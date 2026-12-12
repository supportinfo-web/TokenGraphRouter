"""Model routing: cheapest capable model first, strong model when needed.

Models are OpenAI-compatible endpoints listed in a JSON config file.
API keys come from environment variables named in the config; keys are
never stored in the config and never printed.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_MODELS: list[dict[str, Any]] = [
    {
        "name": "llama-3.3-70b-versatile",
        "provider": "groq",
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "tier": "cheap",
    },
    {
        "name": "deepseek-chat",
        "provider": "deepseek",
        "base_url": "https://api.deepseek.com/v1",
        "api_key_env": "DEEPSEEK_API_KEY",
        "tier": "cheap",
    },
    {
        "name": "gpt-4o-mini",
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "tier": "cheap",
    },
    {
        "name": "gpt-4o",
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "tier": "strong",
    },
]

COMPLEX_HINTS = {
    "architecture", "architect", "security", "vulnerability", "refactor",
    "optimise", "optimize", "performance", "debug", "race", "deadlock",
    "migration", "redesign", "production", "scale", "algorithm",
    "prove", "audit", "complex", "multi-step", "plan",
}
SIMPLE_HINTS = {
    "summarise", "summarize", "rename", "typo", "list", "what", "where",
    "explain", "translate", "format", "simple", "quick",
}


@dataclass
class Model:
    name: str
    provider: str
    base_url: str
    api_key_env: str
    tier: str = "cheap"

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env) or None

    @property
    def has_key(self) -> bool:
        return self.api_key is not None


def config_candidates(explicit: str | None = None) -> list[Path]:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_path = os.environ.get("TOKENGRAPHROUTER_CONFIG")
    if env_path:
        candidates.append(Path(env_path))
    candidates.append(Path.cwd() / "tokengraphrouter.json")
    candidates.append(Path.home() / ".config" / "tokengraphrouter" / "config.json")
    return candidates


def load_models(explicit_config: str | None = None) -> list[Model]:
    for candidate in config_candidates(explicit_config):
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            raw_models = data.get("models", data if isinstance(data, list) else [])
            return [Model(**{k: m[k] for k in
                             ("name", "provider", "base_url", "api_key_env", "tier")
                             if k in m}) for m in raw_models]
    return [Model(**m) for m in DEFAULT_MODELS]


def example_config() -> str:
    return json.dumps({"models": DEFAULT_MODELS}, indent=2) + "\n"


def complexity_score(task: str) -> int:
    words = re.findall(r"[a-z0-9_-]+", task.lower())
    score = 0
    score += sum(2 for word in words if word in COMPLEX_HINTS)
    score -= sum(1 for word in words if word in SIMPLE_HINTS)
    if len(words) > 60:
        score += 2
    elif len(words) > 30:
        score += 1
    if "```" in task:
        score += 2
    if task.count("?") > 1:
        score += 1
    return score


def choose_model(task: str, models: list[Model]) -> tuple[Model, str, int]:
    score = complexity_score(task)
    wanted_tier = "strong" if score >= 4 else "cheap"
    reason = (
        f"complexity score {score} -> {wanted_tier} tier"
    )
    tier_models = [m for m in models if m.tier == wanted_tier] or models
    # Prefer a model whose key is actually available.
    for model in tier_models:
        if model.has_key:
            return model, reason + f"; {model.api_key_env} is set", score
    chosen = tier_models[0]
    return chosen, reason + f"; no key set yet ({chosen.api_key_env} missing)", score


def call_model(model: Model, prompt: str, timeout: int = 60) -> str:
    """Call an OpenAI-compatible /chat/completions endpoint."""
    if not model.api_key:
        raise RuntimeError(f"{model.api_key_env} is not set")
    payload = json.dumps({
        "model": model.name,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    request = urllib.request.Request(
        model.base_url.rstrip("/") + "/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {model.api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]
