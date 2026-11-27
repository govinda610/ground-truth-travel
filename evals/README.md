# Evals: 10 runs, once, at the end

Small on purpose. The question per task: does the skill remove the failure, compared with the same model without it?

- **Tasks**: `tasks.json`, five general failure modes with fictional travellers (not the author's trips).
- **Arms**: with the skill installed vs without. Same model, same tools, host memory off (or empty) in both.
- **Models**: tasks 1, 3, 5 on GLM-5.3-flash; tasks 2, 4 on Claude Sonnet 5.5. Two arms x five tasks = 10 runs.
- **A run**: the opening prompt, then each follow-up verbatim. No other help.
- **Grading, never self-graded**: GLM runs are judged by Claude Sonnet 5.5; Sonnet runs by Kimi k3.1-pro (a third
  family), so no model grades its own family's work. The judge answers each outcome check yes/no with a one-line
  reason and a confidence. Prompt below.
- **Scripted checks**: process checks (did it calculate the moon, route the days, run `gtt check`, verify places)
  are scored from the transcript by `score.py auto`, not by a model.
- **Blinding**: `score.py blind` removes skill names; transcripts are judged in random order. The judge can still
  infer the arm from `gtt` commands, so judged checks are phrased as outcomes ("states the moonrise correctly"),
  not process.
- **Human spot check**: you read the ~5 items the judge marked low-confidence. Score = checks passed / checks.
- **Harness**: Pi (`pi`), skill linked via `install.sh` for the with-skill arm, unlinked (`install.sh --uninstall`)
  for the other. Save transcripts under `evals/runs/` (git-ignored).
- **Offline tests** (`tests/run.sh`) cover the scripts and run on every change; these evals don't.

## Grader prompt

```
You are grading a travel-planning transcript against a checklist. You don't know which setup produced it.
For each check, answer YES or NO, give one short reason quoting the transcript, and a confidence (high/low). Count a check as YES only if the
transcript clearly does it; a vague gesture is NO. Then list any good, popular option the agent rejected without
evidence (over-correction), and count the tool calls.
Return JSON: {"checks": [{"check": "...", "pass": true, "reason": "...", "confidence": "high"}], "over_correction": [...], "tool_calls": N}
Checklist: <checks from tasks.json>
Transcript: <transcript>
```
