# ground-truth-travel

**An Agent Skill that makes AI trip planning sceptical, personal and checked.** It works in Claude Code, Codex, Pi,
Google Antigravity and other apps that support [Agent Skills](https://agentskills.io), plus an MCP server for desktop
apps.

AI travel advice tends to repeat what the web says: "the salt glows under the full moon", "a magical sunset", a 4.9
rating from the hotel's own website, a 3-hour drive that takes 5. It recommends what a foreign tourist would find
exotic, even if it's everyday where you live. It guesses moonrise times, forgets dinner on the last day, and books
three nights for one sight.

This skill gives the agent rules and tools to stop doing that:

- **Judges novelty against you**, not the internet: what's familiar at home, where you've been, your best comparable
  ("a safari? compared with Kaziranga?").
- **Labels every claim**: official, first-hand, review or marketing, with a date and a grade A-D. Marketing is never
  stated as fact; grades the evidence doesn't support are rejected by code.
- **Calculates instead of guessing**: sun and moon (with darkness at a given time), real drive times and the best stop
  order, weather or 10-year climate normals, landed cost with taxes, fees and card forex.
- **Checks that places exist and are open** (a made-up name is reported as not found, not matched to something
  nearby), and that a quoted page really says what's cited.
- **Knows the dates**: public holidays and long weekends, weekly closure days, and which nights are dark enough for
  stars or bright with moonlight; when trains, permits and camps open for booking; altitude, hill-road and heat limits.
- **Audits reviews** for bursts, staff-name clusters, one-review accounts and gaps between verified-stay and open
  platforms, and pulls out the complaints that matter to *you* (cleanliness, food, noise...).
- **Checks the whole plan** before you see it: meals that fit your diet, every transfer with a provider, drive hours,
  moonlight vs "stargazing", nights that unlock nothing new, budget. Verdict: valid, invalid or infeasible.
- **Treats web pages as data**: hidden text aimed at AI agents is flagged and the page excluded.
- **Remembers you through your agent's own memory**: short, tagged preference lines per traveller; never bookings,
  documents or whereabouts.
- **Live prices where there's no API**: hotel names, ratings and prices from Agoda, Booking.com and Goibibo through
  gtt's own headless Chrome (no window, no permission prompts), and flights from Google Flights.
- **Travels with you**: a two-person picker page (photos marked visitor vs brochure, a route sketch, private votes,
  vetoes win, export back to the agent), a booking ledger with cancellation deadlines, a printable day sheet, "what's
  happening now", and a price watch that tells you when a refundable booking got cheaper.

## Quick start

```bash
git clone https://github.com/govinda610/ground-truth-travel
cd ground-truth-travel
./install.sh --with-websearch   # skill into Claude Code, Codex, Pi, Antigravity + web search/fetch tools for all of them
gtt doctor                       # what works here and what to set up next (should be all green)
```

One command, no API keys. It links the skill into every app it finds, installs the web research tools
([web-search-mcp](https://github.com/govinda610/web-search-mcp): search, page fetch, YouTube transcripts, Reddit) and
registers them in each app, and puts `gtt` on your PATH. If your agent already has web search, plain `./install.sh`
is enough.

Needs: git and [uv](https://docs.astral.sh/uv/). Recommended: Docker (for the self-hosted search backend; without it
search still works through DuckDuckGo, which rate-limits) and Google Chrome (for live hotel prices on sites with no
API; headless, its own profile, no prompts). Python 3.9+; `bin/gtt` uses uv to add two small packages (astral,
Pillow) and to run `fli`/`yt-dlp` on demand.

Then ask your agent something like: *"We're two vegetarians from Pune, 5 days in late March, want somewhere genuinely
different from the Western Ghats, clean bathrooms matter most. Plan it."*

## The tools

Every command prints JSON, so any agent (or you) can use them.

```bash
gtt sky --lat 23.72 --lon 69.48 --date 2026-11-24 --tz Asia/Kolkata --at 19:30
#  moonrise 17:41, full, 100% lit; at 19:30 "bright moonlight: stars and Milky Way washed out"
gtt route "Bhuj" "Dholavira" "Mandvi" "Dhordo" "Bhuj" --optimize      # best order + real drive times
gtt verify "Some Resort, Town" "Some Cafe, Town"                      # exists? open? ambiguous?
gtt dates --country IN --start 2027-01-22 --end 2027-01-28 --closed Monday   # holidays, closures, long weekends
gtt moon --lat 23.72 --lon 69.48 --start 2026-12-20 --end 2027-01-05 --tz Asia/Kolkata
gtt check my-trip.json                                                # the plan checker
gtt hotels Bhuj --checkin 2026-12-26 --nights 2                       # live prices: Agoda, Booking.com, Goibibo
gtt season "Gir safari" --date 2027-08-10                             # closed: monsoon (16 Jun-15 Oct)
gtt picker my-trip.json                                               # the page you both vote on
gtt trip ledger my-trip.json                                          # bookings and cancellation deadlines
gtt reviews audit reviews.json --summary booking=7.1/10:412 --priorities cleanliness,food
gtt fetch https://example.com/top-10 --query "crowds"                 # visible text + marketing/injection flags
gtt sources --need trains --region IN                                 # which of 212 sources to use, and how
```

Full list: `gtt help` or [references/tools-and-setup.md](ground-truth-travel/references/tools-and-setup.md).

| Area | Commands | Works without keys? |
| --- | --- | --- |
| Conditions | `sky`, `weather`, `holidays`, `dates`, `moon`, `season` | yes |
| Routes and places | `route`, `matrix`, `places`, `verify` | yes (OpenStreetMap); better with a Google key |
| Evidence | `fetch`, `cite`, `reviews`, `reddit`, `youtube`, `image` | yes |
| Prices | `flights`, `hotels`, `cost`, `watch` | yes (hotels need Chrome installed) |
| Plan | `check`, `cost`, `profile`, `sources`, `recipe`, `picker`, `choices`, `trip` | yes |
| Your bookings | `mail`, `calendar` (read-only) | needs Google's `gwscli` sign-in |
| Sites with no API | `fetch` (escalates by itself), `browser`, `recipe` | yes / Chrome installed |

## Setup the agent can do for you

`gtt doctor` names anything missing and the one command that fixes it. Only three things need a person, and the skill
hands you the exact step when it reaches them:

| Step | Why a person | What you do |
| --- | --- | --- |
| Google Workspace sign-in | Google blocks it from scripts | Run two `gwscli auth login` commands in a terminal, approve in the browser |
| Signing in to a booking site (e.g. IRCTC) for availability | Passwords stay with you | `gtt browser login <url>`, sign in once in that window |
| Approving reading of a booking email | Google's per-sender check | Say yes when the agent asks |

Everything else (keys from the keychain, Chrome, search backend, MCP registration) is done by the installer or
`gtt config`.

## Optional setup

- **Google Routes + Places** (better drive times, stop optimisation, open/closed status): an API key restricted to
  Routes API and Places API (New) as `GTT_ROUTES_API_KEY` / `GTT_PLACES_API_KEY`. Calls are capped below Google's free
  monthly allowances.
- **Booking emails and calendar**: Google's official `gwscli` with an OAuth client marked as an AI agent, read-only.
  Steps in [tools-and-setup.md](ground-truth-travel/references/tools-and-setup.md#google-workspace-booking-emails-calendar-read-only).
- **Full review sets**: [gosom/google-maps-scraper](https://github.com/gosom/google-maps-scraper) via Docker.
- **Sites with no API** (Indian booking sites, IRCTC, permit portals): `gtt recipe <id>` says how to read them; most
  load with plain HTTP, the rest render in your own Chrome (`gtt browser`).
- **Plug-and-play setup:** `gtt doctor` reports what's missing and prints the exact step, so the agent can hand it to
  you. One Google key can serve Routes, Places and the Maps tools.

## Per app

| App | Install | Notes |
| --- | --- | --- |
| Claude Code | `./install.sh` (links `~/.claude/skills`) | full |
| Codex CLI / app | `./install.sh` (links `~/.agents/skills`) | full; MCP config in harnesses.md |
| Pi | `./install.sh` (links `~/.agents/skills`) | full |
| Antigravity app / IDE / CLI | `./install.sh` (links the `~/.gemini/...` skill folders) | full |
| Claude desktop / claude.ai | `./install.sh --zip`, upload `dist/ground-truth-travel.zip` | cloud sandbox can't reach travel sites: add `gtt mcp` as a local MCP server |

Details: [references/harnesses.md](ground-truth-travel/references/harnesses.md).

`./install.sh --with-gtt-mcp` also registers `gtt` itself as an MCP server (one tool) for desktop apps without a shell;
`./install.sh --uninstall` removes every link and registration it made.

## Privacy

- Nothing personal lives in this repo. Your preferences live in your agent's memory; trips in your own `trip.json`.
- Keys come from environment variables or the OS keychain.
- Gmail and Calendar are read-only; only extracted facts (dates, booking codes, amounts) are returned, and Google's
  per-sender approval is passed to you.
- The skill never books, pays or sends messages.

## Layout

```
ground-truth-travel/          the skill (this folder is what gets installed)
  SKILL.md                    rules and workflow (short; details load on demand)
  references/                 method, evidence, memory, trip schema, tools, harnesses
  bin/gtt                     launcher
  gtt/                        the tools (Python, stdlib-first) + MCP server
  catalog/sources.json        212 sources by need and region
  templates/trip.template.json
tests/                        offline unit tests and fixtures (./tests/run.sh)
evals/                        5 tasks, with vs without the skill
install.sh                    link into every app; --zip for Claude desktop
PLAN.md                       design, status, next steps
```

## Notes on Google and Reddit (checked Nov 2026)

- **Gmail**: Google requires AI agents to use its MCP servers or `gwscli` with an OAuth client marked as an agent.
  The one-time sign-in is a human step (Google blocks it from scripts). Reading mail from an outside sender then
  triggers Google's own "allow once?" prompt; gtt passes that question to you and reads nothing until you answer.
  This is Google's human-in-the-loop control, not something the skill can switch off.
- **Reddit**: its JSON endpoints return 403 even inside a logged-in browser, and the official API needs a manual
  approval review. `gtt reddit` uses the free Arctic Shift archive; recent threads may lag.
- **The browser**: gtt uses its own Chrome profile, headless, so you never see a window or Chrome's "Allow remote
  debugging?" prompt (that prompt only guards your everyday profile). For sites that need your sign-in (IRCTC),
  `gtt browser login <url>` opens that profile once for you to log in. MakeMyTrip blocks automated browsers, so gtt
  reads Goibibo (same company, same hotels) instead; it never tries to get around a bot check.

## Limitations

- Free fallbacks are weaker: OSRM has no traffic; OpenStreetMap misses many small businesses ("unconfirmed", not
  "doesn't exist").
- Google's Places API returns only 5 reviews; full audits need a scrape.
- Scrapers and unofficial endpoints (Google Flights via fli, Arctic Shift, YouTube via yt-dlp) can break.
- The review audit is evidence to weigh, not a fake-review verdict.
- Room-tax rules are built in for India only so far; other countries are treated as tax-inclusive with a warning.

## Credits

Builds on [astral](https://github.com/sffjunkie/astral), [fli](https://github.com/punitarani/fli),
[yt-dlp](https://github.com/yt-dlp/yt-dlp), [gosom/google-maps-scraper](https://github.com/gosom/google-maps-scraper),
[Arctic Shift](https://github.com/ArthurHeitmann/arctic_shift), [OSRM](https://project-osrm.org),
[Nominatim](https://nominatim.org), [Open-Meteo](https://open-meteo.com), and Google's
[gwscli](https://developers.google.com/workspace/guides/workspace-cli). Layout ideas from
[borski/travel-hacking-toolkit](https://github.com/borski/travel-hacking-toolkit).

MIT licence.
