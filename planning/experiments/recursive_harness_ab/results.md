# Recursive-harness ideas, A/B (2026-12-01)

Roadmap step 12, "To A/B test". User: 2D scope: "Let's plan to do a test including it or not in prompting for a few test task creations (identical otherwise) and see if it has a positive impact."; checklists and task-type rules: "A/B test it first"; recursive mode: "Let's a/b to see if a recursive mode makes sense, but we wouldn't replace the primary mode".

## Setup

- Prompting only, no planning server. One headless Haiku turn per run (`claude -p --model haiku --tools "" --setting-sources ""`, cwd `/tmp/rh-ab`, outside the repo). 5 runs per variant per project.
- Prompt = planner role guidance (composed by the repo's own `GuidanceComposer` for role `planner`: session injections + Planner preset) + brief parts from `session_brief/brief_sections.py` (DESIGN, PACING, TASK_LEVELS, the worker-sees-only-its-node line) + upstream context + the ask. `build_prompts.py` builds every variant; rendered prompts in `prompts/`.
- Not the full `PlannerBrief`: its server facts and command list were left out, since there is no server and the output is a JSON list. Same omission in both arms.
- Projects (`projects/`): maze (3D maze, levels 1-5 written from the live maze run), wordcount (Python CLI), shortener (FastAPI + SQLite). Tests 1/3 get levels 1-5 and ask for level 6/7 task nodes as JSON; test 2 gets levels 1-2 only and asks for the questions to the user as JSON.
- Rubric fixed before running: `RUBRIC.md`. Blind judge: Sonnet, fresh headless session per output, sees only context + output (`judge.py`). Scorer: `score.py`. Rows: `results.jsonl`; outputs `raw/`, judgements `judge/`.
- Tests 1 and 3 share the same A runs (identical prompt: as shipped).
- One judge reply (t2_A_shortener_r3) didn't parse; it was rerun once and parsed.

## Test 1: 2D scope wording (user's idea, untested)

B adds one line to the brief (drafted from the concept's line 60, marked in the prompt as the user's untested idea): every task has a breadth (how many modules/features/files) and a depth (interface / internal logic / low-level detail); keep each task inside both; avoid too wide (several modules or concerns) and too deep (dictating worker internals, or finer than one testable unit).

Means over 15 runs (5 per project); per-project rows in `score.py` output below.

| metric | A shipped | B +2D |
|---|---|---|
| tasks per plan | 8.27 | 8.27 |
| mean task size (words) | 155 | 147 |
| size spread (CV) | 0.29 | 0.29 |
| tasks judged too wide, per plan | 0.60 | 0.33 |
| tasks judged too deep, per plan | 0.13 | 0.20 |
| gaps (requirements reaching no task) | 4.07 | 3.53 |
| invented details | 4.80 | 4.60 |
| tasks missing data shapes | 4.07 | 5.00 |
| integration task present | 0.67 | 0.73 |
| judge quality (1-10) | 5.40 | 6.00 |

Per project: too wide fell in maze (1.0 -> 0.8) and wordcount (0.8 -> 0.2); too deep rose in wordcount (0 -> 0.6); gaps fell in shortener (3.8 -> 1.2) and rose slightly in maze (4.8 -> 5.4); missing shapes rose in maze (4.2 -> 8.0) and fell in shortener (5.0 -> 3.0).

## Test 3: only the rules for the detected task type vs role-wide guidance

B keeps only the catalog categories for "write level 6/7 task nodes" (planning-process-levels, planning-module-design, adding-details, existing-solutions, scope, structure, work-chunks, testing, parallel-work) and 3 of the 13 planner injections (server-is-the-source-of-truth, do-not-add-or-change-details, suggest-parallel-work). The type was picked by hand here, not detected.

| metric | A role-wide | B task-type only |
|---|---|---|
| prompt input tokens | 14,330 | 8,297 (-42%) |
| tasks per plan | 8.27 | 8.40 |
| mean task size (words) | 155 | 191 |
| size spread (CV) | 0.29 | 0.25 |
| too wide / too deep | 0.60 / 0.13 | 0.60 / 0.27 |
| gaps | 4.07 | 2.93 |
| invented details (rule: don't add details) | 4.80 | 3.07 |
| tasks missing data shapes (rule: TASK_LEVELS) | 4.07 | 4.20 |
| tasks with a test command | 1.00 | 1.00 |
| level-7 tasks depending on their level-6 task | 0.94 | 0.94 |
| integration task present | 0.67 | 0.93 |
| judge quality (1-10) | 5.40 | 6.27 |

Per project quality A -> B: maze 4.6 -> 4.8, wordcount 5.8 -> 7.0, shortener 5.8 -> 7.0. Gaps: maze 4.8 -> 4.4, wordcount 3.6 -> 3.2, shortener 3.8 -> 1.2.

## Test 2: requirement checklist per task category

B adds a checklist for the category "software build": 15 catalog categories (requirements-to-gather, source-of-truth, existing-solutions, scope, testing, documentation, billed-runs, repo, prs, naming, design-patterns, modularity, structure, work-chunks, parallel-work), each with its option short names as example answers. A already contains the shipped "must ask before starting" rule.

| metric | A shipped | B +checklist |
|---|---|---|
| questions per run | 21.5 | 27.3 |
| key topics covered (of 8) | 5.80 | 7.07 |
| redundant questions | 3.60 | 5.07 |
| judge usefulness (1-10) | 6.33 | 6.40 |

Topic coverage (runs out of 15), A -> B: testing 8 -> 14; documentation 2 -> 14; scope 9 -> 9; paid runs 12 -> 12; research/stack 15 -> 15; repo/PRs 11 -> 15; platform 15 -> 15; done criteria 15 -> 12.

Caveat (set in the rubric before running): the checklist names most of the same topic areas, so B's coverage gain is partly by construction; question count and redundancy rose with it.

## Test 4: recursive mode

Not run. Design: `recursive_mode_design.md` (alternative mode only; arms, held-identical items, metrics, ~$15-75 first cut on one project, ~$100-450 for 3 projects x 2 arms x 3 runs).

## Reading the numbers

n = 5 per cell, one judge call per output, one judge model. Per-project means move by 1-3 units between runs of the same arm-sized groups, so differences under about one unit per plan are within noise. The judge is strict (quality 4-7 throughout; it counts e.g. unnamed helper functions as invented details).

## Cost

75 Haiku runs $0.29; 76 Sonnet judge calls $2.01; total **$2.30** (from the CLI's `total_cost_usd`).

## Full score output

Run `python3 score.py` in this folder; it prints the per-project tables.
