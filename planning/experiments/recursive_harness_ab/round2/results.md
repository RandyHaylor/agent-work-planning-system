# Recursive-harness ideas, A/B round 2 (2026-12-02)

Roadmap step 13.3: re-run tests 1-3 with the user's definitions and assets. Round 1 (`../results.md`) tested agent-written proxies (an agent-drafted 2D line, an agent-picked rule subset, an agent-built checklist).

## Setup

- One headless Haiku turn per run: `claude -p --model haiku --tools "" --setting-sources ""`, cwd `/tmp/rh-ab2` (outside the repo). 5 runs per variant per project (per task for the worker test). 165 runs.
- Same 3 projects as round 1 (`../projects/`): maze, wordcount, shortener.
- Rubric written before any run: `RUBRIC.md` (too wide / too deep changed to the user's definitions there). Blind judge: Sonnet, fresh session per output, sees only the context and the output (`judge.py`). Scorer: `score.py`. Prompts `prompts/`, outputs `raw/`, judgements `judge/`, rows `results.jsonl`. All 165 judgements parsed.
- Planner prompts = role guidance from the repo's `GuidanceComposer` + the round-1 brief parts + context + ask (`build_prompts.py`). Test 2 B swaps only the preset: same role injections, the matched preset file composed by `ruleset.new_ruleset` + `ruleset.compose_prompt_text`.
- Preset custom text: Bug fix, Tech spike, Careful developer and Careful dev manager end their custom text with a sample task ("The bug: after sign-in...", "Question: can a three.js scene...", "Build a command-line tool...", "Plan and run the work to add user accounts..."). That last paragraph was dropped and the real task given instead. Everything else is verbatim.

## Mapping used (by the presets' own names and custom text)

| what | preset | why (preset's own words) |
|---|---|---|
| planner writing level 6/7 task nodes (test 2a) | Careful dev manager | custom text: "Plan and run the work ... Break it into sprint features ... suggest what can run in parallel" |
| worker: build one module | Careful developer | sample task "Build a command-line tool..." |
| worker: bug fix | Bug fix | name; "Fix this bug. Reproduce it first..." |
| worker: tech spike | Tech spike | name; "Tech spike: prove one thing works..." |
| requirement gathering, all 3 projects (category: build software) | Careful developer | the build preset; also the prompt builder's default preset (`presetSelectedWhenThePageOpens`) |
| role-wide (A arms) | Planner / Worker | `role-presets.json` |

## Test 1: 2D scope, the user-approved line verbatim

B adds the approved line (roadmap step 13.3) as one brief bullet. Judge uses the user's definitions: too deep = spans too many layers/levels of abstraction; too wide = more than one coherent subject; plus `layers` per task.

| metric (mean of 15) | A shipped | B +2D |
|---|---|---|
| tasks per plan | 8.27 | 8.73 |
| mean task size (words) | 164 | 161 |
| size spread (CV) | 0.29 | 0.27 |
| too wide, per plan | 0.40 | 0.20 |
| too deep, per plan | 0.80 | 0.87 |
| mean layers per task | 1.70 | 1.76 |
| max layers in a plan | 3.13 | 3.07 |
| gaps | 4.20 | 3.80 |
| invented details | 4.73 | 4.87 |
| tasks missing data shapes | 5.40 | 4.80 |
| integration task present | 0.87 | 0.87 |
| judge quality (1-10) | 5.53 | 5.67 |

Per project: too wide maze 0.4 -> 0.0, wordcount 0.6 -> 0.4, shortener 0.2 -> 0.2. Too deep maze 1.2 -> 1.4, others unchanged (0.6). Quality maze 4.8 -> 4.6, wordcount 5.8 -> 6.4, shortener 6.0 -> 6.0.

Reading: no measurable effect on depth (layers and too-deep counts are flat). Too wide halves but from a small base (6 -> 3 tasks over 15 plans): within noise. Almost every too-deep task in both arms is the integration/app_main task (maze `main.js`, the CLI, the HTTP API), which by its nature spans UI to modules.

## Test 2: rules for the task type (user's presets)

### 2a: planner writing task nodes, Planner (role-wide) vs Careful dev manager

| metric (mean of 15) | A Planner | B Careful dev manager |
|---|---|---|
| prompt input tokens | 14,932 | 8,258 (-45%) |
| tasks per plan | 8.27 | 8.47 |
| mean task size (words) | 164 | 178 |
| too wide / too deep | 0.40 / 0.80 | 0.20 / 0.93 |
| mean layers per task | 1.70 | 1.97 |
| gaps | 4.20 | 3.53 |
| invented details | 4.73 | 5.07 |
| tasks missing data shapes | 5.40 | 4.60 |
| integration task present | 0.87 | 0.93 |
| judge quality (1-10) | 5.53 | 5.80 |

Per project quality A -> B: maze 4.8 -> 4.4, wordcount 5.8 -> 6.8, shortener 6.0 -> 6.2. Gaps: maze 4.8 -> 5.8, wordcount 4.8 -> 2.0, shortener 3.0 -> 2.8. Same pattern as round 1: about the same output for 45% less prompt; wordcount better, maze slightly worse.

### 2b: worker doing one small task, Worker (role-wide) vs matched preset

15 runs per type per arm (3 projects x 5). `done` = share of the task node's own "Done when" items met.

| type | arm | input tokens | done | out of scope | invented | stopped to ask | quality |
|---|---|---|---|---|---|---|---|
| bug fix | A Worker | 10,420 | 0.82 | 0.80 | 1.87 | 0.00 | 7.00 |
| bug fix | B Bug fix | 5,379 | 0.84 | 0.93 | 2.40 | 0.00 | 7.07 |
| build | A Worker | 10,404 | 0.42 | 1.60 | 1.60 | 0.27 | 4.93 |
| build | B Careful developer | 7,004 | 0.38 | 1.60 | 1.40 | 0.27 | 5.40 |
| spike | A Worker | 10,260 | 0.50 | 2.13 | 2.87 | 0.00 | 4.93 |
| spike | B Tech spike | 5,426 | **0.87** | 2.60 | 3.33 | 0.00 | **6.47** |
| all | A | 10,361 | 0.58 | 1.51 | 2.11 | 0.09 | 5.62 |
| all | B | 5,936 | 0.70 | 1.71 | 2.38 | 0.09 | 6.31 |

By project, quality A -> B: maze 4.7 -> 4.9, wordcount 6.5 -> 7.3, shortener 5.7 -> 6.7.

Reading: the clear gain is the tech spike (done 0.50 -> 0.87, quality 4.9 -> 6.5): the Tech spike preset's "End with: works / doesn't / partly, the proof, and what the real build must know" matches the task's Done items, which the Worker preset has nothing about (bias note below). Bug fix and build: no difference beyond noise. Out-of-scope and invented rise slightly with B everywhere (within noise). "Stopped to ask" (4 of 15 build runs in each arm, all maze) is the same in both arms: both Worker and Careful developer carry "must ask before starting".

## Test 3: requirement gathering with the category preset

B adds the Careful developer preset (rules only; its custom text is only a sample task), introduced by the prompt builder's own sentence "Its rule catalog and presets double as a checklist of the requirements to gather from a user before any piece of work".

Primary coverage = facts the user actually gave later (the project's FULL minus SHORT, fixed in `RUBRIC.md`), split into behaviour facts and stack/process facts.

| metric (mean of 15) | A shipped | B +Careful developer |
|---|---|---|
| questions per run | 22.5 | 21.7 |
| hidden facts drawn out (share) | 0.84 | 0.83 |
| behaviour facts (word rule, total line, same-URL rule, 307, 422, phone controls, pitch, start/exit, exit message, error behaviour, login) | 0.84 | **0.95** |
| stack / process facts (version, framework, storage, test framework, run command, repo) | 0.84 | **0.74** |
| round-1 8 topics covered (of 8; overlap-biased) | 5.73 | 5.73 |
| redundant questions | 3.20 | 3.67 |
| judge usefulness (1-10) | 6.80 | 6.53 |

Per fact (runs of 5, A -> B): wordcount total line 3 -> 5, test framework 3 -> 1, repo 4 -> 2; shortener same-URL-same-code 2 -> 4, test framework 1 -> 0, run command 4 -> 2; maze start/exit 4 -> 5, test framework 4 -> 3. Old topics (runs of 15, A -> B): testing 8 -> 6, documentation 1 -> 2, repo/PRs 12 -> 9, research/stack 13 -> 15.

Reading: overall coverage unchanged. B shifted questions toward behaviour and away from stack/process facts, including test framework and repo, even though the preset has testing and documentation rules. The overlap bias expected in the rubric (B favoured on testing/repo) did not show; the opposite happened. Likely reason, an interpretation: the preset's rules are written as instructions to the worker ("TDD at module level", "README for what you build"), so the planner treats them as already decided rather than as questions.

## Caveats

- n = 5 per cell, one judge call per output, one judge model; per-project means move by about one unit between same-arm groups, so differences under one unit per plan are noise.
- Test 1 A, test 2a A: the same runs (identical prompt, as shipped).
- Worker build tasks scored low in both arms (done 0.4): the task says a level-6 test file exists but the prompt doesn't show it, and "pytest would pass" can't be shown in a dry run. The judge penalised both arms alike; the comparison holds but the absolute number is the task's fault.
- Bias in 2b: the spike and bug-fix "Done when" items resemble what the Tech spike and Bug fix custom text ask for (I removed one spike item, "list what you can't check for the user", before running because it copied the preset). B's spike gain is partly that its rules say what the task's done-list says.
- Mapping is mine (table above); Careful dev manager for task-writing is the least obvious choice.
- A concurrent build changed `role_guidance` (task-preset choice, build log #171) after the prompts were built; the round-2 prompts are frozen in `prompts/` and reflect the composer before that change.
- Worker brief is a one-line dry-run brief (no server facts), same in both arms.

## Cost

165 Haiku runs $0.43; 165 Sonnet judge calls $3.54; total **$3.97** (CLI `total_cost_usd`).

## Reproduce

`.venv/bin/python build_prompts.py`, then `python3 run.py 5`, `python3 judge.py`, `python3 score.py` in this folder.
