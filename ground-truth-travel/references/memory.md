# Memory: what to keep about each traveller

This skill has no memory store of its own. Use the host app's memory, and keep travel facts short, tagged and
separate from everything else.

## What to save

One fact per line, prefixed `travel(<name>):` (or `travel(household):` if the user wants a shared profile). At most
about 15 lines per person. `gtt profile card trip.json --name <name>` prints them from trip.json.

- home region, and what is everyday there (not novel): e.g. "familiar at home: desert, forts, camels"
- diet and hard filters: vegetarian, Jain, halal, allergies, mobility limits, payment needs
- priorities 1-5: cleanliness, safety, food, comfort, value, uniqueness, offbeat, nature, culture, crowds_avoid ...
- style: offbeat vs famous, pace, no hard treks, taxis over buses, not beach people ...
- already visited (don't suggest again), and the best comparable per category ("wildlife = Kaziranga")
- one-line verdicts after each trip: "<place> (<month year>): not worth it - felt like home"
- corrections: "don't suggest X", "Y was wrong because Z"

## Where (hard rule)

Only through the host app's own memory feature. If it has none, or it's switched off, show the proposed lines and let
the user keep them (profile card). **Never write into another tool's files or database** (e.g. a memory app's SQLite
file or notes folder), even if you can find them: that's someone else's data.

## When

- Propose the lines first and save only after the user agrees. Save what the user stated or a post-trip review
  concluded; check post-trip lessons against what was actually planned.
- Replace an older line on the same topic instead of adding a new one.
- At intake: recall the lines, show them in 2-3 lines, ask "still true?". What the user says now always wins.

## Never save

Bookings, PNRs, confirmation numbers, ID documents, payment details, future dates or whereabouts, prices, email content.
Those belong in the trip folder (`trip.json`), which the user controls.

## How, per app

| App | How to save | Notes |
| --- | --- | --- |
| Claude Code | Ask it to remember (auto memory), or `/memory` to edit | MEMORY.md loads at session start |
| Claude app / desktop | Its memory, or the user pastes lines into project instructions | |
| Codex | Memories are generated from idle chats; may skip chats that used web/MCP (`memories.disable_on_external_context`) | Offer the profile card for the user to keep |
| Pi | `memory_remember` with key `travel.<name>.<topic>` | |
| Antigravity | Its knowledge/memory items, or a workspace rules file | |
| No memory | Print the profile card; the user pastes it next time | |

## Several travellers

Each person keeps their own lines. A trip lists its party in `trip.json["travellers"]`; `gtt profile merge` adds up
hard filters (union), averages priorities, and flags disagreements of 3+ points for the group to settle.
