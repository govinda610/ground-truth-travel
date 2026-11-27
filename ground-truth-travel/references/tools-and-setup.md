# Tools and setup

Every command prints one JSON object; `ok: false` comes with `error`, `message` and usually a `hint`.
Run `bin/gtt doctor` to see what works in the current environment.

## Commands

| Command | Does | Needs |
| --- | --- | --- |
| `doctor [--quick]` | Capabilities and the next setup step for each gap | - |
| `sky --lat --lon --date --tz [--days N] [--at HH:MM]` | Sun/moon times, phase, illumination; darkness at a time | astral (bin/gtt adds it) |
| `route STOP... [--optimize] [--mode] [--depart RFC3339]` | Drive time/distance; best order of middle stops | Google key, else OSRM |
| `matrix --from A B --to C D` | Times from each origin to each destination (compare bases) | Google key, else OSRM |
| `places QUERY [--level basic\|ratings\|reviews] [--near lat,lon]` | Find places; ratings; up to 5 reviews | Google key, else OSM |
| `verify NAME...` | Exists? open? ambiguous? stale (no review in 90 days)? | Google key, else OSM |
| `weather --lat --lon --date [--days]` | Forecast (<=14 days) or 10-year normals | - (Open-Meteo) |
| `holidays --country IN --year 2027`, `dates --country --start --end [--closed Monday]`, `moon --lat --lon --start --end --tz` | Public holidays and crowds, long weekends, weekly closures; best nights for stars vs moonlight | - (timeanddate.com) |
| `fetch URL [--query words] [--max-chars]` | Visible text, hidden/AI-aimed text flags, marketing signals; archived | - |
| `cite URL "quote"` | Does the page really say it? | - |
| `check trip.json` | Meals, transfers, drive hours, overlaps, sky, filler nights, familiar/done, budget, grades | - |
| `cost trip.json` | Landed cost: room tax, fees, forex markup, budget gap | - |
| `profile merge\|card trip.json` | Combine a party's preferences; memory lines for one traveller | - |
| `reviews audit FILE [--summary p=s/scale:n] [--priorities ...]` | Bursts, platform gaps, staff names, duplicates, complaints | - |
| `reviews import-gosom results.jsonl` | Convert a google-maps-scraper scrape to review records | - |
| `reddit search PLACE [--downside] [--sub X]`, `reddit comments ID` | First-hand Reddit posts/comments (Arctic Shift archive) | - |
| `youtube search\|transcript\|comments` | Vlogs, captions, comments | yt-dlp (or uvx) |
| `flights FROM TO DATE [--return] [--adults]` | Google Flights fares | fli (or uvx) |
| `mail search [--query]`, `mail facts THREAD` | Booking emails, extracted facts only | gwscli, signed in |
| `calendar --start --end` | Events in a window | gwscli, signed in |
| `image FILE\|URL` | EXIF, AI labels, C2PA | Pillow (bin/gtt adds it); exiftool/c2patool optional |
| `sources [--need] [--region]`, `recipe <id>` | Best sources for a need; how to read sites with no API | - |
| `hotels PLACE --checkin D [--nights] [--site agoda\|booking\|goibibo]` | Live hotel names, ratings, review counts, prices | Chrome installed |
| `season PLACE --date D` | Known closures: safaris, mountain passes, festival camps, weekly closures | - (catalog/seasons.json) |
| `watch flight\|hotel ...`, `watch check\|list\|remove` | Record a price after booking; report drops worth rebooking | fli / Chrome |
| `picker trip.json`, `choices file.json` | Build the self-contained picker page; read the exported votes | - |
| `trip now\|day\|ledger trip.json` | During-trip: what's next, printable day sheet, booking ledger | - |
| `browser status\|start\|stop\|login\|page\|fetch` | gtt's own headless Chrome for JavaScript sites | Chrome installed |
| `sources [--need] [--region]` | Which sources serve a need and how to reach them | - |

## Settings that stick (`gtt config`)

`gtt config set fetch_mcp http://127.0.0.1:8765/mcp`, `gtt config set routes_keychain <service>` and so on write
`~/.config/ground-truth-travel/config.json`, which gtt reads in every app and shell (agents' shells often skip
`.zshrc`). Environment variables still win. Secrets are refused: keep keys in the keychain.

## Host fetch relay

When gtt's own HTTP is blocked (Claude desktop's cloud sandbox, a restricted Codex sandbox), let the host's fetch
tool fetch and hand the HTML to gtt, so the same visible-text, injection and marketing analysis runs:

- `export GTT_FETCH_MCP=http://127.0.0.1:8765/mcp` (any streamable-HTTP MCP server with a fetch tool;
  `GTT_FETCH_MCP_TOOL` names the tool, default `fetch_page`; `GTT_FETCH_MCP_HEADERS` for auth). gtt calls it only
  after its own HTTP is blocked. These tools return extracted text, so hidden-text checks see less.
- `export GTT_FETCH_CMD='curl -sL --max-time 30 -A Mozilla/5.0'` (any command; `$1` is the URL, or it is appended)
- or `export GTT_FETCH_FILE=/tmp/gtt_host.html`: the agent fetches the page with its own tool into that file, then
  runs `gtt fetch <url>`.
- A web-search MCP with fetch/extract tools works well this way.

## Sites with no API (recipes)

`gtt sources --need stays --region IN` lists them; `gtt recipe makemytrip-hotels` gives the URL pattern, the fields
to read and what to confirm elsewhere. `gtt fetch` escalates automatically; `gtt browser page <url> --query "₹ rating"`
renders a JavaScript page in gtt's headless Chrome. Read only.

Checked 2026-11-28, headless: Booking.com, Agoda, Goibibo, IRCTC (search), ConfirmTkt, Gir/Rann permit portals work.
MakeMyTrip blocks automated browsers: use Goibibo (same group, same inventory). TechnoFino/Cloudflare sites need a
host fetcher with a stealth browser (GTT_FETCH_MCP) or the user.

## Scheduling the price watch

`gtt watch check` is a plain command; schedule it however the machine does. macOS/Linux cron, daily at 09:00:
`0 9 * * * $HOME/.local/bin/gtt watch check >> $HOME/.config/ground-truth-travel/watch.log 2>&1`

## Google Maps Platform (Routes, Places)

Free allowances are per SKU per month (Routes ~10k, Places Pro ~5k, Enterprise ~1k as of Nov 2026); gtt caps calls
below them (`GTT_CAP_<SKU>_DAY` / `_MONTH` to change; usage in `~/.config/ground-truth-travel/usage.json`).

1. Create a Google Cloud project with billing; enable **Routes API** and **Places API (New)**.
2. Create an API key restricted to those two APIs. Also set a daily quota cap in the Cloud console: that's what stops
   a bill if anything goes wrong. From the command line:
   `gcloud services api-keys update <key> --api-target=service=routes.googleapis.com --api-target=service=places.googleapis.com`
   (to add Places to an existing key, list every service again: the flag replaces the whole list).
3. Give it to gtt: `export GTT_ROUTES_API_KEY=...` and `GTT_PLACES_API_KEY=...` (or one `GOOGLE_MAPS_API_KEY`).
   On macOS you can keep keys in the keychain and set `GTT_ROUTES_KEYCHAIN=<service>` / `GTT_PLACES_KEYCHAIN=<service>`.

Notes: Places returns at most 5 reviews plus a Gemini summary. Stop-order optimisation needs the Routes API (the
hosted Maps agent tools MCP can't reorder stops). Without keys gtt uses OSRM/Nominatim: free, no traffic, thin on
businesses (an OSM miss means "unconfirmed", not "doesn't exist").

## Google Workspace (booking emails, calendar), read-only

Google requires AI agents to reach Gmail/Calendar through its MCP servers or the official `gwscli`, with an OAuth
client marked "Use this client for an AI-powered agent" (enforced from 1 Feb 2027).

1. Console, **Personal mode onboarding** (`console.cloud.google.com/auth/overview/personal`): Desktop app, tick
   "AI-powered agent", download the client JSON. (No CLI exists for the agent flag.)
2. Enable APIs on that project: `gcloud services enable gmail.googleapis.com calendar-json.googleapis.com
   gmailmcp.googleapis.com calendarmcp.googleapis.com --project <id>`
3. Install gwscli: download `https://dl.google.com/workspace-cli/install.sh`, read it, run it (installs to ~/.local/bin).
4. `gwscli auth setup --oauth_client_file=<client.json>`; `gwscli logging off` (its telemetry can hang the CLI).
5. **The user** runs, in their own terminal: `gwscli auth login gmail --bundle=readonly` and
   `gwscli auth login calendar --bundle=readonly`. gwscli prints a URL (it doesn't open a browser) and waits on
   localhost. An agent must not run this itself; it hangs.
6. Reading mail from an outside sender triggers Google's "allow once?" prompt. `gtt mail` returns
   `needs_user_approval` with the subjects; re-run with `--user-approved` only after the user says yes.

Desktop apps can instead add the hosted servers (`https://gmailmcp.googleapis.com/mcp/v1`,
`https://calendarmcp.googleapis.com/mcp/v1`) with the same agent-marked client.

## Full review sets (gosom/google-maps-scraper)

```bash
mkdir -p gmaps-output && printf '%s\n' 'Hotel Name, Town' > gmaps-queries.txt
docker run --rm -v gmaps-playwright-cache:/opt -v "$PWD/gmaps-queries.txt:/queries.txt:ro" -v "$PWD/gmaps-output:/out" \
  gosom/google-maps-scraper -input /queries.txt -json -results /out/results.jsonl -depth 1 -extra-reviews -exit-on-inactivity 3m
bin/gtt reviews import-gosom gmaps-output/results.jsonl --scraped $(date +%F) > reviews.json
bin/gtt reviews audit reviews.json --summary booking=8.1/10:240 --priorities cleanliness,bathroom
```

Google may expose only a sample of reviews to anonymous browsers.

## The browser (gtt's own Chrome profile)

gtt keeps its own Chrome profile at `~/.config/ground-truth-travel/chrome` and starts it headless on demand (port
9333; `GTT_CHROME_PORT` to change, `GTT_CHROME` for another Chromium browser). Chrome's "Allow remote debugging?"
prompt applies only to a person's everyday profile, so this one never prompts and never opens a window.

- `gtt browser page <url>` renders a page and returns visible text; `gtt browser fetch <url>` calls an endpoint from
  inside the site's origin.
- `gtt browser login <url>`: the only visible step. Opens gtt's profile in a window so the user signs in once (e.g.
  IRCTC); cookies persist and later headless runs reuse them. The agent never types passwords.
- `gtt browser stop` when done; `gtt browser status` shows what's running.
- Opt in to the user's everyday Chrome with `GTT_BROWSER=user` (needs chrome://inspect/#remote-debugging; Chrome
  then prompts per connection).
- Alternatives the host may already have: Chrome DevTools MCP (`npx -y chrome-devtools-mcp@latest`), Claude in
  Chrome, browser-harness, Antigravity's browser.

Rules: read only; never book, pay or submit forms; never get around a bot check; record which route answered.

Reddit: its JSON endpoints answer 403 even inside a logged-in browser, so `gtt reddit` uses the Arctic Shift archive
over plain HTTP; fall back to a web search for very recent threads.

## Optional local tools

- `exiftool` (`brew install exiftool`): fuller metadata than Pillow.
- `c2patool` (github.com/contentauth/c2patool releases): reads Content Credentials.
- `fli` (`pipx install flights`) and `yt-dlp` (`brew install yt-dlp`): otherwise run through `uvx` on demand.

## Secrets and privacy

Keys come from environment variables or the OS keychain, never files in this skill. Personal data (profiles, trips,
bookings) lives where the user keeps trips, not in this folder. Cache: `~/.cache/ground-truth-travel` (delete freely).
