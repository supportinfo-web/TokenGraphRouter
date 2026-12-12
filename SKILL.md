---
name: tokengraphrouter
description: Use TokenGraphRouter to understand a codebase with far fewer tokens — scan a tiny graph map first, query only the relevant slice, run specialist bots, and route tasks to the cheapest capable AI model (Claude, Gemini/Vertex, GPT, free tiers, local Ollama) with automatic fallback. Use before reading many files or starting a large coding task.
---

# TokenGraphRouter for AI agents (Muse, Claude Code, Cursor, …)

## Golden rule
Never read a whole codebase into context. Scan the graph map first, then
query only the slice you need.

## Steps
1. **Scan** (local, zero tokens):
   `tokengraphrouter scan --path .`
   Writes `graph.json` + `GRAPH_REPORT.md` (files, functions, classes,
   routes, endpoints) with an estimated token saving.
2. **Query** the relevant slice instead of opening files:
   `tokengraphrouter query "where is checkout handled" --path .`
   Read only the files/functions the slice names.
3. **Pick a specialist bot** when one fits:
   `tokengraphrouter bots` then
   `tokengraphrouter bot code-reviewer "review the login flow" --path .`
4. **Route** model work to the cheapest capable model:
   `tokengraphrouter route "explain the checkout flow" --path . --budget 800`
   Kind-aware (chat/code/vision/reasoning/embedding), free/local models
   first, automatic fallback across providers, answer cache so identical
   prompts are never paid for twice.
5. **Check the catalog** before assuming a model exists:
   `tokengraphrouter models`

## Token budget rules
- Default `--budget 800`; raise only when the slice is genuinely complex.
- Prefer cheap-tier models for summaries, renames, and lookups; strong
  tier (e.g. Claude Sonnet) for architecture, security, hard debugging.
- Reuse cached answers; use `--no-cache` only when freshness matters.
- Keys come from environment variables only — never print or store them.

## Muse specifically
- Muse can run this CLI directly in its workspace: scan/query locally to
  save context, and route sub-tasks to Claude via the Anthropic entry
  (`ANTHROPIC_API_KEY`) or to free tiers when quality allows.
- It does not change Muse's own billing; it reduces what you send and
  lets you choose cheaper models for routine work.

## Video work (documentary / long / Shorts)
Run `tokengraphrouter video "<topic>" --format documentary|long|short`
first. Research once and cache the fact core; reuse it for script chunks,
captions, packaging, chapters, and Shorts. Cheap models for drafts,
strong model only for fact-check and final polish.
