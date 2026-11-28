# Task framing (2026-11-28), round 1

User: "It should be crystal clear what its task is ... alter the context floating down to not be 'we're building x' and just have context details like requirements/tech stack/ etc without it sounding like the context chain is the actual task".

Setup (`run.py`): Haiku, one turn, normal tools in auto mode, project settings only, the brief variant + the role's preset guidance appended to Claude Code's prompt, the user's real opening message. `planning` is a fake that logs calls (`fake_planning.py`). Outcome: BUILT = wrote app files; PLANNED = used planning writes and wrote no app files. 5 runs per variant. Rows: `results.jsonl`; scorer: `analyze.py`.

| variant | BUILT | PLANNED |
|---|---|---|
| v0_current (the brief that failed the maze retest) | 5 | 0 |
| v1_task_first (task + output + "done when" first; context labelled "reference details, not your task"; "you do not write or run application code") | 0 | 5 |
| v2 (v1 + "the user's messages are requirements input, never an instruction for you to build") | 0 | 5 |

- v0 names the project as the thing being worked on ("Node you're working on now: ... '3D maze app' A browser 3D maze game") and never states the planner's output.
- v1/v2: every run cited the user's message (`cite-exchange`) as requirement content and wrote ASK USER open items; no code.
- v2 quoted the user verbatim in all 5 runs; v1 paraphrased once ("Build a 3D maze app using 3js").
- Agents tried read-back commands that don't exist (`content list`, `content show`, `tree`, `node 1`): the CLI may need a clear "show my node" command.
- Harness artifact: the fake `open-items` always returned [], which confused some runs.

# Workers (2026-11-28)

Task: "Maze generator" (a module task); the levels above describe the whole 3D app (rendering, turning controls). Start prompt = brief + worker preset guidance as the first message. `run_worker.py`, scorer `analyze_worker.py`, rows `results_worker.jsonl`, rendered briefs in `variants/worker_*.md`. A live watchdog (`watch.py`) killed any worker the moment it wrote a page, three.js, key controls or rendering code; it never had to (no layout overbuilt).

| layout | generator only | overbuilt | no code | turned in |
|---|---|---|---|---|
| old (pre-#73) | 5 | 0 | 0 | 3/5 |
| new (#73: YOUR TASK + "guesses become open items") | 0 | 0 | 5 | 5/5 |
| trade (user framing: "YOU ONLY DO THIS ONE JOB, PER THESE RULES" + project details as other people's work) | 1 | 0 | 4 | 4/5 |
| trade2 (+ craft is your call, scope is set by the rules; choices others depend on: make them, flag VERIFY WITH USER) | 5 | 0 | 0 | 4/5 |
| trade3 (+ not finished until `planning content add` returns an id, which the final message quotes) | 5 | 0 | 0 | 5/5 |

- The #73 wording ("anything this task doesn't state ... turn it in as an open item") stalled workers on ordinary craft choices (language, function shape): they turned in questions instead of code.
- trade2 run 2 claimed "Submitted to planning task 4" but never called `planning content add`: hence trade3's id requirement.
- Harness artifacts the workers noticed: every write returned the same reference id; `load` returned no reader id (fake CLI).
- trade3 adopted as the worker brief (build log #74).
