"""Model routing: many providers, cheapest capable model first, with fallback.

TokenGraphRouter keeps a catalog of models from many providers behind one
config file. Every entry is an OpenAI-compatible endpoint, so adding a
provider is just adding a row. For each task the router builds an ordered
fallback chain: models in the tier the task needs first (cheap for simple
work, strong for architecture/security/refactoring; free-tier models with a
key first), then the other tier as a safety net. If a model fails (rate
limit, quota exhausted, provider down), the next model in the chain is
tried automatically, so one provider running out never stops the work.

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
from typing import Any, Callable

# Example catalog: many providers, one config. Edit freely.
# "free": true marks providers with a usable free tier.
DEFAULT_MODELS: list[dict[str, Any]] = [
    {"name": "llama-3.3-70b-versatile", "provider": "groq",
     "base_url": "https://api.groq.com/openai/v1",
     "api_key_env": "GROQ_API_KEY", "tier": "cheap", "free": True},
    {"name": "llama-3.3-70b", "provider": "cerebras",
     "base_url": "https://api.cerebras.ai/v1",
     "api_key_env": "CEREBRAS_API_KEY", "tier": "cheap", "free": True},
    {"name": "gemini-2.0-flash", "provider": "google",
     "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
     "api_key_env": "GEMINI_API_KEY", "tier": "cheap", "free": True},
    {"name": "mistral-small-latest", "provider": "mistral",
     "base_url": "https://api.mistral.ai/v1",
     "api_key_env": "MISTRAL_API_KEY", "tier": "cheap", "free": True},
    {"name": "deepseek-chat", "provider": "deepseek",
     "base_url": "https://api.deepseek.com/v1",
     "api_key_env": "DEEPSEEK_API_KEY", "tier": "cheap", "free": False},
    {"name": "meta-llama/Llama-3.3-70B-Instruct-Turbo", "provider": "together",
     "base_url": "https://api.together.xyz/v1",
     "api_key_env": "TOGETHER_API_KEY", "tier": "cheap", "free": False},
    {"name": "openai/gpt-4o-mini", "provider": "openrouter",
     "base_url": "https://openrouter.ai/api/v1",
     "api_key_env": "OPENROUTER_API_KEY", "tier": "cheap", "free": False},
    {"name": "gpt-4o-mini", "provider": "openai",
     "base_url": "https://api.openai.com/v1",
     "api_key_env": "OPENAI_API_KEY", "tier": "cheap", "free": False},
    {"name": "deepseek-reasoner", "provider": "deepseek",
     "base_url": "https://api.deepseek.com/v1",
     "api_key_env": "DEEPSEEK_API_KEY", "tier": "strong", "free": False},
    {"name": "gpt-4o", "provider": "openai",
     "base_url": "https://api.openai.com/v1",
     "api_key_env": "OPENAI_API_KEY", "tier": "strong", "free": False},
    {"name": "gemini-2.0-flash", "provider": "vertex-ai",
     "base_url": "https://{location}-aiplatform.googleapis.com/v1/projects/{project}/locations/{location}/endpoints/openapi",
     "api_key_env": "VERTEX_AI_API_KEY", "tier": "cheap", "free": False,
     "kinds": ["chat", "code", "vision"]},
    {"name": "gemini-2.5-pro", "provider": "vertex-ai",
     "base_url": "https://{location}-aiplatform.googleapis.com/v1/projects/{project}/locations/{location}/endpoints/openapi",
     "api_key_env": "VERTEX_AI_API_KEY", "tier": "strong", "free": False,
     "kinds": ["chat", "code", "vision", "reasoning"]},
    {"name": "claude-sonnet-4-5", "provider": "anthropic",
     "base_url": "https://api.anthropic.com/v1",
     "api_key_env": "ANTHROPIC_API_KEY", "tier": "strong", "free": False,
     "kinds": ["chat", "code", "vision", "reasoning"]},
    {"name": "llama3.1", "provider": "ollama",
     "base_url": "http://localhost:11434/v1",
     "api_key_env": "OLLAMA_API_KEY", "tier": "cheap", "free": True,
     "local": True, "kinds": ["chat", "code"]},
    {"name": "text-embedding-3-small", "provider": "openai",
     "base_url": "https://api.openai.com/v1",
     "api_key_env": "OPENAI_API_KEY", "tier": "cheap", "free": False,
     "kinds": ["embedding"]},
    {"name": "anthropic/claude-sonnet-4", "provider": "openrouter",
     "base_url": "https://openrouter.ai/api/v1",
     "api_key_env": "OPENROUTER_API_KEY", "tier": "strong", "free": False},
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

_MODEL_FIELDS = ("name", "provider", "base_url", "api_key_env", "tier",
                 "free", "local", "kinds")


@dataclass
class Model:
    name: str
    provider: str
    base_url: str
    api_key_env: str
    tier: str = "cheap"
    free: bool = False
    local: bool = False
    kinds: list[str] | None = None

    def supports(self, kind: str) -> bool:
        return kind in (self.kinds or ["chat", "code"])

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env) or None

    @property
    def has_key(self) -> bool:
        # Local models (e.g. Ollama) need no key and cost zero tokens.
        return self.local or self.api_key is not None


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
            return [Model(**{k: m[k] for k in _MODEL_FIELDS if k in m})
                    for m in raw_models]
    packaged = Path(__file__).with_name("models.json")
    if packaged.is_file():
        try:
            data = json.loads(packaged.read_text(encoding="utf-8"))
            return [Model(**{k: m[k] for k in _MODEL_FIELDS if k in m})
                    for m in data.get("models", [])]
        except (ValueError, TypeError):
            pass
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


def wanted_tier(task: str) -> tuple[str, int]:
    score = complexity_score(task)
    return ("strong" if score >= 4 else "cheap"), score


def _chain_order(model: Model) -> int:
    """Free models with a key first, then paid with a key, then the rest."""
    if model.has_key and model.free:
        return 0
    if model.has_key:
        return 1
    if model.free:
        return 2
    return 3


KIND_HINTS = {
    "vision": {"image", "photo", "picture", "screenshot", "vision", "ocr"},
    "embedding": {"embedding", "embeddings", "vector", "semantic-search"},
    "reasoning": {"prove", "math", "logic", "reasoning", "algorithm"},
    "code": {"code", "bug", "function", "refactor", "debug", "compile"},
}


def detect_kind(task: str) -> str:
    """What kind of model does this task need?"""
    words = set(re.findall(r"[a-z0-9_-]+", task.lower()))
    for kind in ("vision", "embedding", "reasoning", "code"):
        if words & KIND_HINTS[kind]:
            return kind
    return "chat"


def route_chain(task: str, models: list[Model],
                kind: str | None = None) -> list[Model]:
    """Ordered fallback chain for a task.

    Models in the tier the task needs come first (free + key available
    first), then the other tier as a safety net. Within each group the
    config order is preserved, so users control priority by ordering rows.
    """
    tier, _score = wanted_tier(task)
    kind = kind or detect_kind(task)
    # Models that support the needed kind first; chat models are the
    # fallback for everything except embeddings, which need a real
    # embedding model.
    if kind == "embedding":
        pool = [m for m in models if m.supports("embedding")]
    else:
        pool = [m for m in models if m.supports(kind) or m.supports("chat")]
    pool.sort(key=lambda m: (0 if m.supports(kind) else 1, _chain_order(m)))
    primary = [m for m in pool if m.tier == tier]
    secondary = [m for m in pool if m.tier != tier]
    return primary + secondary


def choose_model(task: str, models: list[Model]) -> tuple[Model, str, int]:
    tier, score = wanted_tier(task)
    kind = detect_kind(task)
    reason = f"complexity score {score} -> {tier} tier, {kind} kind"
    chain = route_chain(task, models, kind=kind)
    if not chain:
        raise ValueError(
            f"no model in the catalog supports kind '{kind}'; "
            "add one to tokengraphrouter.json")
    primary = [m for m in chain if m.tier == tier] or chain
    kind_pool = [m for m in primary if m.supports(kind)]
    pools = (kind_pool,) if kind_pool and kind != "chat" else (kind_pool, primary)
    for pool in pools:
        for model in pool:
            if model.has_key:
                return model, reason + f"; {model.api_key_env} is set", score
    chosen = (kind_pool or primary)[0]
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


def call_with_fallback(
    prompt: str,
    chain: list[Model],
    caller: Callable[[Model, str], str] = call_model,
) -> tuple[Model, str, list[str]]:
    """Try each model in the chain until one answers.

    Models without a key are skipped. Returns (model, reply, failures),
    where failures describes each model that was tried and failed, so the
    caller can show that fallback happened. Raises RuntimeError if no
    model in the chain could answer.
    """
    failures: list[str] = []
    tried = 0
    for model in chain:
        if not model.has_key:
            continue
        tried += 1
        try:
            return model, caller(model, prompt), failures
        except Exception as exc:  # rate limit, quota, provider down, ...
            failures.append(f"{model.name} ({model.provider}): {exc}")
    if tried == 0:
        raise RuntimeError("no API key is set for any model in the chain")
    raise RuntimeError("all models in the fallback chain failed: "
                       + "; ".join(failures))
