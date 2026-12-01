# Questions for the user (recursive-harness A/B, 2026-12-01)

1. **2D scope.** Too wide 0.60 -> 0.33 per plan and judge quality 5.4 -> 6.0, but missing data shapes 4.1 -> 5.0 and too deep 0.13 -> 0.20; all within or near noise at n=5. Take it into the planner brief, drop it, or rerun with more runs (e.g. 15 per project, ~$3)?
2. **Task-type rules.** Prompt -42% tokens; gaps 4.1 -> 2.9, invented details 4.8 -> 3.1, quality 5.4 -> 6.3. The type and its rule list were chosen by hand here. Do you want a test where the model detects the type itself, and which categories should belong to the "level 6/7 task writing" type (the list used is in `build_prompts.py`)?
3. **Checklists.** Coverage 5.8 -> 7.1 of 8 topics (documentation 2 -> 14 of 15, testing 8 -> 14), but +6 questions per run and +1.5 redundant ones; usefulness unchanged (6.3 vs 6.4). Is more questions an acceptable cost, or should the checklist be filtered to items the context leaves open?
4. **The 8 key topics** for test 2 were my choice (testing, docs, scope, paid runs, research/stack, repo/PRs, platform, done criteria). Are those the right ones?
5. **Recursive mode.** Run the first cut in `recursive_mode_design.md` (wordcount only, 3 runs per arm, ~$15-75)? It needs a recursive brief, a scripted test user and hidden acceptance tests built first.
6. **Separate finding:** in all arms the judge found 3-5 requirements per plan that reached no task (e.g. maze: phone buttons, GitHub Pages deploy) and ~4 tasks per plan without full data shapes. Should that become its own item?
