# Recursive mode A/B, round 1: design (fixed), first cut

Written 2026-12-02 by the experiment agent, before any run. Replaces `../recursive_mode_design.md` (the round-1 draft), with two fixes.

User's words:
- "Let's a/b to see if a recursive mode makes sense, but we wouldn't replace the primary mode".
- "the recursive mode test does depend on the role preset (custom on the fly rules for task/agent type), so once that's in place do the recursive check WITH that active."
- On triaging questions level by level up the tree: "No" (roadmap step 12, "Not taken").
- On presets (build log #171): "the rule set is what's important. The instructions are the task".

## Fixes to the round-1 draft

1. **No question pass-up through parent nodes.** The draft had each node escalate a question to its parent, which answered, rewrote or passed it up. Removed. Questions go where they go today: the planner asks the user; a worker escalates with `planning supplementary create`, and the planner handles the escalation (answers it or asks the user). In arm B the planner is the root node's session; parent nodes below the root never see their children's questions.
2. **Rules come from the task-preset feature (#171), with the user's presets as they are.** The draft had a node "classify its type and load the rules for that type", which in round 1 meant agent-written rule lists. Now: every node names one of the user's ai-prompt-builder presets (`planning nodes update NODE --preset NAME`, list from `planning guidance templates`). The parent picks a child's preset when it splits; with none set the #171 defaults apply. The rules a node's session gets are exactly `planning guidance worker --node NODE` (the preset's rules plus the role's system rules; the preset's sample request text is not served). No rule list is written by an agent or by this harness.

## The two arms

Same server code, same node type, same review gate and reviewer profile, same models, same test user. Only how the work is broken down differs.

- **A, primary mode (as shipped).** One Haiku planner session with the shipped planner brief and guidance (`planning brief P --role planner`, `planning guidance planner`) walks levels 1-7 top down, asks the test user, assigns and starts level-6/7 workers with `planning task start` (presets from #171 as the planner sets them or by default), merges their branches.
- **B, recursive mode (alternative).** 
  - **Root node (the project).** One Haiku planner session with the same planner brief and the planner's preset rules (`planning guidance planner`'s rules part is the Planner preset; #171: planner always gets Planner), plus the recursive-mode brief (`harness/recursive_brief_root.md`) in place of the 7-level walkthrough. It gathers requirements from the test user exactly as A does (same questions channel), records them on the project node as quoted elements, submits, then decides: do it itself (hand the whole project to one worker) or split into child nodes.
  - **Every node below the root.** A fresh Haiku session (run by the harness from a folder outside the repo) gets only: that node's worker brief (`planning brief NODE --role worker`: the node alone, its quotes and refs; no parent or sibling detail beyond what the parent wrote into it), that node's preset rules (`planning guidance worker --node NODE`), and the recursive-mode brief (`harness/recursive_brief_node.md`). It decides:
    - **do it**: the harness assigns and starts the real worker on that node (`planning task assign`, `planning task start --model haiku`), which runs the gap check (#160) like any worker;
    - **split**: it creates 2+ child nodes itself (planner token, `planning nodes create`), writes into each only what that child needs (the narrowed context), backs each child's goal with citations of the quotes it was given, sets each child's preset, and submits. The harness then runs each child the same way, in dependency order.
  - Child types the concept lists (research, tech spike, planning, work, review, test) are expressed only as presets and labels, never as separate node types (one generic node type).
  - When a node's subtree is all done, the harness merges finished task branches into `repo/` main in dependency order (A's planner merges its own; this asymmetry is noted in the caveats). A merge conflict is handed to the root planner session to resolve.
- **Questions in B:** a worker escalation (draft supplementary node) is handed to the root planner session ("a worker escalated: ...; handle it as the guidance says"); the planner answers or asks the test user. Nothing passes through intermediate nodes.

## Held identical

- **Test user:** a scripted Haiku answerer with a fixed answer sheet (`answer_sheet.md`, the wordcount project's FULL facts) that answers only from the sheet, says "no preference, your call" for anything else, and approves a proposal unless it contradicts the sheet. Same prompt, same model both arms. Its replies reach the planner as user prompts through `claude -p --resume`, so the capture hooks record them and `cite-exchange` works.
- **Opening request (both arms):** the SHORT level-1 words only: "a command line tool that counts words in text files, like wc but smarter", "I want the top 10 most common words too", "ignore case".
- **Models:** Haiku for planner, node sessions, workers, reviewer (profile `haiku`), and test user.
- **Review settings:** `config/server.json` as shipped (both evidence checks on), two `review serve --profile haiku` loops per run.
- **Repo start state:** an empty git repo with one empty commit at `<work>/repo`.
- **Caps:** depth cap 4 (B: a node at depth 4 under the root may not split; the brief says so and the harness refuses splits there). Time cap 90 minutes per run (changed to 45 after the pilot, see results.md) (then `planning halt`, teardown, score what exists). Total budget cap $75 for the whole first cut: a cost meter reads every session transcript of the run folders; at $65 every run is halted and the cut stops.
- **Infrastructure:** a throwaway database and server per run on its own port (8811-8816), started per RUNNING.md ("A second server beside a running one"), torn down after. Every `claude` session runs from a folder outside the repo.

## Hidden acceptance tests (written before any run)

`acceptance/test_acceptance.py`, never shown to either arm. Run against `repo/` main at the end: install with `pip install -e .` into a fresh venv, call `wcount` (fallback `python -m wordcount`). Tolerant of format: checks numbers and word/count pairs, not exact layout. Covers: total per file, ignore case, apostrophes in words, digits as separators, top 10 by default, most frequent first, `--top N`, stdin when no file, a total line for several files, exit 1 on an unreadable file, `wcount` entry point, `wordcount` package. Also: the repo's own tests pass (reported separately).

## Measured

- **Outcome:** acceptance pass rate (share of the hidden tests passing); the repo's own tests pass or not.
- **Shape:** node count, depth (root = 0), do vs split decisions (B).
- **Too wide / too deep, user's definition:** blind Sonnet judge, one call per task node set, with the user's approved 2D wording (roadmap 13.3): too deep = spans too many layers or levels of abstraction; too wide = more than one coherent subject. Counts per run.
- **Prompt size per node:** first-turn input tokens of every session (planner, node decision, worker), from the transcripts; median and max per arm.
- **Questions:** questions the planner put to the test user; worker escalations; answers the sheet didn't cover.
- **Gaps / invented details:** the same judge call: user requirements (answer sheet) that reach no task node; details in task nodes that no answer or user word supports.
- **Cost:** USD per run from transcript token usage at Haiku/Sonnet list prices.
- **Time:** wall-clock per run; **cap hits:** time cap, depth cap, budget cap.

## First cut only

Wordcount, 3 runs per arm, run in parallel. Purpose: does B terminate and produce a working build, at what cost, before spending on maze and shortener. n = 3 cannot show small differences; the report says so.
