# Recursive mode A/B, first cut: results (2026-12-02)

Design: `DESIGN.md` (fixed: no question pass-up; rules from the task presets, #171). Wordcount, 3 runs per arm, run in parallel, each on its own throwaway server and database (ports 8811-8816) torn down after. Haiku for every role, Sonnet for the blind judge. Harness: `harness/` (`run_all.py`, `arms.py`, `common.py`, `judge.py`, `score.py`). Raw data: `out/<run>/`. Rows: `results.jsonl`. Pilot run P1 (arm B, harness bugs found) is in `out/P1`; it is not scored.

**Change from DESIGN.md:** time cap 45 min per run, not 90. The pilot cost about $0.25 per minute per run, so 6 x 90 min would have gone past the $75 cap.

## Results

| run | end | acceptance | own tests | task nodes | depth | B: split/do | too deep / too wide | gaps | invented | questions to user | "no preference" answers | gap-check refusals | USD | min |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A1 | time cap | 1/12 | fail (no code) | 9 | 5 | - | 0 / 1 | 2 | 6 | 26 | 17 | - | 14.77 | 45.6 |
| A2 | time cap | 1/12 | fail (no code) | 8 | 6 | - | 0 / 1 | 3 | 0 | 26 | 10 | - | 12.64 | 45.1 |
| A3 | time cap | 1/12 | fail (no code) | 6 | 4 | - | 0 / 1 | 2 | 3 | 17 | 11 | - | 12.12 | 45.1 |
| B1 | gap check never passed | 1/12 | fail (no code) | 1 | 1 | 0 / 1 | 0 / 1 | 1 | 3 | 12 | 5 | 6 | 1.90 | 9.4 |
| B2 | built | **12/12** | pass (38 tests) | 1 | 1 | 0 / 1 | 0 / 0 | 2 | 1 | 31 | 27 | 6 | 7.83 | 33.7 |
| B3 | built | **12/12** | pass | 1 | 1 | 0 / 1 | 1 / 1 | 2 | 3 | 20 | 7 | 4 | 6.76 | 29.0 |

- 1/12 is the score of an empty repo: the "missing file exits 1" test passes when there's no tool.
- Prompt size per session (first-turn input tokens, median): planner 37.3k (A) / 38.0k (B root); B node decision sessions 30.5k-32.6k; worker 48.9k-49.7k; reviewer 36.7k-37.9k. The node sessions were only about 15% smaller than the planner's. Most of each prompt is Claude Code's own system prompt and tool definitions, not the brief.
- Escalations: 0 in every run. Depth cap hits: 0. Budget cap: not hit.
- Judge quality (1-10): A 6, 4, 6; B 5, 6, 4.

## What happened

- **The recursion was never used.** In all 3 B runs the root put the whole project into a single child, and that child's session chose DO. No node split, so nothing beyond depth 1 was tested. For wordcount, "one worker can do this" is a fair call, so this project can't tell us whether recursion helps.
- **A ran out of time while still planning.** All three A planners were still in levels 5-6 (module specs, test scaffolds, approval rounds) at 45 minutes. No worker had started. A's cost is all planning and review.
- **The gap check dominated B.** Every B run's single task was refused 4-6 times. Each round found new edge cases: stdin name, encoding, total line on error, typographic apostrophe, `--top=N`, separators between reports, what `None` defaults mean. The planner sent each round to the test user, whose answer was usually "No preference, your call." B1 used up the harness's 6 attempts without ever starting a worker.
- **In B2 and B3 the root planner started the worker itself.** It did this during a "fill the gaps" turn, with `planning task start`, against the root brief's "do not start workers". The worker built the tool and the planner merged it. B2's planner then marked the node done without the gap check ever passing. So B's two builds came through the planner's own route, not the harness's DO path.
- Review leftovers: B2 ended with 4 failed reviews on withdrawn notes plus a failed gap check still listed. These were never cleared.

## Reading

- On this project, B produced working builds (2 of 3) at about half A's cost, inside the cap. A built nothing in 45 minutes. That is not evidence that recursion works, since none happened. It mainly shows that "requirements, then one task" is far cheaper than walking 7 levels for a tiny tool.
- The gap check doesn't converge on Haiku. It keeps finding one more unstated detail, and the planner asks the user instead of deciding. This blocked or delayed every B run, and A would have hit the same thing once it reached workers.

## Caveats

- n = 3 per arm. The 45-minute cap cut A off before any build, so the A/B outcome here is mostly about the cap.
- The test user is a Haiku answering from a fixed sheet. It said "No preference, your call" 5-27 times per run, and that is what drove the gap-check loops.
- Asymmetries in the harness. In B, the harness resumes the planner for gap fixes, while A's planner handles its own. In B, the harness merges DO branches; it did no merges here, because the planner merged. B's root got the same planner guidance as A plus an override brief, not a slimmer one.
- Costs are computed from transcript token usage at list prices (Haiku $1/$5 per M, cache write $1.25, cache read $0.10; Sonnet $3/$15). They are not billed amounts.
- The work folders are kept at `~/rec1w/<run>` (repos, worktrees) for inspection. The servers and databases are gone.

## Spend

Total **$60.93**: runs $56.03, pilot P1 about $4.6, judge and test user the rest. The cap was $75.
