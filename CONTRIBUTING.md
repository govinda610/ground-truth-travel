# Contributing

Thanks for helping. The most useful contributions are data with sources and fixes for sites that changed.

## Good first contributions

- **Familiar-by-region lists** (`ground-truth-travel/catalog/familiar_by_region.json`): what's everyday, and so not
  novel, for people from a region. Use the existing tag style (`desert`, `tea-hills`, `elephant`).
- **Seasonal closures** (`catalog/seasons.json`): safari closures, mountain passes, festival seasons, weekly closure
  days. Every entry needs at least one source URL.
- **Recipes** (`catalog/recipes.json`) for local booking or permit sites with no API: URL pattern, what to read, what
  to confirm elsewhere. Read only: no logging in for the user, booking or form submission.
- **Room-tax rules** for more countries (`gtt/cost.py`, `STAY_TAX`), with a source and the date checked.
- **Sources** (`catalog/sources.json`) for countries that are thin today.

## Rules for code

- Every `gtt` command prints one JSON object; errors use `GttError` with a hint the agent can act on.
- Standard library first; a new dependency needs a strong reason.
- No secrets in files: keys come from environment variables or the OS keychain.
- Nothing personal in the repo: fixtures use fictional travellers.
- Run `./tests/run.sh` (offline, no keys) before sending a change, and add a test for a new behaviour.

## Evals

`evals/` holds the tasks, the runner, the cross-family judge and the live fact-checker. Changes to `SKILL.md` should
be checked against the relevant tasks; see `evals/README.md`. Eval agents run sandboxed away from your memory folder
and with secrets removed from their environment.
