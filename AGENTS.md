# AGENTS.md — working in this repo with an AI agent

- Use TokenGraphRouter on itself: `tokengraphrouter scan --path .`, then
  `tokengraphrouter query "<task>" --path .` instead of reading many files.
- Run tests before committing: `python -m unittest discover -s tests`
  (36,000+ generated cases, a few seconds).
- Catalog data (`models.json`, `bots.json`, `evolution.json`, `reports/`)
  is auto-updated daily by GitHub Actions after tests pass. Code changes
  go through human-reviewed pull requests.
- Never commit API keys. Keys are environment variables only.
- Bot evolution: score < 50 removed/archived, top scorers clone into two
  variants, population cap 150 / floor 50.
