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
| `sources [--need] [--region]` | Which sources serve a need and how to reach them | - |

## Google Maps Platform (Routes, Places)

Free allowances are per SKU per month (Routes ~10k, Places Pro ~5k, Enterprise ~1k as of Nov 2026); gtt caps calls
below them (`GTT_CAP_<SKU>_DAY` / `_MONTH` to change; usage in `~/.config/ground-truth-travel/usage.json`).

1. Create a Google Cloud project with billing; enable **Routes API** and **Places API (New)**.
2. Create an API key restricted to those two APIs. Also set a daily quota cap in the Cloud console: that's what stops
   a bill if anything goes wrong.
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

## Browser fallback (last resort)

For sites with no API or that block fetching (Indian OTAs, IRCTC, safari and permit portals, card portals), drive the
user's own logged-in Chrome:

- **Chrome DevTools MCP**: add `npx -y chrome-devtools-mcp@latest --autoConnect` (Chrome with remote debugging
  allowed) or `--browserUrl http://127.0.0.1:9222` to the host's MCP config.
- Or a host browser tool (Claude in Chrome, browser-harness, Antigravity's browser).

Rules: open new tabs, don't touch the user's; read only; never log in, book, pay or submit forms; record which route
answered.

## Optional local tools

- `exiftool` (`brew install exiftool`): fuller metadata than Pillow.
- `c2patool` (github.com/contentauth/c2patool releases): reads Content Credentials.
- `fli` (`pipx install flights`) and `yt-dlp` (`brew install yt-dlp`): otherwise run through `uvx` on demand.

## Secrets and privacy

Keys come from environment variables or the OS keychain, never files in this skill. Personal data (profiles, trips,
bookings) lives where the user keeps trips, not in this folder. Cache: `~/.cache/ground-truth-travel` (delete freely).
