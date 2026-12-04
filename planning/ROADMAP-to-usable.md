# Roadmap: to usable

## RESET (2026-12-04): test method first, then roll back and layer features on one by one
User: "I think we need to break it down. we built a lot of good stuff but we need to define HOW we test furst, then roll back to good and layer on features one by one in a roadmap that builds them up in a logical way. The tests CANNOT be 'let it build something for 45 minutes' it MUST be quick simple 'here are some key tasks for agents to do in mocked scenarios' think unit tests but for live agents. they see the whole environment but we only watch them do a couple things at a time. We need to nail down this efficient and controlled test approach and make it crucially urgent and the most important aspect as we layer on changes. They should test just what is needed to test."

Why: real use (postmortem, /home/aikenyon/planning-runs/rules-home-demo/postmortem-planning-system.md) failed more reviews than it passed. The system worked before the changes after build log #105. Features were stacked without a fixed live baseline and tested out of order.

Order:
1. Define the live-agent test method (agent "unit tests").
2. Roll back to the last good version.
3. Layer the features back one at a time, each gated by its agent tests.

Baseline (decided 2026-12-04): commit `09b3226`, the system just before the GSN rework. User's answer: "09b3226 (pre-GSN)".

**Test method (decided 2026-12-04):**
- **Shape** (user: "Yes, that shape"):
  - A script seeds a throwaway server with exactly the state the test needs, in seconds.
  - A real agent session, which sees the whole environment, gets ONE small instruction.
  - A script then checks the server state and the transcript: the right element, review passed, stayed in scope, turns and cost.
  - Each test takes a few minutes and costs cents.
- **First set:** the core loop (user: "Core loop tasks"):
  1. The planner records a user answer with a citation.
  2. The planner writes a level node that passes review.
  3. The planner fixes one failed review.
  4. The planner creates a task node a worker can start.
  5. A worker turns in its work.
- **Runs:** 3 per test, and a test passes only if all 3 pass (user: "3 runs, 3/3 to pass").
- **Models:** Haiku for the agents and for the reviewer (user: "Haiku agents + Haiku reviewer").
- **Gate:** every feature layered back on must keep the core-loop tests at 3/3 and add its own tests at 3/3.

**Planning structure (approved 2026-12-04):** `planning/section-by-section-planning.md` replaces the 7 levels. It is built section by section just in time, with sprint → feature → task language, a separate research and spike tree, and the user approving each section. No work runs without the user's permission.

**Paused:** waiting for the user's further instructions before the rollback and any build. The current state is to be kept as the tag and branch `pre-reset-2026-12-04`.

Everything below this section is history, kept for reference.

Written 2026-12-01 at the user's request: "ok so make a roadmap doc to get to usable and follow".

"Usable" means an unrelated agent (a separate instance, not part of our testing) can take a real project from level 1 through built, tested work. This must not need hand repair, the review gate must not trap it, and every claim must stay backed.

Each step is done when a live maze-style run shows it working, not only when its unit tests pass. Steps marked **USER** need your decision before they're built. They're asked one at a time, as the step is reached.

## 1. Fix the content-replace bug
- One edit hits exactly one element.
- A write that would leave the argument ill-formed is refused, never stored.
- Repair maze run 2 so it can continue.
- *Status: in progress (build agent).*

## 2. Finish maze run 2 through workers
- Continue run 2 from level 3 through the levels below it, the task nodes, worker proposals, the planner turning proposals into Solutions, and merging.
- This is the first live test of the worker half under GSN.
- Record what breaks, then fix it.

## 3. A path for design claims (USER)
- Run 1 showed that design claims can't pass review, because every sentence needs a user or document quote behind it.
- Design decisions need a legitimate way to become backed. The options to put to you:
  - the planner proposes and you approve, and your approval becomes the quote
  - a Justification backed by research documents
  - both
- Build what you pick, and update the briefs and guidance.
- **Decided 2026-12-01: two checks.** User: "it feels like the new gsn structure no longer fits with checking every sentence, agree?", then "Yes, two checks".
  - **Evidence check**, for Solutions and Goals backed by quotes: does the quote say this? This is today's per-sentence question.
  - **Argument check**, for Goals and Strategies with support below them: do the elements under it, together, support this claim?
  - Design decisions bottom out in documents or in the user's approval.
- *Status: built and benched (build log #141); waiting on a live maze run.* The check is read from the structure; planner brief and guidance say how design decisions get backed; the approval route passes end to end in process. Local gemma bench: every case as wanted (see #141). `live_review_run.py` was not run because it shares port 8788 with the running maze test.

## 4. Admin override of failed reviews
- Already agreed: "Always on + admin override".
- `planning review override <review> --note ...` is for the admin only. The review is marked overridden, the note is kept in its history, and it stops blocking.
- *Status: built (build log #142); waiting on a live maze run.*

## 5. Smaller fixes found in runs 1-2
- Planners and admins can't write content onto a standing review task node.
- `undeveloped` is shown only on Goals and Strategies that really are undeveloped. The standing review task is not part of the argument.
- An element's id prefix changes when its type changes, or a new id is issued.
- The review history says why a re-review happened (a child changed, or a supersede).
- **Planners don't stop after each level (decided 2026-12-01).** User: "yes on continue AND if they have questions or approvals, they keep going if possible to do what they can that doesn't currently require answers or approvals - stopping when they hit a point they need to and gathering all answers/approvals".
- Also: a changed Context / Assumption / Justification re-reviews the element it is in context of (same rule as "Yes, same rule").
- *Status: built (build log #143); waiting on a live maze run.*

## 6. Earlier queue items (from the 2026-11-29 handoff)
- A fresh Claude conversation for each quote-check batch.
- Quote-check status reads "changes found", not "failed".
- `text_passthrough` is always listed among a load's strategies.
- **Config switches: keep both (decided 2026-12-01).** One switch turns off the evidence check for Solutions citing user quotes, the other for Solutions citing documents. Both checks are on by default, and the argument check always runs. User: "Keep both switches". The earlier wording (2026-11-28): "The citation reviews for web or user - either can be disabled in config too but default is both enabled."
- *Status: built (build log #144); waiting on a live maze run.*

## 7. Reviewer reliability
- Bench Gemma's per-sentence type chain on more cases, including the Sn1 "user said 72 hours" case.
- Re-check Haiku in bulk mode.
- **Question order in the type chain (agent's call, settled by benchmark):** compare asking about the presented type first against asking neutrally, keep the better one, and log it. The user had already decided on yes/no chains for local models: "the yes/no question string is strongly proven for gemma4 and other local models".
- *Status: benched (build log #145). 15 cases. Gemma (5 runs each) 12/15 cases as wanted after one fix: a Solution rule for "The user's answer on X." Solutions, which failed 0/5 before and 5/5 after. Presented-type-first kept: the neutral order broke the approval Goal (0/5) and tied everywhere else. Haiku bulk (3 runs each): 13/15, no wording change. Open for you: both models sometimes accept a wrong presented type (Assumption, Strategy), and Haiku's type answers drift late in a long reviewer session. Waiting on a live maze run.*

## 8. Hand-off readiness
- RUNNING.md is a cold start for a new agent: setup, credentials, capture hooks, the reviewer loop, and the first project.
- Stale docs are fixed or marked: `planning/HANDOFF.md`, and the old presets' "workorder" and "kb_proposal" wording.
- One final fresh maze run, run by an agent that has only RUNNING.md and no help from us. It's done when that run reaches built, tested work.
- *Status: docs done (build log #146): RUNNING.md is a cold start, every command in it run against a throwaway db and server on port 8796; HANDOFF.md is a short pointer; the session injections no longer say workorder / kb_proposal / stacked PRs ("the reference run" is marked for you in BUILD-ISSUES #1). The final cold-start run is not done.*

## 9. Fixes found in maze run 2 (to build once run 2 ends, so the live run isn't disrupted)
- **Test scaffolds (level 6) never become files.** Workers can't read the scaffold nodes and the repo has no tests in it, so build workers stop. The scaffold has to reach the repo or the task node as part of the process.
- **A review left "taken" by a crashed reviewer is never put back in the queue,** so it can block the project.
- **Review throughput.**
  - The planner's 10-minute `planning wait` times out while a single reviewer works through big nodes.
  - Haiku's verdicts drift late in a long reviewer session. Element reviews should also get fresh conversations, as quote checks already do (#144).
  - The review log grows fast (34 MB in a day).
- **A worker's escalation node blocks the project.** It starts as a draft with no goal statement, and while any draft exists no new node can be created. When the planner tried to set it to abandoned, auto mode blocked the command, so the user had to approve it. Planner guidance must cover handling escalation drafts. Keep "drafts block" (user: "Yes and that also means review pass required too").
- **Closing notes:**
  - They're typed and reviewed (user: "Keep: typed + reviewed").
  - Gemma failed them every time ("Justification should be Goal"). This needs a better type question or better planner guidance, not exempting them from review.
- **Where the planner put things.** It created the project repo at `/home/aikenyon/maze-game` and the worker token at `~/.config/`. The setup or brief should give a work directory for these.
- **Type check gaps.** Both models accept a requirement presented as an Assumption, and a Justification presented as a Strategy (#145).
- **Live runs and new code.** Pushing client code during a live run breaks the long-running review loop. Restart it with `scripts/live_maze_setup.py --restart-review-loop`.
- *Status (build log #147-#149): built; waiting on a live maze run.*
  - *Test scaffolds:* planner brief and guidance make level 6 a task per module whose worker commits the hollow module and its tests to the repo; level 7 build tasks depend on them; every task node carries the interface with data shapes, file paths and the test command (#148).
  - *Taken review:* re-queue after a lease already existed (expired at each take); `lease_minutes: 10` is now in `config/server.json`. Run 2's real problem was a broken loop releasing and retaking one review 15,460 times; the loop now backs off after releases (#147).
  - *Throughput:* `planning wait` stays under the 10-minute tool limit and reports progress and "run it again"; every Haiku review gets a fresh session; review and reviewer-thinking logs are size-capped, whole records kept (#147).
  - *Escalation drafts:* brief and guidance say to handle them at once, answer or abandon (`nodes update --summary "Abandoned: ..."`, `nodes state NODE abandoned`); drafts still block (#148).
  - *Closing notes and type gaps:* targeted yes/no wording for Assumption, Strategy and Justification, kept by bench: gemma now 5/5 on requirement-as-Assumption, Justification-as-Strategy and well-formed closing notes (all 0/5 before), every earlier case unchanged; Haiku 3/3 on those. Guidance says how a closing note passes: name what is closed (not by its id) and give the reason as the quote states it. Still reviewed (#149).
  - *Work directory:* the planner's session folder; repo in `repo/`, tokens in `tokens/` via the new `task assign|start --token-file`; tokens never printed (#148).
  - *Live runs:* RUNNING.md's live-test section documents `--restart-review-loop` and `--restart-server` (#148).

## 10. Fixes from the cold-start run (2026-12-01)
An agent with only RUNNING.md and the CLI help took a three.js maze project to merged, tested code (18 of 18 node tests passing on main) in about 3 hours. Work folder: /tmp/mazeu1.

*Status (build log #150-#152): built, except "Reviews are too strict" (step 11). RUNNING.md re-verified on a throwaway server; a worker `task start` in its worktree not yet run live.*
- *CLI and RUNNING.md:* `install-hooks --settings FILE`; `--token-file` on `credentials mint` / `quote-key`; `admin login --password-file`; the planner session's PATH, env, permissions; a second server's own `PLANNING_DSN`; `planning-server teardown`; review task made before the planner starts (#150, #151).
- *Captured answers:* the whole question, and `label: description` per chosen option (#150).
- *`--under`:* says which node the element is in and how to link across (#150).
- *Worktrees:* a worker runs in `<work dir>/worktrees/task-<node>` on its branch, TMPDIR in `scratch/task-<node>` (#151).
- *Parallel reviews:* run `review serve` more than once; tested and verified live (#151).
- *Planner context:* causes logged; guidance no longer re-fetched, hook context trimmed, background notices not captured (#152).
- *"Teach auto mode":* no documented setting; the planner starts in `acceptEdits` with an allow list instead of auto mode (#151).

**RUNNING.md and CLI gaps**
- `install-hooks` can't write to a project's own `.claude/settings.json`.
- `credentials quote-key` and `credentials mint` print tokens; they need `--token-file`.
- There is no admin login without a display.
- Nothing explains how a planner session gets `planning` on its PATH, or which permissions it needs.
- Nothing explains pointing a second server at its own database.
- There is no teardown command, and stopping a second server isn't covered.
- The standing review task is listed as a setup step before any planner exists.

**System issues**
- **Answers captured from `AskUserQuestion` lose detail.** Only the option label is stored, not its description, and long questions get cut short.
- **Reviews are too strict on wording and on attribution.**
- **The `--under` error is unclear** when it points at another node.
- **Workers share one checkout and write outside the repo.** They should get a worktree each.
- **Reviews run one at a time** (one submit queued 48 items), so the gate dominates run time.
- **The planner's context reached about 380k tokens.**
- **Claude Code's "Teach auto mode" dialog blocked the planner pane.**

## 11. Evidence about our own work (direction decided 2026-12-01)
*Status (build log #153): built as decided below; benched (gemma 5 runs, Haiku 3) and live-run checked. `planning evidence run|commit|file|messages|agent-text`; every reference shows a provenance line to the reviewer; agent text backs only "agent said X" (gemma 0/5 -> 5/5 on that case with the rule). Solutions worded as results failed the type check; fixed by guidance on GSN wording (#155: all cases right, gemma 5/5, Haiku 3/3). Open: agent text only from workers this client started.*
- **The direction.** User: "We use system captured evidence as a requirement but allow quoting agent text in a node as an optional inclusion that is encouraged over paraphrasing."
- **Why.** In the cold-start run, claims about our own work failed review. One example: "Reference is an untitled document; nothing states the source is the worker's." The reviewer couldn't see where a piece of evidence came from.
- **The evidence set (decided 2026-12-01).** The system captures four kinds of evidence:
  - commits
  - files at a commit
  - command output
  - an agent's own text, recorded word for word and marked as a statement
  
  Each can be cited, and each comes with a one-line note of where it came from, shown to the reviewer. User: "Yes and when something is cited it's added as a citation to the citation system not just trusted that repo or agent comment will always be there". So citing stores a copy of the content in the reference system. It is not a pointer to the repo or to agent logs.
- **No staleness handling (decided 2026-12-01).** Citations of code carry their timestamp and commit, and nothing updates automatically when the code changes. User: "Code citations have timestamps and commits. It's absolutely standard to understand that when a commit is specified code may have changed. A quote about work in a commit stands as a fact though time. Doesn't require any automatic updates".
- **Provenance (decided 2026-12-01).** This uses the existing reference system: `origin`, `owner` and the `metadata` map (references/types.py). No new kind system.
  - Each new kind gets its own origin: `commit`, `repo_file`, `command_run`, `agent_text`. User's answer: "New origin per kind".
  - Metadata is filled consistently for each origin.
  - The reviewer sees one line built from those fields.
- **What agent text can back (decided 2026-12-01).** Quoted `agent_text` backs only "agent W said X", never X itself. X needs other captured evidence. User's answer: "Only 'agent said X'".
- **Designed with the user (all decided above, built in #153):** which evidence the system captures and how; provenance shown on every reference; how quoting an agent's text works; stale evidence when the code changes.
- **Self-citation (built, #154).** User: "An agent can't quote its own authored node only other except an admin override"; captured evidence the agent triggered: "Yes, captured evidence OK".
- **The quote/capture key (decided and built 2026-12-01, build log #156-#159).** It was a plain file the agents' OS user could read, so an agent could in principle store a fake user quote or captured record. User: "Can't we make the system they access just an endpoint on the server system, completely hiding any implementation detail from them about the entire system?"; approved three cheap fixes ("Yes"); and "we can have agent prompting suggesting sandboxing as an option and the responsibility of the implementer of this system, not within the scope of features provided but would be compatible if used". Built: agents' prompts and errors name only their own commands (#156); the key is in the OS keyring or a sealed file, never a plain file, and never printed (#157); the capture routes accept only the client's signed, nonce'd request (#158); RUNNING.md and the admin agent's injections say isolating agents is the implementer's responsibility, recommended (#159). Still open by design: a same-user agent that goes out of its way can still reach the key; isolation closes that.
- **Kept out of this step: test-integrity enforcement** (locking tests by hash). User: "If you write code you write tests. We seem to have drifted away from being able to reference work into testing".

## 12. Ideas from the recursive-harness concept (reviewed with the user 2026-12-01)
Source: `/home/aikenyon/ai_skills_agents_resources/recursive-learning-harness/recursive-learning-harness.txt`.

**To build**
- **Gap check before a task starts.** The concept says tasks get "what they need to know - FILLING IN ALL GAPS AND QUESTIONS THEY MIGHT HAVE - but NOT GIVE THEM ANYTHING THEY DONT NEED". Before a worker starts, a reviewer asks whether the work could be done from that task node alone, and what's missing. Gaps block the start. User: "Yes, add a gap check".
  - *Status: built (build log #160, spec `05-spec-gap-check-resume-kb.md` section 1). Verified live: a vague task was refused with five gaps from the local gemma; after the summary was filled in, a new check passed and the worker started.*
- **Resume after an escalation.** When a worker's escalation is answered, its earlier Claude session is resumed with the answer. If that session is unavailable or old, a fresh session starts from the task node, the worktree and the commits. User: "Resume, fallback fresh".
  - *Status: built (build log #161, spec section 2). Verified live with Haiku workers: after the escalation was answered and set done, `task start` resumed the same Claude session with the answer; with `--resume-max-age-hours 0` a new session started whose prompt carried the earlier work and the answer.*
- **Knowledge bases, restored.**
  - **What happened:** KBs were deferred by an agent's call (#16). The "submit kb proposals after work" hand-off rule was then reworded away in #146 without the user reviewing it.
  - **Decision:** put the rule back and build KBs as the concept's nested wiki: a table of contents with short summaries, read by drilling down or searching, written while working, never dumped into context. User: "Restore the rule + build KBs".
  - *Status: built (build log #164 KBs, #165 the rule restored; spec section 3). Approval: "Planner, admin can too". Verified live through the CLI: admin creates and exposes; a worker is refused before exposure and after unexpose; the worker's brief names the KB only; worker proposes, planner merges it as a nested page or rejects it; worker reads toc, page, search and the reader's lines; the restored rule is in the worker guidance.*

**To A/B test before deciding.** Run the same task creations with and without each idea, everything else identical, and compare.
- **2D scope** in planner guidance: avoid tasks that are too wide or too deep. User: "Let's plan to do a test including it or not in prompting for a few test task creations (identical otherwise) and see if it has a positive impact."
- **Requirement checklists per task category,** from the ai-prompt-builder catalog. User: "A/B test it first".
- **Loading only the rules for the detected task type.** User: "A/B test it first".
- **A recursive mode,** where nodes split work or do it themselves, as an alternative mode only. User: "Let's a/b to see if a recursive mode makes sense, but we wouldn't replace the primary mode".

**Not taken**
- **Questions triaged level by level up the tree.** User: "No".
- **Automated self-improvement loop.** User: "No".

## 13. From the review walkthrough (2026-12-02)
1. **Fix the KB proposal reply.** It says the planner "turns it into GSN elements"; it should say the planner or admin merges it into the KB.
2. **KB defaults and per-node whitelist.** User: "ensuring that the planner has the responsibility of setting default exposed (to workers) kbs in a project, and can specify a custom white list on a node so workers see only the kb's explicitly listed (can be default plus more or a mix of default and non default)". Writes stay as built (user: "Yes, keep as built"), and so do reads.
3. **Re-run the A/B tests with the user's definitions.** The first round tested agent proxies.
   - **2D scope.** User: "a 2d look means broad in terms of scope in current level of abstraction/app layers/etc and what it touches subject wise, but the depth means how many layers/levels of abstraction does it involve? is it going from ui to app interface to server to module interface to tool interface all in one task? that's way too much."
   - **Checklist and task-type rules.** Use the user's real ai-prompt-builder presets. User: "i have presets in the ai prompt builder repo, an agent imagined list isn't really a good test because of course an agent is going to imagine a checklist similar to actions an agent would take".
   - **2D scope wording, approved by the user 2026-12-02 ("Approve") after three rounds of corrections:** "Size each task in two directions. Breadth: how much it covers within a layer and in subject matter. Depth: how many layers or levels of abstraction it spans. That means app layers — presentation (UI), application (the app's interface and use cases), domain (business rules), infrastructure (data access, external tools), a module's public interface versus its internals — and levels of abstraction in the code itself: a top-level function like a main loop calls system-level functions and never has low-level detail written inline; each level of detail is encapsulated at its own level. Keep a task from spanning too many levels: one that runs from the UI down through the app interface, a module interface and a tool interface spans too many; split it at sensible boundaries. Keep breadth to one coherent subject."
4. **Recursive mode.** User: "the recursive mode test does depend on the role preset (custom on the fly rules for task/agent type), so once that's in place do the recursive check WITH that active." Questions are not passed up through parent nodes (the user said "No" to that).
5. **Solution wording.** Check it in the next live run, and also run a short dedicated probe.

## Rules for every step
- Requirements are the user's words. Inferences are marked as interpretations.
- Nothing is removed unless it was asked for.
- Prototype: no backward compatibility, and databases are recreated.
- Every agent report is verified before it's reported.
