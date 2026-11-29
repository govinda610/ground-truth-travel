# trip.json (read by `gtt check`, `gtt cost`, `gtt profile`)

One file per trip, kept in the user's trip folder (not in this skill, not in memory). Example:
`templates/trip.template.json`. Unknown fields are ignored, so add notes freely.

Stays and experiences may carry `"downside"` (shown as "Could disappoint" in the picker) and `"photos"`:
`[{"src": "path or URL", "kind": "visitor|licensed|brochure", "caption": "...", "credit": "author, licence",
"date": "2025-10", "source": "page URL", "seen_by_agent": true, "ai_or_composite": false}]`.

```jsonc
{
  "schema": "gtt.trip/1",
  "name": "...",
  "tz": "Asia/Kolkata",                 // needed for sky checks
  "country": "IN",                      // tax rules for stays (gtt cost)
  "currency": "LKR",                  // currency prices are quoted in at the destination
  "home_currency": "USD",             // the traveller's own currency; totals are converted to it at today's rate
  "card_forex_markup": 0.03,          // 0 for a zero-markup card
  "budget": {"total": 60000},
  "limits": {"max_drive_hours_per_day": 6, "max_active_hours_per_day": 13, "max_altitude_m": 3500},
  "acclimatisation_nights": 1,
  "emergency": {"local": "112", "insurance": "...", "contact": "..."},
  "meal_budget_per_day": 1500,          // optional floor for meals in gtt cost
  "travellers": [{
    "name": "asha", "home": "...", "diet": ["vegetarian"], "mobility": "no long stairs",
    "weights": {"cleanliness": 5, "offbeat": 4, "value": 3},       // 1-5
    "familiar": ["desert", "camel-ride"],                           // tags; experiences with these tags are flagged
    "comparables": {"wildlife": "Kaziranga"}, "done": ["jaisalmer"], // done: names never to suggest
    "non_negotiables": ["clean bathroom", "card payment"], "stated": ["diet"], "inferred": ["offbeat"]
  }],
  "stays": [{
    "id": "s1", "name": "...", "check_in": "2026-12-07", "nights": 2,
    "price_per_night": 5200, "tax_included": false, "fees": 0, "fees_per_night": false,
    "meals_included": ["breakfast", "dinner"], "refundable": true, "cancel_by": "2026-12-01",
    "booking_ref": "..." , "paid": true, "check_in_time": "14:00", "phone": "+91-...", "maps_url": "...",
    "reason": "only needed when a night unlocks nothing new",
    "price_source": {"source": "booking.com", "url": "...", "fetched": "2026-11-27T10:00:00+05:30"}
  }],
  "days": [{
    "date": "2026-12-07",
    "meals_exempt": [],                 // e.g. ["breakfast"] when flying early
    "items": [
      {"type": "transfer", "from": "...", "to": "...", "mode": "car", "provider": "Hotel car / backup: taxi",
       "depart": "08:00", "hours": 3.9, "source": "route:google", "cost": 4000,
       "price_source": {"source": "driver quote", "fetched": "..."}},
      {"type": "meal", "slot": "lunch", "place": "...", "diet_ok": true},
      {"type": "experience", "name": "...", "tags": ["archaeology"], "start": "13:30", "hours": 3, "cost": 300,
       "source": "...", "reason": "why it beats their comparable (if familiar or repeated)",
       "needs_dark_sky": false, "needs_moon": false, "lat": 23.9, "lon": 70.2,
       "needs_booking": true, "booking_opens": "2026-11-15", "sellout_risk": true, "booked": false, "booking_ref": "ASI-ETK-22",
       "cancel_by": "2026-12-01", "refundable": true, "paid": false, "id_needed": "Aadhaar",
       "last_mile": "gypsy from the gate (last return 17:30)", "needs_transfer": false,
       "walking_km": 2, "altitude_m": 1200, "hill_road": false, "heat_c": 38, "indoor": false,
       "phone": "+91-...", "maps_url": "https://maps.google.com/?q=...", "note": "..."}
    ],
    "plan_b": "if the road is blocked: craft villages instead"
  }],
  "claims": [{
    "id": "c1", "text": "...", "type": "experience", "grade": "A",   // type sets staleness (evidence.md)
    "supports": ["stay:s1", "2026-12-07#3"],                         // items whose money depends on it
    "sources": [{"url": "...", "kind": "first-hand", "published": "2026-10-01", "fetched": "...", "quote": "...",
                 "owner_benefits": false}],
    "contradicted": false
  }]
}
```

The first tag of an experience is its primary kind: repeats of the same primary tag on different days are flagged
unless one has a `reason`. Day items are referenced as `YYYY-MM-DD#n` (1-based).
