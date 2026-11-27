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

## Built (v0.2)

`gtt`: doctor, sky, holidays, dates, moon, route, matrix, places, verify (a made-up name is "not_found", not a
nearby place), weather, fetch, cite, check (meals, transfers, drive hours, sky, filler nights, familiar/done,
booking windows, altitude/hill/heat/mobility, budget, grades), cost, profile, reviews (audit, import-gosom), reddit,
youtube, flights, mail, calendar, image, sources (212 by need/region), recipe (sites with no API), picker + choices
(two-person voting page), trip (now / day sheet / ledger), browser (user's Chrome, one DevTools prompt per session),
mcp. Host fetch relay (`GTT_FETCH_CMD`/`GTT_FETCH_FILE`) so the app's own fetch tool can feed gtt in sandboxes.
`SKILL.md` (~90 lines) + references (method, evidence, memory, trip-schema, tools-and-setup, harnesses), trip and
picker templates, `install.sh` (all apps + zip), 21 offline tests, 5 eval tasks.

Verified live on 27 Nov 2026: Google Routes (optimised order, matrix), Places (status, ratings; one key for Routes,
Places and Maps tools), OSRM, Nominatim, Open-Meteo forecast and ERA5 normals, timeanddate holidays (77 for India
2027), Arctic Shift, fli (Google Flights), yt-dlp search, page fetch/cite (incl. official permit portals), gwscli
read-only Gmail/Calendar.

Realities found: Reddit's JSON answers 403 even in a logged-in browser and its API needs manual approval, so Reddit
goes through Arctic Shift. Google's text search returns nearby places when a name doesn't exist; verify requires a
name match. Train data has no free plain-HTTP route (IRCTC, erail and ConfirmTkt availability all need JavaScript or
a paid key), so trains are recipes, not an adapter. Chrome shows a DevTools permission prompt per connection.

## Gaps closed from the earlier plan

Token budget; payment reality (UPI/cash/ATM); booking-open windows; last-mile transport; health (altitude, heat, air,
motion sickness); harness differences (where scripts run, memory per app); Google API realities above; Reddit's
anonymous JSON closed (Arctic Shift instead); anchoring on one couple's trips (fictional fixtures, general rules);
oversized evaluation (10 runs, once).

## Next

1. Run the 10 evals in Pi (see `evals/README.md`); fix what they expose.
2. Picker: photos and a route map on the cards (images embedded, source and date shown); Hindi/local-language day sheet.
3. Trains: a real adapter if a free source appears, else keep the IRCTC recipe; waitlist odds from ConfirmTkt pages.
4. Visas and documents for trips abroad (Sherpa-style API or the MEA list as a recipe).
5. Price watch after booking (refundable rates) as an optional background job.
6. Festival dates, safari closures and permit seasons per region as a small curated file with sources.

## Open questions

- Is the Claude desktop zip worth shipping before the calculators are vendored for its sandbox (astral isn't there)?
- Which paid review source, if any, beats scraping for Indian listings (Apify/Outscraper/SerpApi)?
