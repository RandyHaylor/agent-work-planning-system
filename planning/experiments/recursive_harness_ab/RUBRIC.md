# Rubric (written 2026-12-01, before any run)

Roadmap step 12, "To A/B test". Prompting only: one Haiku turn, no tools, no planning server. Each run = planner text (brief parts + role guidance) + one fixed upstream context + the ask. Variant A = as shipped; B = A with the one change. 5 runs per variant per project, 3 projects (`projects/`).

## Tests 1 and 3: task node definitions (levels 6/7 from a given level 5)

Output: a JSON list of task nodes `{level, title, goal, contents[], interfaces, test_command, depends_on}`.

Automatic (`score.py`):
- `n_tasks`; per-task size = words in goal + contents + interfaces; `size_cv` = std/mean of size (spread).
- `test_cmd_frac`: tasks with a non-empty test command.
- `pairing`: share of level-5 modules that have both a level-6 and a level-7 task.
- `l7_dep_frac`: level-7 tasks whose depends_on names a level-6 task.
- `integration`: a task that joins the modules (title/goal mentions integrat/join/wire/assembl/main entry).
- `parse_ok`: JSON parsed.

Blind judge (Sonnet, fresh session, one plan per call, not told any variant or that there is a test):
- per task: `ok` / `too_wide` (several modules or concerns in one task) / `too_deep` (dictates internals a worker should decide, or split finer than one testable unit).
- `gaps`: requirements stated in the context that reach no task.
- `invented`: details in tasks that the context doesn't state and the user didn't ask for (rule violation: "do not add or change details").
- `missing_shapes`: tasks whose interface lacks data shapes (field names/types, returns, errors) (rule violation: TASK_LEVELS).
- `quality` 1-10.

Test 3 also: prompt size = input tokens reported by the CLI (A vs B).

## Test 2: questions before writing tasks

Context: levels 1-2 only (the user's description and a short design), so real gaps exist. Ask: the questions it would ask the user before writing any task nodes, as a JSON list.

Fixed key-question topics (8): testing approach; documentation; scope / out of scope; paid runs or billed services; research / library or stack choice; repo / branches / PRs; target platform / runtime; done / acceptance criteria.

- `n_questions` (automatic).
- Blind judge: for each topic, covered yes/no -> `coverage` (0-8); `redundant` = questions already answered by the context or duplicating another question; `useful` 1-10.

Caveat fixed in advance: B's checklist names these topic areas (they come from the same catalog), so coverage for B is partly prompted by design; redundancy and question count are the counterweight.

## Reporting

Means per variant per project and overall; raw outputs in `raw/`, judge outputs in `judge/`, rows in `results.jsonl`. With n=5 per cell, differences of one or two units are within noise; stated as data only.
