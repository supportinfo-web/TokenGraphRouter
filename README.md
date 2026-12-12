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

## Install

Requires Python 3.10+. No dependencies.

```bash
git clone https://github.com/supportinfo-web/TokenGraphRouter.git
cd tokengraphrouter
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

Drop `--dry-run` and, if the chosen model's key is set, TokenGraphRouter calls its OpenAI-compatible endpoint with the graph slice + your task. Hard tasks (architecture, security, refactoring, production migration…) are routed to the strong tier automatically.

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
