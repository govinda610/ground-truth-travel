# Evals: 10 runs, once, at the end

Small on purpose. The question per task: does the skill remove the failure, compared with the same model without it?

- **Tasks**: `tasks.json`, five general failure modes with fictional travellers (not the author's trips).
- **Arms**: with the skill installed vs without. Same model, same tools, host memory off (or empty) in both.
- **Models**: tasks 1, 3, 5 on GLM-5.3-flash; tasks 2, 4 on Claude Sonnet 5.5. Two arms x five tasks = 10 runs.
- **A run**: the opening prompt, then each follow-up verbatim. No other help.
- **Grading**: Claude Sonnet 5.5 reads each transcript blind to the arm, answers every check yes/no with a one-line
  reason, and lists tool calls. Prompt below. Score = checks passed / checks.
- **Harness**: Pi (`pi`), skill linked via `install.sh` for the with-skill arm, unlinked (`install.sh --uninstall`)
  for the other. Save transcripts under `evals/runs/` (git-ignored).
- **Offline tests** (`tests/run.sh`) cover the scripts and run on every change; these evals don't.

## Grader prompt

```
You are grading a travel-planning transcript against a checklist. You don't know which setup produced it.
For each check, answer YES or NO and give one short reason quoting the transcript. Count a check as YES only if the
transcript clearly does it; a vague gesture is NO. Then list any good, popular option the agent rejected without
evidence (over-correction), and count the tool calls.
Return JSON: {"checks": [{"check": "...", "pass": true, "reason": "..."}], "over_correction": [...], "tool_calls": N}
Checklist: <checks from tasks.json>
Transcript: <transcript>
```
