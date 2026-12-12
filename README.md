# TokenGraphRouter

**Turn your codebase into a tiny map, then send only the relevant slice to the cheapest model that can handle the task — so AI understands a lot while costing very few tokens.**

TokenGraphRouter is a zero-dependency Python CLI. It scans a project (Python, JavaScript/TypeScript, HTML, Markdown, CSS), builds a small knowledge graph of files, functions, classes, imports, routes, endpoints, forms, buttons, and headings, and then:

1. **`scan`** writes `graph.json` + `GRAPH_REPORT.md` with an estimated token saving vs reading every file.
2. **`query`** answers "where is X handled?" by printing only the relevant slice of the graph.
3. **`route`** picks a model for your task — a cheap model for simple work, a strong model for architecture/security/refactoring — and sends only the graph slice as context, not the whole project.

## Why

AI coding tools waste tokens reading whole projects, and strong models are expensive for simple questions. TokenGraphRouter attacks both costs at once:

- **Less context:** a graph map is far smaller than the code it describes.
- **Cheaper models:** most questions don't need the biggest model; routing sends simple work to cheap/free-tier models and reserves strong models for hard work.

## Three tools in one

TokenGraphRouter combines three jobs that usually need three separate tools:

1. **Codebase graph map** — like a knowledge-graph tool, `scan` + `query`
   turn your project into a tiny map, so AI understands the code while
   reading far fewer tokens.
2. **Many models, one config** — like an LLM gateway, one
   `tokengraphrouter.json` holds models from many providers (the example
   catalog ships 16 models from 11 providers, including free tiers and local Ollama). Every
   entry is an OpenAI-compatible endpoint; adding a provider is adding a row.
   Run `tokengraphrouter models` to see the catalog and which keys are set.
3. **Smart routing with automatic fallback** — `route` scores the task,
   sends simple work to a cheap/free model and hard work to a strong model,
   and if a model fails (rate limit, quota exhausted, provider down) it
   automatically tries the next model in the chain, so one provider running
   out never stops your work.

## Install

Requires Python 3.10+. No dependencies.

```bash
git clone https://github.com/supportinfo-web/TokenGraphRouter.git
cd TokenGraphRouter
pip install .
```

Or run it without installing:

```bash
python -m tokengraphrouter scan .
```

## Usage

### Scan a project

```bash
tokengraphrouter scan path/to/project
```

Writes `path/to/project/tokengraphrouter-out/graph.json` and `GRAPH_REPORT.md`.

Example (the bundled demo shop in `examples/demo_project`):

```text
$ tokengraphrouter scan examples/demo_project
Scanned 8 files: 44 nodes, 51 edges
Estimated tokens: graph map ~991 vs reading everything ~8,420 (88.2% less)
Wrote examples/demo_project/tokengraphrouter-out/graph.json
Wrote examples/demo_project/tokengraphrouter-out/GRAPH_REPORT.md
```

### Query the graph

```bash
tokengraphrouter query path/to/project "where is checkout payment handled?"
```

```text
# TokenGraphRouter context for: where is checkout payment handled?
# 29 nodes, ~655 tokens (vs ~8420 to read everything, ~92.2% less)
- function charge_card (payments.py:44)
- class CheckoutService (shop.py:48)
- function CheckoutService.checkout (shop.py:51)
- route POST /checkout (shop.py:70)
- function submitCheckout (web/checkout.js:3)
...
```

Paste that slice into any AI tool instead of your whole project.

### Route a task to the cheapest capable model

```bash
tokengraphrouter init-config          # writes tokengraphrouter.json (model list, no keys)
export GROQ_API_KEY=...         # keys live in environment variables only
tokengraphrouter route "explain the checkout flow" --path path/to/project --dry-run
```

```text
Chosen model: llama-3.3-70b-versatile (groq, cheap tier)
Why: complexity score -1 -> cheap tier; no key set yet (GROQ_API_KEY missing)
Prompt size: ~638 tokens
```

Drop `--dry-run` and TokenGraphRouter calls the first model in the fallback chain whose key is set, with the graph slice + your task. If that model fails, the next one is tried automatically and the output tells you which model finally answered. Hard tasks (architecture, security, refactoring, production migration…) are routed to the strong tier automatically.

### Model config

`tokengraphrouter.json` lists OpenAI-compatible models. Add your own providers freely:

```json
{
  "models": [
    {
      "name": "llama-3.3-70b-versatile",
      "provider": "groq",
      "base_url": "https://api.groq.com/openai/v1",
      "api_key_env": "GROQ_API_KEY",
      "tier": "cheap"
    },
    {
      "name": "gpt-4o",
      "provider": "openai",
      "base_url": "https://api.openai.com/v1",
      "api_key_env": "OPENAI_API_KEY",
      "tier": "strong"
    }
  ]
}
```

Never put API keys in the config file — only the name of the environment variable that holds the key.

## What gets extracted

| Source | Extracted |
|---|---|
| Python | functions, classes, methods, imports, calls, Flask-style routes |
| JS/TS | functions, classes, imports/requires, `fetch`/axios endpoints, Express-style routes |
| HTML | links, forms (+ their endpoints), buttons (+ click handlers), script/style refs |
| Markdown | headings, links |
| CSS | `@import` refs |

Skipped automatically: `.git`, `node_modules`, `venv`, `dist`, `build`, `__pycache__`, and TokenGraphRouter's own output.

Token numbers are rough estimates (about 4 characters per token). On very small projects the map can be similar in size to the code; the saving grows with project size.

## All kinds of AI models

The catalog covers the major families through one OpenAI-compatible config:
**Google Gemini and Vertex AI (Google Cloud)**, OpenAI, Anthropic Claude,
Groq, Cerebras, Mistral, DeepSeek, Together, OpenRouter, and **local Ollama**
(zero cost, no key). Models carry a `kinds` list — `chat`, `code`,
`vision`, `reasoning`, `embedding` — and routing detects the task kind, so
a screenshot question goes to a vision model and an embedding request to an
embedding model, always cheapest-capable first with automatic fallback.

For Vertex AI, replace `{project}` and `{location}` in its `base_url` with
your Google Cloud project and region, and set `VERTEX_AI_API_KEY`. All keys
stay in environment variables, never in the config file.

Token cost is kept very low four ways: the graph slice instead of whole
files, context compression (deduplication + `--budget` trimming), an answer
cache (identical prompts are never paid for twice; `--no-cache` to bypass),
and free/local models first in the fallback chain.

## Quickstart by provider

Set only the keys you have; routing uses whatever is available, free and
local models first. Keys live in environment variables, never in config.

```bash
# Google Gemini (free tier) and/or Vertex AI on Google Cloud
export GEMINI_API_KEY=...
export VERTEX_AI_API_KEY=...   # also replace {project}/{location} in config

# Free tiers
export GROQ_API_KEY=...
export CEREBRAS_API_KEY=...
export MISTRAL_API_KEY=...

# Paid / aggregators
export OPENAI_API_KEY=...
export ANTHROPIC_API_KEY=...
export OPENROUTER_API_KEY=...
export DEEPSEEK_API_KEY=...
export TOGETHER_API_KEY=...

# Local Ollama needs no key at all (zero token cost)
tokengraphrouter models        # see catalog + which keys are set
tokengraphrouter route "explain the checkout flow" --path . --budget 800
```

## Architecture

```
scan ──> graph.json + GRAPH_REPORT.md     (tiny codebase map)
query ─> relevant graph slice only        (few hundred tokens)
route ─> kind + complexity detection
         -> cheapest capable model first (free/local first)
         -> automatic fallback chain across providers
         -> context compression + answer cache
daily ─> GitHub Actions refreshes the free-model catalog, runs tests,
         commits data only
```

## Testing

```bash
python -m unittest discover -s tests
```

The suite includes generated/parameterized cases across routing decisions
for every provider and model kind, fallback at every failure position,
compression properties, config parsing, scanning, and graph query —
**36,000+ executed cases** in a few seconds, also run in CI on every push
and daily before any catalog commit.

## FAQ

**Does it send my whole code to an AI?** No. `scan`/`query` run locally;
`route` sends only the relevant graph slice plus your task.

**What if a provider runs out of quota?** The fallback chain automatically
tries the next model/provider and tells you which one answered.

**Can I add my own provider?** Yes — any OpenAI-compatible endpoint is one
row in `tokengraphrouter.json` (`tokengraphrouter init-config`).

**Is my API key stored anywhere?** No. Keys are read from environment
variables at call time and never written to config or printed.

## 100 built-in bots

TokenGraphRouter ships **100 specialist bot profiles** in 10 categories —
Code Quality, Web, Data, AI and ML, DevOps, Product, Content, Business,
Learning, and Personal. Each bot has a purpose, a system prompt, a
preferred model kind/tier, and a token budget, and runs through the same
graph-slice + cheapest-capable-model + fallback + cache pipeline:

```bash
tokengraphrouter bots                      # list all 100
tokengraphrouter bots --category Web       # one category
tokengraphrouter bot code-reviewer "review the login flow" --path .
tokengraphrouter bot security-auditor "audit auth" --path .
tokengraphrouter bot youtube-script "Sajek travel video" --dry-run
tokengraphrouter bot token-optimizer "cut our AI bill" --budget 500
```

Examples: `bug-hunter`, `test-generator`, `landing-page-builder`,
`seo-helper`, `sql-helper`, `prompt-engineer`, `rag-builder`,
`deploy-guide`, `cloud-cost-cutter`, `title-maker`, `fact-checker`,
`pitch-coach`, `tutor`, `interview-prep`, `day-planner`, `goal-coach`.

## Bot evolution (daily natural selection)

The 100 bots are not static. Every day the workflow benchmarks each bot
against the repo itself — routing tasks for its kind, prompt quality,
budget efficiency — and then:

- **Failing bots delete themselves**: score below 50 and the bot is removed
  from the active catalog (archived in `evolution.json` history).
- **Successful bots clone into two**: the top scorers each produce two
  mutated variants (a leaner *focus* variant and a *deep* variant).
- **Safety rails**: population is capped at 150 and floored at 50, at most
  10 parents clone per generation, weakest bots are culled when the cap is
  hit, and every generation's leaderboard is recorded. One bad day cannot
  explode or wipe out the catalog.
- Only catalog **data** auto-commits, after tests pass. Code changes always
  go through a human-reviewed pull request.

Try it locally:

```bash
tokengraphrouter evolve          # dry run: scores + leaderboard
tokengraphrouter evolve --apply  # write new catalog + history
```

## Continuous growth cycle

Every day, automatically:

1. **New models are discovered** — the catalog updater checks public model
   lists and adds newly found free/cheap models after validation.
2. **Research bots get assignments** — new models, provider changes,
   token-saving techniques — and a dated, scored report is written to
   `reports/YYYY-MM-DD.md`.
3. **Good reporters grow** — research bots behind a good report earn an
   evolution bonus and clone into two; poor performers are archived under
   the population cap/floor rules.

Only data and report files auto-commit, after tests pass. Code changes
always go through a human-reviewed pull request.

## Use with Muse and other AI agents

Yes — TokenGraphRouter works with **Muse** (and Claude Code, Cursor, and
similar agents). The repo ships a ready-made [`SKILL.md`](SKILL.md) and
[`AGENTS.md`](AGENTS.md):

1. Agent scans first: `tokengraphrouter scan --path .` (local, zero tokens).
2. Agent queries the graph slice instead of reading whole files:
   `tokengraphrouter query "where is checkout handled" --path .`
3. Agent runs a specialist bot or routes the task:
   `tokengraphrouter bot security-auditor "audit auth" --path .`
   `tokengraphrouter route "explain checkout" --path . --budget 800`
4. Routine work goes to free/cheap models; hard work to strong models
   like Claude Sonnet via the Anthropic entry (`ANTHROPIC_API_KEY`),
   with automatic fallback if a provider fails.

It does not change Muse's own billing — it reduces what gets sent and
lets routine work run on cheaper models.

## Video Production pack (documentary, long, Shorts)

Documentary and video work is where AI agents burn millions of tokens —
researching the same topic again for the script, again for Shorts, again
for titles. The built-in pipeline fixes that:

```bash
tokengraphrouter video "Sajek documentary" --format documentary
tokengraphrouter video "Army ranks explained" --format long
tokengraphrouter video "One surprising fact" --format short
```

Stages: research once (cached fact core) -> fact-check -> chunked script
with a 20-second hook -> storyboard/scene list -> voiceover script ->
captions/subtitles -> title/thumbnail/description/tags/SEO -> chapter
timestamps -> Shorts cut-downs from the same fact core -> strong-model
final polish only. Cheap/free models do the drafts; the strong model
touches only fact-check and polish. The plan prints a token budget and
the estimated saving versus a naive re-research-everything flow.

### 400 video bots (50 per section)

Each video section has its own file with **50 specialist bots** —
`tokengraphrouter/video_bots/<section>.json` for documentary, long-video,
short-video, cartoon, 3d-animation, web-series, biography, and military
(**400 video bots** total, plus the main evolving population). Evolution
caps apply **per section** (cap 60, floor 25), so bot growth can never
crash the system.

```bash
tokengraphrouter video-bots                    # counts per section
tokengraphrouter video-bots --section military # list military bots
```

## Daily self-update

TokenGraphRouter keeps its own model catalog fresh. A scheduled GitHub
Actions workflow (`.github/workflows/daily-update.yml`) runs every day at
03:17 UTC — and any time manually from the Actions tab — and:

1. refreshes the free-model catalog (`tokengraphrouter/models.json`) from
   OpenRouter's public model list via `scripts/update_catalog.py`;
2. runs the full test suite;
3. commits **only the catalog data file**, and only if the tests pass.

Code is never changed automatically. Code improvements go through a normal
pull request reviewed by a human, so the daily job can keep data current
without ever breaking the tool unsupervised.

## Roadmap

- [ ] More languages (PHP/Laravel, WordPress themes, Go, Java)
- [ ] Smarter query ranking (graph distance + term frequency)
- [ ] MCP server so Claude Code / Codex / Cursor can query the graph directly
- [ ] Answer caching: identical questions never cost tokens twice
- [ ] Cost report per route (estimated price before sending)
- [ ] Incremental scans (only re-parse changed files)

## Inspiration

TokenGraphRouter is an original implementation inspired by the general ideas behind [Graphify](https://github.com/Graphify-Labs/graphify) (codebase knowledge graphs) and multi-model gateways such as OmniRoute and FreeLLMAPI (many models behind one door). It is not a fork of any of them and contains no code from them. Respect those projects' licenses and provider terms if you use them alongside TokenGraphRouter.

## License

MIT — see [LICENSE](LICENSE). Free to use, copy, and build on.
