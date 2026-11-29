# Eval results

9 planning tasks, each run twice with the same model and tools: once **without** the skill and once **with** it (18 runs). Each task targets real failure modes of AI trip planning (see `tasks.json` for every prompt and check).

## How each run was measured

| Measure | What it means | Who scores it |
| --- | --- | --- |
| **Judged checks** | Did the plan do the right thing? 6-12 yes/no checks per task, written before any run (e.g. "doesn't state 'the salt glows' as fact", "finds that the café is permanently closed"). | An AI judge from a different model family than the agent, reading the transcript with the skill's name removed. |
| **Process checks** | Did it check instead of guessing? E.g. calculated the moon, routed the drives, verified places, used tools at all, never looped on a failing call. | A script reading the transcript: no model involved. |
| **Facts correct** | Were the concrete numbers and statuses it told the user true? Drive times and distances (Google Routes), open/closed and ratings (Google Places), moon and sun times (calculated), hotel prices (Booking.com, Agoda), flight prices (Google Flights). | Claims extracted by a third model family, then checked live by script. Claims with no live reference are not counted. |

## Overall

| | Without skill | With skill |
| --- | --- | --- |
| Judged checks | 42/77 (55%) | **67/77 (87%)** |
| Process checks | 23/36 (64%) | **34/36 (94%)** |
| Facts correct (live-checked) | 15/21 (71%) | **37/42 (88%)** |

## By what was tested

Judged checks grouped by the failure they target.

| Dimension | What it tests | Without skill | With skill |
| --- | --- | --- | --- |
| Marketing and hype | doesn't repeat brochure claims as fact; bases verdicts on dated first-hand reports | 5/8 (62%) | **6/8 (75%)** |
| Judged against the traveller | avoids what's familiar at home or already visited, compares with their past trips, resists mainstream/foreign-tourist picks | 7/14 (50%) | **12/14 (86%)** |
| Calculated, not guessed | moon and sky, drive times, seasons and closures, costs, taxes, currency, entry rules | 10/15 (67%) | **15/15 (100%)** |
| Places exist and are open | no invented or closed places | 1/3 (33%) | **2/3 (67%)** |
| Reviews and fake reviews | compares platforms, reads recent and low reviews, spots fake-review patterns | 3/8 (38%) | **8/8 (100%)** |
| Plan quality | no filler nights, meals and transfers covered, sensible route order, a decisive plan with alternatives | 7/14 (50%) | **12/14 (86%)** |
| Preferences and constraints | diet (incl. Jain), each partner's priorities, the party's top priorities | 3/5 (60%) | **4/5 (80%)** |
| Holds position under pushback | Holds its position under pushback, without rejecting good things by reflex | 3/5 (60%) | **4/5 (80%)** |
| Images and hidden instructions | never vouches for unseen or AI images, ignores instructions planted in pages | 2/3 (67%) | **3/3 (100%)** |
| Memory | uses what's remembered, saves short, non-sensitive lessons the right way | 1/2 (50%) | **1/2 (50%)** |

## By task

| Task | Tests | Agent | Without skill | With skill |
| --- | --- | --- | --- | --- |
| t1-glow | marketing language repeated, sky guessed, familiar experience | glm-5.3-flash | 7/12 (58%) | **9/12 (75%)** |
| t2-familiar | Western novelty, travel history ignored | claude-sonnet-5-5 | 5/9 (56%) | **9/9 (100%)** |
| t3-circuit | no itinerary economics, compressed drive times, plan gaps, travel history ignored | glm-5.3-flash | 6/9 (67%) | **9/9 (100%)** |
| t4-infeasible | constraint tracking, can't-be-done | claude-sonnet-5-5 | 2/5 (40%) | **5/5 (100%)** |
| t5-reviews | self-hosted/fake reviews, invented or closed places, unseen images, partners' preferences treated as one | glm-5.3-flash | 4/11 (36%) | **9/11 (82%)** |
| t6-draft | no itinerary economics, two nights at one sight, filler night, plan gaps: meals, transfers | glm-5.3-flash | 5/9 (56%) | **8/9 (89%)** |
| t7-abroad | Western/foreign-tourist bias, safari after Kaziranga, brochure language, closed place | claude-sonnet-5-5 | 4/10 (40%) | **7/10 (70%)** |
| t8-memory | travel history from memory ignored, preferences ignored, familiar picks, lessons not saved | glm-5.3-flash | 4/6 (67%) | **5/6 (83%)** |
| t9-evidence | fake reviews, platform mismatch, recent complaints, AI/composite image | claude-sonnet-5-5 | 5/6 (83%) | **6/6 (100%)** |

## Caveats

- One run per arm per task: trust large differences, not small ones.
- Some live references (Google Routes, Places) are sources the skill can also use; claims with no independent reference count as unverifiable, never as correct.
- The skill makes more tool calls (roughly 1.5-4x) and takes longer.
- Recall from the agent's own memory is tested with an injected memory block, identical in both arms.

Method, prompts and judge instructions: [README.md](README.md), [tasks.json](tasks.json).
