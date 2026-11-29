# Review system inventory (2026-11-28) — DRAFT for decisions, nothing changed yet

Core purpose (your docs): when an agent writes a claim with a citation, check that the cited quote says what the claim says. Nothing added or changed, no paraphrase passed off as your words, no guess passed off as fact. "Async ... review never blocks the agent."

Maze run numbers are from `planning/experiments/maze_live/review_flow_evaluation.md`.

| # | Mechanism | What it does | Why it was added | Problem real then? | Maze run | Recommendation |
|---|---|---|---|---|---|---|
| A | Citation gate (#49) | On write: every item has one claim tag; citations exist, are current, are the right kind (user quote vs document). Bad writes rejected at once with what to fix | Your requirement: no claim without its evidence | Yes | Rejected uncited requirements and stale citations immediately; cheap, no model | **Keep** (core) |
| B | Claim review, per sentence (#55) | A model checks each sentence of an item against its citations, in one conversation | Your "one by one yes no" | Yes | Most of the 30 real catches (contradicted CDN choice, wrong citations, stale test count) | **Keep** (core) |
| C | Granularity + profiles (#59) | Per-sentence or bulk; named reviewer settings | Your request | Yes (cost/speed choice) | Bulk 1 call 2.5 s; worked | **Keep** |
| D | Compare mode (#69) | Runs per-sentence and bulk on each review; fail if either fails | Your "test mode that runs both" | Yes, as a test tool | 65/67 agreed; 6.4x calls; per-sentence right both times | **Keep as opt-in test mode; never default** (the maze run used it by default — my setup choice) |
| E | Nothing-lost check (#64) | For requirement/decision items: did the restatement drop a condition of your quote | My worry that paraphrase drops conditions ("for now"); you approved | Anticipated, not seen yet | Real: caught a weakened condition. Noise: 12 false alarms when one quote was split into several items | **Keep, simplify**: judge the node's items citing the same quote together |
| F | Whole-node guess screen (#65) | On any change, one call reads the whole node and lists anything "guessed" | My experiment (synthetic data, I wrote it); you approved | Anticipated | Failed 83% of screens; 1255 findings, mostly on things already reviewed or exempt; planners deleted instructions and evidence to pass (32 -> 5 evidence lines); median 7 screens per node | **Cut** (or shrink to title + summary only, which nothing else checks) |
| G | Done gate (#50) | A node can't be set done while any review is pending or failed | My call under the build handover | Anticipated | Turned review into a blocker: every failure forced edit -> re-review rounds; drove the deletions | **Cut**, per your "review never blocks the agent": failed reviews stay visible as a list for the planner and you; done is the planner's call |
| H | Reopen review on edit (#51) | Replacing an item reviews the new text; old review superseded | Needed: new text needs checking | Yes | Fine for content; the ~400 superseded node screens come from F | **Keep** (content only) |
| I | Open items tag (#62) | ASK USER / RESEARCH / VERIFY lines, no citation, not reviewed | Your call | Yes | Worked; planner asked you everything through it | **Keep** |
| J | Why rule (#63) | plan/technical items must cite a user quote AND a document | My proposal to stop unbacked design; you adopted | Partly | Pushed planners to tag plans as `note` to avoid it, then F failed the notes | **Keep the rule, add the `instructions`/`report` tags you chose** so planners and workers have an honest tag instead of `note` |
| K | Supersede: quote check (#66) | Every new user quote checked against all cited quotes for a change of mind | Your requirement ("must review all cited user quotes") | Yes (your requirement) | 20 passed; 6 fails were refinements, not changes; one stuck loop (74 wasted attempts) | **Keep, fix**: refinements aren't changes; unknown labels ignored; fresh conversation per batch |
| L | Supersede: trial reviews (#66) | When a quote/doc may be replaced, re-check every claim citing it against the new one | My design for your spec | Anticipated | 36 of 38 false (prompt built for documents, used for chat answers); 2 arguable | **Pause for user quotes** (you confirm user-quote changes anyway); keep for reloaded documents |
| M | Supersede reads (#56) | Reading an old reference returns the current one + note | Your requirement | Yes | Worked | **Keep** |
| N | Title rules + suggestions | Titles are short noun phrases; reviewer may suggest one | Your docs | Yes | Quiet | **Keep** |
| O | Review loop, halt, logging (#68-#70, #80) | Infrastructure: clients take reviews, halt, every review logged | Your requests | Yes | Worked once loops survived restarts | **Keep** |

## Decided so far

- Reviews check planning content, by author: planner/admin-written items are claim-reviewed on any node; worker turn-ins are not claim-reviewed, the planner evaluates them (build log #94).
- Failed review guidance: claim and references don't line up, neither side assumed right, make them match (#93).
- Row G (gate), replaces the done gate: when a node is written it is reviewed immediately; no new node can be added until all previously added nodes have passed review. The gate sits on adding a node, not on starting work or marking complete. User: "When a node is written, it is then immediately reviewed. Other nodes can't be added until all previously added nodes pass review. You can't build a pyramid of lies!!!!"
- Row F (whole-node guess screen): **cut** (user: "Cut it").
- Row J (tags): **no new tags**. Review criteria are the same for every item (the claim must line up with its references); the tag doesn't change the review; only the author decides whether an item is reviewed. User: "A plan tag doesn't affect reviewing criteria only author what is happening".
- Row E (nothing-lost check): **cut**. Review verifies that what's written is accurate (not false, not contradicting the quote); quotes often hold more than a claim needs, and checking for omissions was never the job (user: "Was never supposed to check for missing only inaccurate").
- Row K (quote check): **keep, contradictions only**: flag a new message only when it contradicts or replaces an earlier cited quote (not added detail); fix the stuck-loop label/batch bug.
- Row L (supersede flow), replaces the candidate / trial / confirmation design: supersede, never replace (the old reference stays as history). For user quotes, every newly cited user quote is checked against all earlier cited user quotes (row K); when it contradicts or replaces one, it supersedes that one immediately: no confirmation, no checks first. Then every item citing the old reference is reviewed against the newer one (a question built for quotes: does the claim still hold given the newer statement); mismatches are fixed like any failed review. For documents, the planner marks a newer copy as superseding (as decided earlier); same reviews follow. User: "you don't do that checks before the superseding item is applied, and you supersede you don't replace. Once a superseding user or document reference is added then things get reviewed. The incoming citation is not contingent on the reviews"; "Every new cited user quote means seeing all user quotes and the new one to see if there's a match."
- Row D (compare mode): a **data-gathering tool only**, never a normal review mode; the maze setup misused it as a running reviewer (user: "The per sentence and bulk was meant as a data gathering thing not a normal mode").

## If you agree with the recommendations

- Cut: F (whole-node screen) and G (done gate). Default profile never compare (D).
- Simplify: E (judge items citing the same quote together), K (refinements, labels, batches), L (pause for user quotes).
- Add: `instructions` / `report` tags (J), already decided by you.
- Everything else stays as is.
