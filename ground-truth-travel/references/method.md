# Method: checklists and judgment

## Stay check

- [ ] Exists, open, right listing (`gtt verify`; one property under several names is common: match by coordinates/phone)
- [ ] Score, review count and date range on at least two platforms, one of them verified-stay (Booking, Agoda,
      MakeMyTrip, Expedia, Airbnb). Small homestays may be on one platform only: then WhatsApp the host for a live
      video of the room and bathroom, and grade C at best.
- [ ] Newest ~20 reviews and every low-star review from the last 12 months read; recurring complaints listed, ordered
      by the party's priorities (`gtt reviews audit --priorities cleanliness,bathroom,food`)
- [ ] Manipulation signs: bursts of top ratings, staff named in many 5-star reviews, one-review accounts, open platforms
      much higher than verified ones, near-identical texts
- [ ] Specific risks: weddings/banquets, renovation, food quality, upkeep, noise, road access, power and water
- [ ] Live price from two sources with time; taxes and fees (`gtt cost`); refund deadline; direct rate by WhatsApp
- [ ] Payment reality: card accepted? UPI only? cash? Nearest ATM?
- [ ] Verdict, confidence grade, and what could disappoint

## Experience check

- [ ] New to this party? Name their nearest comparable and say why this beats it (or drop it)
- [ ] Downside searches done (overrated, crowds, scam, floodlights, closed, "worth it for <their nationality>",
      "<place> vs <their comparable>"), in the local language too
- [ ] Real visitors' recent photos, not brochure images
- [ ] Conditions on the date: light and moon (`gtt sky --at HH:MM`), weather or climate (`gtt weather`), season,
      festivals, crowds (weekends, long weekends, school holidays), smoke/haze, artificial lights
- [ ] Access: permits and when booking opens, opening days/hours, closure days, last-mile transport there and back,
      walking/altitude/heat demands against the party's mobility and health
- [ ] Price and what's included; who benefits from recommending it

## Image check

- [ ] You looked at it yourself (never show an image you haven't seen)
- [ ] `gtt image <file|url>`: camera date/GPS? AI label? editing software? (missing metadata proves nothing)
- [ ] Reverse search (Google Lens, TinEye) to find the original and when it was taken
- [ ] Physics: moon and Milky Way together, moon in the wrong part of the sky or the wrong phase for the date
      (`gtt sky`), long-exposure star trails, impossible light, repeated objects, terrain that isn't the place
- [ ] Say "not what your eyes will see" for long exposures and heavy colour grading

## Plan completeness (what `gtt check` enforces, plus judgment)

- Every day: meals that fit the diet (or marked included by the stay), rest, buffer
- Every transfer: provider, time from a routing source, backup; no road driving after dark on hill roads
- Drive hours within the limit; long days split
- Permits, tickets, booking-open dates and cancellation deadlines listed
- Plan B per day (rain, closure, late train); emergency contacts; offline map pins
- Health: altitude, heat, air quality, motion sickness on hill roads, medicines

## Itinerary economics

1. For each night ask what it unlocks that evening or next morning. Nothing new -> cheapest clean, well-reviewed stay
   near the next start, or cut the night.
2. No second night at the same sight without a stated reason (weather backup, a different event).
3. Spend where it changes the experience (one special night); keep transit nights modest.
4. Count hours, not only money: drive time, check-in/out, rest.
5. Price two whole-trip skeletons; compare total landed cost, drive hours and number of new experiences.
6. Show the trade-off in numbers: "Rs 22k for a second night adds X; Rs 16k at Y adds A, B and C."

## Marketing tells

| Signal | Action |
| --- | --- |
| The source sells the thing (operator, resort, booking site, tourism board) | Use for dates, prices, logistics only |
| Superlatives without specifics ("magical", "glows", "must-see") | Marketing until two first-hand accounts confirm |
| Same phrasing across many sites | Count as one source |
| Evergreen "best X in <year>" lists full of booking links | A list of names to check, nothing more |
| Tidy AI-friendly FAQs with no named sources | Check the claim against a page that actually says it (`gtt cite`) |
| No downside anywhere | Run the downside searches; silence is a warning |
| Influencer post | Paid unless shown otherwise (#ad, "hosted by", tagged property); grade C |

`gtt fetch` reports superlatives per 100 words, specifics, downside mentions, affiliate links and hidden text.

## Escaping the mainstream (without worse picks)

- Ask what the mainstream answer would be first; show how your pick differs.
- Search regional languages, local subreddits and forums, regional news for fairs and seasonal events.
- Well-rated places with moderate review counts are candidates, never evidence (it's also the fake-review footprint).
- Ask locals "where do you take visiting family?", not "what should tourists see?"
- Reverse test: would a foreign tourist rave while this traveller shrugs? Then it's familiar: say so.
- Keep the popular thing when it's genuinely the best option for this party; don't reject by reflex.

## The case against the plan (write it before presenting)

- What is redundant, familiar, or overpriced for what it adds?
- Which money depends on a C or D claim?
- What would a sceptical local cut or change?
- What's the single most likely disappointment, and the fallback?
