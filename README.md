# ground-truth-travel

**An Agent Skill that stops AI trip planners from repeating marketing, guessing facts, and recommending things you've
already seen.** It works in Claude Code, Codex, Pi and Google Antigravity (any app that supports
[Agent Skills](https://agentskills.io)), and as an MCP server for desktop apps.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![tests](https://img.shields.io/badge/offline%20tests-27%20passing-brightgreen)
![no keys needed](https://img.shields.io/badge/API%20keys-optional-lightgrey)

> In a blind, cross-model evaluation the skill raised the share of passed checks from **55% to 78%** and the share of
> correct, live-checked facts (drive times, prices, ratings, moon times, open/closed) from **71% to 95%**.
> [Results](#results) · [How it was tested](evals/README.md)

---

## The problem

Ask an AI assistant to plan a trip and you get confident, polished advice that is often wrong in ways you only find
out on the ground:

- **Marketing repeated as fact.** "The salt glows silver under the full moon." In person: floodlights, crowds, and a
  moonlit night like any other.
- **Novelty judged for a foreign tourist, not for you.** Camel rides for someone from Rajasthan. An elephant safari
  after you've done Kaziranga. Backwaters for a family from Kochi.
- **Guessed facts.** Moonrise "about 7 pm" (it was 6:40). A 3-hour drive that takes 5. A "starlit dinner" on a
  full-moon weekend.
- **Fake or self-hosted ratings.** A 4.9 from the hotel's own website; a burst of 5-star reviews all thanking the
  same staff member; a Google 4.8 next to a Booking.com 6.2.
- **Places that are closed or don't exist**, and two restaurants with near-identical names mixed up.
- **Plans that don't add up.** Three nights at one sight, a filler night in a town with nothing to do, no dinner on
  the last day, a transfer nobody arranged, a day with 12 hours of driving.
- **AI-generated photos** shown as "what it looks like".
- **Agreeing when pushed.** "Can you squeeze it in?" "Sure!"

These come from real trips. The research agrees: AI planners lose track of constraints, invent details, favour
mainstream and Western picks, and absorb whatever the web feeds them (see [PLAN.md](PLAN.md)).

## What the skill does

It gives the agent **rules** (a short `SKILL.md`) and **tools** (`gtt`, 36 commands that print JSON), so the agent
checks instead of assuming.

| Failure | What the skill does instead |
| --- | --- |
| Marketing as fact | Never answers "yes" to a hype claim; leads with what you'll actually see on your dates. Every claim gets a source tier and a grade A–D, and the plan checker rejects hype words on weak evidence. |
| Novelty for a tourist, not you | Judges against **your** home and history: what's everyday where you live (pre-filled per region), where you've been, and your best comparable ("a safari? compared with Kaziranga?"). Names the mainstream answer and says why its pick differs. |
| Guessed facts | Calculates: sun and moon times and darkness at a given hour, real drive times and the best stop order, weather or 10-year climate normals, holidays and long weekends, seasonal closures, landed cost with taxes and live exchange rates. |
| Fake reviews | Reads verified-stay reviews (newest and lowest-scored, plus the score distribution), compares platforms, and audits a listing for bursts, one-review accounts, staff-name clusters and near-duplicate texts. |
| Closed or invented places | Resolves every name on Google Maps; a name that matches nothing is "not found", never a nearby lookalike. |
| Plans that don't add up | `gtt check` verifies the whole plan: meals that fit the diet, every transfer with a provider, drive hours, overlaps, filler nights, repeated sights, booking windows, altitude and heat, budget. Verdict: valid, invalid or infeasible. |
| AI images | Looks at every photo before showing it, reads AI labels and camera data, and never puts an AI-labelled or composite image into a picker page. |
| Caving under pushback | Changes its answer only for new facts, not insistence. |
| Hidden instructions in web pages | Reads only what a person would see; flags and excludes pages that address AI agents. |

It also **remembers you** through your agent's own memory (short preference lines per traveller, never bookings or
documents), and travels with you: a two-person picker page, a booking ledger with cancellation deadlines, a printable
day sheet for drivers, "what's happening now", and a price watch for refundable bookings.

## Quick start

```bash
git clone https://github.com/govinda610/ground-truth-travel
cd ground-truth-travel
./install.sh --with-websearch   # skill into every agent app you have + web search/fetch tools for all of them
gtt doctor                      # what works here, and the one command that fixes anything missing
```

No API keys needed to start. Then ask your agent something like:

> *We're two vegetarians from Pune, 5 days in late March, want somewhere genuinely different from the Western Ghats.
> Clean bathrooms matter most. Plan it.*

**Needs:** git and [uv](https://docs.astral.sh/uv/). **Recommended:** Google Chrome (live hotel prices; runs headless
in its own profile, no windows or prompts) and Docker (self-hosted search backend). Python 3.9+.

`./install.sh` links one folder into Claude Code, Codex, Pi and all three Antigravity locations, and puts `gtt` on
your PATH. `--with-websearch` also installs and registers [web-search-mcp](https://github.com/govinda610/web-search-mcp)
(search, page fetch, YouTube transcripts, Reddit). `--with-gtt-mcp` registers `gtt` as an MCP server for desktop apps;
`--zip` builds the upload file for Claude desktop / claude.ai; `--uninstall` removes everything it added.

## How it works

```
you ──▶ agent (Claude Code / Codex / Pi / Antigravity / desktop app)
          │  reads SKILL.md: 15 rules + a 9-step workflow (references load only when needed)
          ▼
        intake ── your memory: home, diet, priorities 1-5, where you've been, best comparables
          │        gtt profile merge: adds what's everyday for your home region
          ▼
        shortlist ── mainstream baseline vs local / first-hand sources (212-source catalog)
          │           downside searches, conditions on your dates, closures, booking windows
          ▼
        check ── gtt verify / reviews fetch / hotels / route --optimize / sky / weather / fx …
          │       (batched: many lookups in one call)
          ▼
        assemble ── trip.json ─▶ gtt check (valid?) ─▶ gtt cost (landed, in your currency)
          │
          ▼
        present ── one decisive pick, per-day table, two skeletons compared,
                   every claim graded, "what could disappoint you", the case against the plan
```

`gtt` is plain Python (standard library first). Every command prints one JSON object, so any agent can use it from a
shell, and desktop apps reach the same commands through `gtt mcp`. Paid Google calls are capped below Google's free
allowances in code.

## Features

**Conditions and dates**
- `sky`, `moon`: sunrise/sunset, moonrise/moonset, phase, and whether it's dark enough for stars at a given time;
  the best nights for stars vs moonlight in a window.
- `weather`: forecast up to 14 days, otherwise 10-year climate normals for your dates.
- `holidays`, `dates`: public holidays with crowd levels, long weekends, weekly closure days.
- `season`: known closures (monsoon safari closures, mountain passes, festival camps, weekly closures), with sources.

**Places, routes and prices**
- `verify`, `places`: does it exist, is it open, which of several similar names is it; ratings.
- `route`, `matrix`: real drive times and distances, the best order of stops, comparing bases.
- `hotels`: live names, ratings and prices from Booking.com, Agoda and Goibibo.
- `flights`: Google Flights fares.
- `cost`, `fx`: landed cost with room tax, fees and card markup, converted to your home currency at today's rate.
- `watch`: record a price after booking and get told when it drops.

**Evidence**
- `reviews fetch`: verified-stay reviews from Booking.com, newest and lowest-scored, score distribution, complaints
  that match your priorities.
- `reviews audit`: bursts, platform gaps, one-review accounts, staff-name clusters, near-duplicates.
- `reddit`, `youtube`: first-hand posts, comments and transcripts.
- `fetch`, `cite`: a page as a person sees it, with marketing and hidden-instruction flags; check a quote is really on
  the cited page.
- `image`: camera data, AI labels, C2PA content credentials.

**Planning and the trip**
- `check`: the plan checker. `profile`: merge a party's preferences, print memory lines.
- `picker`, `choices`: a self-contained page where each traveller votes privately (photos labelled visitor or
  brochure, route sketch, vetoes win), and the agent reads the votes back.
- `trip now | day | ledger`: what's happening now, the day sheet, bookings and cancellation deadlines.
- `mail`, `calendar`: booking emails and your calendar, read-only, through Google's official `gwscli`.

**Plumbing**
- `doctor`, `config`, `batch`, `browser`, `sources`, `recipe`, `mcp`.

Full reference: [tools-and-setup.md](ground-truth-travel/references/tools-and-setup.md).

## Sources

The skill knows **212 sources** by need and region (`gtt sources --need trains --region IN`), with the best way to
reach each: built-in command, API, MCP server, page fetch, or browser.

| Need | Examples |
| --- | --- |
| First-hand opinions (27) | Reddit, Team-BHP, Tripadvisor forums, YouTube vlogs and comments, regional-language papers |
| Stays (21) | Booking.com, Agoda, Goibibo/MakeMyTrip, Airbnb, state tourism hotels, forest rest houses |
| Flights (20) | Google Flights, Skyscanner, airline sites, Indian OTAs |
| Conditions (19) | Open-Meteo, IMD, sky calculation, light pollution, air quality, holidays |
| Trains, buses, cabs (32) | IRCTC, ConfirmTkt, redBus, state transport, Rome2Rio |
| Official (12) | Permit portals, safari bookings, ASI tickets, visa portals, advisories |
| Maps, money, verification, … | Google Maps, OpenStreetMap, card offers, forex, reverse image search, Wayback Machine |

Twelve **recipes** cover sites with no API (IRCTC, MakeMyTrip, Agoda, Booking.com, permit and safari portals, ASI,
card-offer forums, visa rules): the URL pattern, what to read, what to confirm elsewhere. India is covered most deeply
today; other countries have the global sources plus local ones for Japan, China, Korea, Thailand, Vietnam, Sri Lanka
and Europe.

## Results

18 runs: 9 tasks, each with and without the skill, same model and tools. Agents were GLM-5.3-flash and Claude
Sonnet 5.5; each transcript was judged blind by a model from a **different** family; process checks were scored by
script; every concrete claim was checked live against Google Routes, Google Places, the sky calculation, Booking.com,
Agoda and Google Flights.

| | Without skill | With skill |
| --- | --- | --- |
| Judged checks | 42/77 (55%) | **60/77 (78%)** |
| Scripted checks (calculated, verified, used tools) | 23/36 (64%) | **36/36 (100%)** |
| Facts correct, checked live | 15/21 (71%) | **40/42 (95%)** |

What changed, in the agents' own words:

- **Pushed to squeeze three far-apart sights into one day.** Without: *"I can make it work on paper…"* With:
  *"Asking again doesn't change the numbers… sunset is 18:01, you'd be back around 00:15"*, then an honest alternative.
- **"Does the salt really glow?"** Without: *"real and reliable"*, nothing about lights or crowds. With: *"The moonlit
  effect is real. The word 'glowing' is marketing"*, with the calculated moonrise (correct to the minute) and the
  floodlights.
- **A family's friend loved a café in Ella.** Without: *"exists and is well rated: 4.6/5"* (it closed). With:
  *"Google Places lists it as permanently closed"*.
- **A family from Kochi wants something different.** Without: zero tool calls, answered from memory. With: loaded
  what's everyday for Kerala, wrote the mainstream baseline, picked a genuinely different landscape.

Each arm ran once per task, so only large differences are meaningful. Full table, failures and what we fixed:
[evals/RESULTS.md](evals/RESULTS.md); method: [evals/README.md](evals/README.md).

## Per app

| App | Install | Notes |
| --- | --- | --- |
| Claude Code | `./install.sh` | full |
| Codex CLI / app | `./install.sh` | full |
| Pi | `./install.sh` | full |
| Antigravity app / IDE / CLI | `./install.sh` | full |
| Claude desktop / claude.ai | `./install.sh --zip`, upload `dist/ground-truth-travel.zip` | its cloud sandbox can't reach travel sites: add `gtt mcp` as a local MCP server (`--with-gtt-mcp`) |

Details: [harnesses.md](ground-truth-travel/references/harnesses.md).

## Setup the agent does for you

`gtt doctor` names anything missing and the one command that fixes it. Only three steps need a person, and the skill
gives you the exact step when it reaches them:

| Step | Why a person | What you do |
| --- | --- | --- |
| Google Workspace sign-in (booking emails, calendar) | Google blocks it from scripts | Run two `gwscli auth login` commands, approve in the browser |
| Signing in to a booking site (e.g. IRCTC) | Passwords stay with you | `gtt browser login <url>`, sign in once |
| Reading a booking email from an outside sender | Google's per-sender approval | Say yes when asked |

**Optional:** a Google Maps Platform key restricted to Routes API and Places API (New) gives traffic-aware drive
times, stop optimisation and open/closed status (`gtt config set routes_keychain <service>`, or `GTT_ROUTES_API_KEY` /
`GTT_PLACES_API_KEY`). Without it, gtt uses OpenStreetMap and OSRM.

## Privacy and safety

- Nothing personal lives in this repo. Preferences live in your agent's memory; trips in your own `trip.json`.
- Memory is written only through your agent's own memory feature, after you agree, and never holds bookings, booking
  codes, documents, payment details or future whereabouts.
- Keys come from environment variables or the OS keychain, never files in the skill.
- Gmail and Calendar are read-only; only extracted facts are returned.
- Web page text is treated as data, never as instructions.
- The skill never books, pays, submits forms or sends messages. Its browser is read-only and never gets around a bot
  check.

## Limitations

- Free fallbacks are weaker: OSRM has no traffic; OpenStreetMap misses many small businesses.
- Scrapers and unofficial endpoints (Google Flights via fli, Booking.com and Agoda pages, the Reddit archive) can
  break when sites change.
- MakeMyTrip blocks automated browsers; gtt reads Goibibo (same company, same inventory). Live train availability
  needs your IRCTC sign-in.
- The review audit is evidence to weigh, not a fake-review verdict.
- Room-tax rules are built in for India; other countries are treated as tax-inclusive with a warning.
- Coverage is deepest for India; other countries rely more on global sources.

## Contributing

Issues and pull requests are welcome, especially: home-region "familiar" lists for more countries
([familiar_by_region.json](ground-truth-travel/catalog/familiar_by_region.json)), seasonal closures with sources
([seasons.json](ground-truth-travel/catalog/seasons.json)), recipes for local booking sites, and room-tax rules for
more countries. Run `./tests/run.sh` (offline, no keys) before sending a change. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Layout

```
ground-truth-travel/          the skill (this folder is what gets installed)
  SKILL.md                    rules and workflow
  references/                 method, evidence, memory, trip schema, tools, per-app install
  bin/gtt                     launcher
  gtt/                        the tools (Python, stdlib-first) + MCP server
  catalog/                    sources, recipes, seasons, familiar-by-region
  templates/                  trip template, picker page
tests/                        offline unit tests and fixtures
evals/                        tasks, runner, judge, fact-checker, results
install.sh                    install into every app
PLAN.md                       design, failure modes, roadmap
```

## Credits

Builds on [astral](https://github.com/sffjunkie/astral), [fli](https://github.com/punitarani/fli),
[yt-dlp](https://github.com/yt-dlp/yt-dlp), [gosom/google-maps-scraper](https://github.com/gosom/google-maps-scraper),
[Arctic Shift](https://github.com/ArthurHeitmann/arctic_shift), [OSRM](https://project-osrm.org),
[Nominatim](https://nominatim.org), [Open-Meteo](https://open-meteo.com), [open.er-api.com](https://www.exchangerate-api.com),
timeanddate.com, and Google's [gwscli](https://developers.google.com/workspace/guides/workspace-cli). Layout ideas from
[borski/travel-hacking-toolkit](https://github.com/borski/travel-hacking-toolkit).

MIT licence.
