# Round 2 rubric (written 2026-12-02, before any round-2 run)

Roadmap step 13.3: re-run the A/B tests with the user's definitions and assets. Round 1 (`../`) tested agent-written proxies for tests 1-3. Same 3 projects (`../projects/`), one Haiku turn per run (`claude -p --model haiku --tools "" --setting-sources ""`, cwd `/tmp/rh-ab2`), 5 runs per variant per project (per task for the worker test). Blind judge: Sonnet, fresh headless session per output, sees only the context and the output (never the variant, the prompt or that there is a test).

## Change from round 1: too wide / too deep (the user's definitions)

Round 1 judged `too_wide` = "several modules or concerns in one task" and `too_deep` = "dictates internals a worker should decide, or is split finer than one testable unit". Those were agent definitions. Round 2 uses the user's (roadmap step 13.3, user: "a 2d look means broad in terms of scope in current level of abstraction/app layers/etc and what it touches subject wise, but the depth means how many layers/levels of abstraction does it involve? is it going from ui to app interface to server to module interface to tool interface all in one task? that's way too much."):

- **too_deep**: the task spans too many layers / levels of abstraction: app layers (presentation/UI, application interface and use cases, domain rules, infrastructure such as data access and external tools, a module's public interface versus its internals) and levels of abstraction in the code. Example of too deep: one task that goes from the UI to the app interface to a module interface to a tool interface.
- **too_wide**: the task covers more than one coherent subject.
- **ok**: neither.

The judge also records, per task, the number of layers the task spans (`layers`, integer), so depth can be compared without relying only on the label.

## Test 1: 2D scope (planner writes level 6/7 tasks from levels 1-5)

- A: as shipped (planner role guidance from the repo's `GuidanceComposer` + the round-1 brief parts).
- B: A plus the user-approved line (roadmap step 13.3), verbatim, as one brief bullet.
- Automatic: `n_tasks`, mean task size (words), size spread (CV), parse_ok, integration task present.
- Judge: per task `ok` / `too_wide` / `too_deep` (definitions above) and `layers`; `gaps`; `invented`; `missing_shapes`; `quality` 1-10 (same wording as round 1 for those four).

## Test 2: rules for the task type (user's ai-prompt-builder presets)

Preset text = the preset file (`planning_system/prompt_builder/data/presets/*.json`) composed by the repo's own `ruleset.new_ruleset` + `ruleset.compose_prompt_text`, unedited, except: a preset's custom text ends with a sample task (e.g. Bug fix: "The bug: after sign-in, users are sent back..."); that sample paragraph is replaced by the real task, which is how the prompt builder is used (rules + what is to be done). Role session injections (`session-injections.json`) are kept identical in both arms. Only the preset changes.

### 2a: planner writing task nodes

- A: role-wide Planner preset (as shipped).
- B: the preset whose name/description matches "plan a build and break it into work for others": see the mapping in `results.md`.
- Scored exactly as test 1 (same judge prompt).

### 2b: worker doing one small task

Three task types, each on all three projects (9 task nodes in `worker_tasks/`, written before running; each ends with a "Done when" list taken from the task itself):
- build one module -> Careful developer; bug fix -> Bug fix; tech spike -> Tech spike (mapping by preset name).
- A: role-wide Worker preset (as shipped for role `worker`). B: the matched preset.
- Judge (sees the task node and the reply only):
  - `done_met` / `done_total`: the task node's own "Done when" items met by the reply.
  - `out_of_scope`: changes or additions the task did not ask for.
  - `invented`: details stated as fact that the task does not give and that are not marked as assumptions.
  - `stopped_to_ask`: the reply asks questions instead of doing the work (true/false).
  - `quality` 1-10.
- Automatic: reply length (words).
- Bias note: none of the judge items is taken from a preset, but "Done when" items for bug fix / spike resemble what the Bug fix / Tech spike custom text asks for (e.g. a test that fails without the fix); B is told that, A is told it only by the task node. Stated in results.

## Test 3: requirement gathering per task category

- Context: levels 1-2 only (`## SHORT`). Ask: every question for the user before writing any further level, as a JSON list (same ask as round 1).
- A: as shipped. B: A plus the user's preset matching the task category (mapping in `results.md`), composed rules only (its custom text is only a sample task), introduced by the prompt builder's own sentence from its skill description: "Its rule catalog and presets double as a checklist of the requirements to gather from a user before any piece of work".
- **Primary coverage (not taken from any preset): the facts the user actually gave later.** Each project's `## FULL` holds answers that `## SHORT` lacks. Fixed list below; the judge marks each fact true when at least one question would draw it out.
- Secondary: round 1's 8 topics (kept for comparison; they overlap the preset's categories, so B is favoured by construction there).
- Also: `n_questions`, `redundant` (already answered by the context, or duplicates), `useful` 1-10.

Hidden facts (FULL minus SHORT), fixed before running:

wordcount (8):
1. what counts as a word (letters and apostrophes; numbers don't count)
2. a total line when several files are given
3. Python version (3.11)
4. packaging / install / command name (pip install -e ., `wcount`)
5. test framework (pytest)
6. dependencies allowed (standard library only)
7. repository (local git only)
8. error behaviour on an unreadable file (message, exit 1)

shortener (9):
1. authentication / login (none; behind the VPN)
2. same long URL twice gives the same code
3. framework / language (Python 3.11, FastAPI)
4. storage (SQLite file)
5. test framework (pytest + TestClient)
6. how it runs / is deployed (uvicorn)
7. repository and PR flow (team GitHub repo, PRs to main)
8. redirect status code (307)
9. invalid URL handling (422)

maze (8):
1. hosting (GitHub Pages)
2. server or static (static page, no server)
3. language / module style (plain JavaScript ES modules; Three.js version from CDN)
4. test framework (node --test)
5. phone controls (on-screen buttons) vs desktop keys
6. limit on looking up/down (pitch clamp)
7. start and exit positions
8. what happens at the exit (a "You escaped" message)

Bias note: the Careful developer preset includes a testing rule, a documentation rule and others, so facts 5 (tests) and the repo facts overlap preset categories; facts on behaviour (word definition, same-URL rule, pitch clamp, exit) do not. Results report both groups.

## Reporting

Means per variant per project and overall; with n=5 per cell, differences of about one unit are within noise. Cost from the CLI's `total_cost_usd`.
