# Live maze test (2026-11-28)

User: "do full 3js maze test, if you run into other roadblocks, iterate on those in efficient isolation as well." The main session was the test user, typing into an ordinary interactive Haiku planner (tmux, capture hooks, brief + role preset guidance). Workers were Haiku task sessions started by the planner; reviewers were Haiku review loops. Scripts: `scripts/live_maze_setup.py` (setup / `--restart-server` / `--teardown`), `live_maze_watch.py` (halts the planner if it writes app files), `live_maze_progress.py`, `live_maze_reviews.py`, `live_maze_node.py`, `live_maze_add_reviewer.py`, `live_maze_phone_check.py`.

## Result

- Live, public: https://github.com/RandyHaylor/maze-app, demo https://randyhaylor.github.io/maze-app/ (link at the top of the README). Built entirely by Haiku workers from planner task nodes: 17 commits (scaffold then build for 7 modules, integration, up/down tilt, README link), npm test 77/77.
- Phone check (`live_maze_phone_check.py`, headless Chrome 390x844, touch): canvas renders; turn left/right, tilt up/down and walk buttons all change the view; no failed page requests (one console 404, likely favicon).
- The planner never wrote app code after the brief fix (#73); the watchdog never fired. Requirements were recorded as cited user quotes; every planner question went to the user; worker-made choices came back as VERIFY WITH USER items.
- Reviews at the end: content 122 passed / 9 failed, node screens 24 passed / 4 failed, quote checks 20 passed, 28 failed trials (see bug below), ~600 superseded (every edit reopens reviews).

## Roadblocks found and fixed in isolation during the run (build log)

| # | Roadblock | Fix |
|---|---|---|
| 73-74 | Planner built the app; workers stalled or overbuilt | Task-first briefs; trade framing for workers (experiments/task_framing) |
| 75 | Standing review task took levels 1-4's one main slot | `review` is a side task |
| 76 | Worker died: agent id not a UUID; dead worker shown alive | Claude adapter maps any agent id to a stable UUID; real liveness in `task list` |
| 77 | Findings: planner overwrites worker turn-ins; no "show node content" CLI; open items can't be resolved; one reviewer per review node | not fixed yet |
| 78 | User-quote citations pointed at the agent's pre-text ("t.") | `cite-exchange` returns the citation of the user's own lines |
| 79 | Uncited worker claims -> evidence loss and review churn | Worker brief: save, load and cite test output (5/5 vs 3/5 in isolation) |
| 80 | Server restart killed review loops | `ServerUnreachable`; loops keep polling |
| 81 | Planner idled after "I'll check again" | `planning wait --project --node` |
| 82 | Requirements never reached workers; nothing joined the modules | Planner brief: task nodes carry every cited requirement; plan an integration task |
| 83 | HTML load kept 8 visible lines, code uncitable | Briefs: load cited files with `--strategy text_passthrough` |
| 84 | Second cite of one load -> NotFound | `cite` keeps the temp entry |

## Open (found, not fixed)

- Supersede false positives (#85): 28 failed trial reviews compared earlier user quotes with later exchanges from the same chat session, as if a later message were a reloaded copy of the same source. Same-source detection must not apply to user exchanges.
- #77 items; `text_passthrough` missing from `available_strategies`; workers created extra branches although assigned `main`; review churn (~600 superseded reviews) and the per-node review round-trip remain the main time cost.
- Time: ~3 h 15 min for the whole run including fixes; after `planning wait` (#81) the build chain ran ~10 tasks in ~30 min.
