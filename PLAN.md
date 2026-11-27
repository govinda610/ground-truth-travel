# Plan: ground-truth-travel

Status as of 27 Nov 2026. This replaces the earlier long plan; anything not here was dropped on purpose.

## Goal

A skill that makes any capable agent plan trips from independent first-hand evidence, live prices, calculated
conditions and the traveller's own background, and label everything it couldn't verify. Personal use first; open
source; no personal data in the repo.

## Failure modes it targets (general, not one trip)

| Failure | Countermeasure | Where |
| --- | --- | --- |
| Marketing copy repeated as fact ("glows", "magical") | Source tiers, grades A-D, marketing tells, downside searches | SKILL rules 1-3, `fetch`, `check` |
| Novelty judged for a foreign tourist, not this traveller | Familiar list, comparables, done list per traveller | rule 0, `check` (familiar/already_done) |
| Guessed times (moonrise, drive hours) | Calculation tools | `sky`, `route`, `matrix`, `weather` |
| Invented or closed places, similar-name mix-ups | Resolve every name | `verify` |
| Stale or pre-tax prices | Live source + timestamp, landed cost | `cost`, `check` (stale/unsourced price) |
| Nights and money that unlock nothing | Itinerary economics, two skeletons | `check` (filler_night, repeated_experience) |
| Gaps: meals, transfers, permits | Code-checked completeness | `check` |
| Constraint loss on long plans | Plan -> check -> repair; verdict valid/invalid/infeasible | `check` |
| Fake or self-hosted reviews | Distribution/behaviour audit, platform gaps | `reviews audit` |
| Unseen or AI images | Look first; metadata; reverse search | `image`, method.md |
| Hidden instructions in pages | Visible text only, flags, page text is data | `fetch` |
| Agreeing too readily with a stored profile | Mandatory case against the plan | rule 10 |
| Citations that don't say the claim | Quote check | `cite` |
| Skepticism turning into cynicism | Symmetry rule; keep good popular options | evidence.md, method.md |

## Design

- **A skill plus a toolkit, not a new agent.** Instructions (`SKILL.md`, ~100 lines, references loaded on demand) and
  one command-line tool `gtt` (Python, standard library first, JSON out). The same functions run as a stdio MCP
  server (`gtt mcp`, one tool) for apps without a shell. Runs in Claude Code, Codex, Pi, Antigravity (app, IDE, CLI),
  Claude desktop/claude.ai (calculators only; their sandbox can't reach travel sites).
- **Self-contained.** `gtt doctor` reports what works and the exact setup step for each gap. Every web-facing command
  has a free fallback (Google -> OSRM/Nominatim; Reddit JSON -> Arctic Shift; fli/yt-dlp via `uvx` on demand).
- **Access ladder per fact**: official API -> free API -> search/fetch -> the user's logged-in Chrome via Chrome
  DevTools MCP (last). Say which route answered.
- **Judgment in the model, checks in code.** The model grades claims and writes the plan; `gtt check` enforces the
  rules it can (grades vs evidence, meals, hours, sky, budget, filler nights).
- **Memory = the host's own memory.** The skill says what to save (short `travel(<name>):` lines), never bookings or
  documents. Each traveller has their own preferences; households optional; `profile merge` combines a party.
- **Preferences drive the research**, not just ranking: hard filters (diet, mobility, payment), weights 1-5
  (cleanliness, safety, food, comfort, value, uniqueness, offbeat, ...), familiar list, comparables, done list.
- **Token budget**: small JSON outputs, cached fetches (7 days pages, 30 days geocodes), stop at two independent
  first-hand sources, one MCP tool instead of many.
- **Safety**: read-only everywhere; never books, pays or messages; Gmail per-item approval passed to the user.

## Google services (checked Nov 2026)

- **Routes API**: drive times, matrices, stop-order optimisation (`optimizeWaypointOrder`; not with traffic-optimal
  routing; departure time requires traffic-aware routing). The hosted Maps agent tools MCP can't optimise order.
- **Places API (New)**: field masks set the price tier; at most 5 reviews plus a Gemini summary, so full review sets
  come from gosom/google-maps-scraper.
- **Workspace**: from 1 Feb 2027 agents must use Workspace MCP servers or `gwscli`, with an OAuth client marked as an
  AI agent (console only). Sign-in is a human step. Reading outside senders' mail prompts "allow once".
- **Ask Maps** (16 Nov 2026) builds itineraries in the Google Maps app; no API. It's the baseline to beat.

## Built (v0.3)

`gtt` (33 commands): doctor, sky, holidays, dates, moon, season, route, matrix, places, verify, weather, fetch, cite,
check, cost, profile, reviews, reddit, youtube, flights, hotels, watch, mail, calendar, image, sources, recipe,
picker, choices, trip (now/day/ledger), browser (start/stop/login/page/fetch/status), mcp.

- **Browser**: gtt's own Chrome profile, headless, started on demand: no window, no DevTools prompt. Visible only
  for `gtt browser login` (the user signs in once; cookies persist). User's everyday Chrome is opt-in.
- **Fetch escalation**: plain HTTP -> host fetcher (GTT_FETCH_MCP / CMD / FILE) -> headless Chrome, with the route
  recorded; block pages are detected, not returned as content.
- **Hotels**: structured cards from Agoda (IDs from its suggest endpoint), Booking.com and Goibibo.
- **Checker**: meals, transfers, drive hours, overlaps, sky, filler nights, familiar/done, booking windows, seasonal
  closures (catalog/seasons.json, sourced), altitude/hill/heat/mobility, budget, evidence grades.
- **Picker**: embedded photos (visitor/brochure/unverified, source, date), offline route sketch + Maps link, votes.
- **Price watch** with drop alerts; cron line documented.
- SKILL.md ~95 lines; 12 recipes, 212 sources, 8 season entries; 24 offline tests; 5 eval tasks.

Verified live 2026-11-27/28: Google Routes and Places (one key), OSRM, Nominatim, Open-Meteo, timeanddate holidays,
Arctic Shift, fli, yt-dlp, gwscli read-only, headless Booking/Agoda/Goibibo/IRCTC, web-search MCP relay (TechnoFino
via its stealth browser).

Realities: Reddit JSON is 403 even logged in (Arctic Shift instead). Google text search returns nearby places for
unknown names (verify requires a name match). No free train-availability route (IRCTC recipe + login). MakeMyTrip
blocks automation (Goibibo instead). Cloudflare sites need a stealth fetcher.

## Gaps closed from the earlier plan

Token budget; payment reality (UPI/cash/ATM); booking-open windows; last-mile transport; health (altitude, heat, air,
motion sickness); harness differences (where scripts run, memory per app); Google API realities above; Reddit's
anonymous JSON closed (Arctic Shift instead); anchoring on one couple's trips (fictional fixtures, general rules);
oversized evaluation (10 runs, once).

## Next

1. Run the 10 evals (below and `evals/README.md`); fix what they expose.
2. More seasons entries and recipes as trips need them (each with a source).
3. Local-language day sheet (Hindi/Gujarati) for drivers.

## Open questions

- Is the Claude desktop zip worth shipping before the calculators are vendored for its sandbox (astral isn't there)?
- Which paid review source, if any, beats scraping for Indian listings (Apify/Outscraper/SerpApi)?
