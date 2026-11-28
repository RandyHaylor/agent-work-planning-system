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
