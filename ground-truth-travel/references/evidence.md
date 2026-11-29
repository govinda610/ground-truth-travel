# Evidence: tiers, grades, staleness, citations

## Source tiers (`kind` in trip.json claims)

| kind | Examples |
| --- | --- |
| `official` | Permit portals, government/forest department sites, operator timetables, ASI ticket pages |
| `first-hand` | Forum trip reports, Reddit/Team-BHP posts, vlogs and their comments, from people who went and paid |
| `measured` / `live` | Tool output: `gtt route`, `gtt sky`, a live price or availability you fetched |
| `verified-review` | Booking, Agoda, MakeMyTrip, Expedia, Airbnb reviews (only guests can post) |
| `open-review` | Google Maps, Tripadvisor (anyone can post) |
| `marketing` | The business itself, tour operators, tourism boards, listicles, influencer posts |

Set `owner_benefits: true` when the source gains if you believe it.

**What counts as first-hand:** the writer visited and shows it: a date or season, what they paid or how they got
there, something specific only a visitor would know, ideally a downside. Not first-hand: travel blogs with booking or
affiliate links, "top 10" lists, Quora answers without a visit, influencer posts (assume paid), AI summaries, the
business's own pages. Those are `marketing` (or hearsay) whatever they say.

**Sensory claims** ("glows", "magical", "silver", "breathtaking") are never graded above C on their own: confirm the
conditions behind them (moon, lights, crowds, season) by calculation or official data, and say what eyes actually see.

## Grades (enforced by `gtt check`)

| Grade | Rule | Shown as |
| --- | --- | --- |
| A | 2+ independent first-hand/official/measured sources (different sites), all within 12 months | Stated plainly |
| B | One such source | Stated, source named |
| C | Only reviews, marketing, or old sources | "Unverified", with what would confirm it |
| D | Contradicted, or the cited page doesn't say it (`gtt cite` fails), or no source | Dropped, contradiction explained |

Anything that costs money or carries the trip's main moment needs A or B. When sources disagree, show both and say
which you trust and why.

## Staleness (re-check when older)

price / availability / weather: 1 day · hours: 7 days · business status, reviews, permits, event dates: 30 days ·
general facts and experience character: 1 year.

## Citing

Open the page (`gtt fetch <url>`), quote the exact words, and confirm with `gtt cite <url> "<quote>"`. A failed cite
downgrades the claim to D. Never cite a search snippet or a page you couldn't open.

## Symmetry

A negative claim needs the same evidence as a positive one. Separate structural problems (floodlights, crowds, closed
road, chronic hygiene complaints) from one-off bad days (one rude waiter). Compare a place's complaint rate with
similar places before calling it overrated.

## Reviews

- Read newest first and every low-star review from the last 12 months.
- A big gap between open and verified-stay platforms is a warning sign; so are bursts, staff-name clusters and
  one-review accounts. `gtt reviews audit` measures them; its result is evidence, not a verdict.
- Google's API gives at most 5 reviews plus a Gemini summary: a lead, not a sample. For a real set, scrape with
  gosom/google-maps-scraper and `gtt reviews import-gosom`.
