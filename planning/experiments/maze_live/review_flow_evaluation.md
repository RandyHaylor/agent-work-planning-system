# Review flow evaluation: maze live run (2026-11-28)

Build log #86 (7): "evaluate the review flow from the run's review logs and bring a short list of tweaks". Data: `review-log/2026-11-28.jsonl` + `2026-11-29.jsonl` (615 attempt records, 21:20 to 00:48 UTC), `server.log` (request order only, no timestamps), the code in `planning_system/server/commands/{content_submission,update_node,supersede_flow}.py`, `server/domain/content_review/review_ledger.py` and `local_client/review_mode/`. The DB was dropped, so review open times and node ids are not available (see "Not measured").

Scripts (all in `analysis/`, run with `python3 <script>` from that folder):

| Script | What it gives |
|---|---|
| `review_stats.py [--errors]` | volume, calls, seconds by kind and profile; server outcome per review (verdict 200 / 409 / release, joined from server.log); compare mode |
| `endpoints.py` | server.log requests by route and status |
| `failures.py node` / `content` / `trial` / `quote` | failed verdicts grouped (node: by flagged statement; content: by claim text) |
| `content_labels.py` | my hand labels of the 125 failed content claims, and the counts |
| `node_rounds.py` | node screens per node (node keyed by its title statement) |
| `node_diff.py [title]` | what changed between a node's screens; fail -> pass transitions; note lines lost |
| `node_final.py <title>` | a node's last screened statements |
| `quote_checks.py` | quote-check sizes, batches and the unparseable answers |

## 1. Volume and cost

615 attempts = 538 distinct reviews (77 retries). 991 model calls. Reviewer model time 43.9 min in total.

| Kind | Profile | Attempts | Model calls | Calls/attempt | Mean s | Median s | Total min |
|---|---|---|---|---|---|---|---|
| content | haiku (bulk) | 244 | 244 | 1.0 | 2.5 | 2.3 | 10.4 |
| content | haiku-compare | 69 | 443 | 6.4 | 13.7 | 10.9 | 15.7 |
| node | haiku | 122 | 122 | 1 | 4.8 | 4.1 | 9.8 |
| node | haiku-compare | 27 | 27 | 1 | 3.5 | 2.8 | 1.6 |
| quote_check | both | 115 | 117 | 1.0 | 2.7 | 2.3 | 5.2 |
| trial | haiku | 38 | 38 | 1 | 2.1 | 1.9 | 1.3 |
| all | | 615 | 991 | 1.6 | 4.3 | 2.6 | 43.9 |

- Compare mode: 69 content reviews cost 443 calls / 15.7 min; the same work in bulk costs ~69 calls / ~3 min. per_sentence alone: 430 calls, 918 s.
- Node screen prompts: median 6.9k chars, max 37.5k.
- Server outcomes: 507 verdicts accepted; 31 verdicts refused with 409 (29 of them node screens superseded while the model worked: 2.9 min wasted); 37 releases (all one quote check, see 3d).

## 2. Churn

What opens a review (code):
- Every content add or replace (`content_submission.submit`): a content review (unless `open_items`) AND a new whole-node screen. `open_node` supersedes the node's pending, taken or failed node screen.
- A title or summary change (`UpdateNode`): a new whole-node screen.
- Content replace: `supersede_for` supersedes every live review of the old item (decided ones too).
- First citation of a user quote in a project: a quote check. A quote-check finding: a supersede candidate and a trial per citing item.

Counts (server.log): 236 content adds + 166 replaces + 33 PATCHes = up to ~435 node screens opened; 149 were taken. So ~285 node screens were superseded while pending. That cost nothing: superseding a pending record already acts as a debounce. The costs are elsewhere:

| | Count |
|---|---|
| Content verdicts later superseded by a replace (309 decided, 131 at the end) | ~178 |
| Node screens decided then superseded (120 decided, 28 at the end) | ~92 |
| Node screens superseded mid-review (409) | 29 |
| Distinct failed content claims rewritten rather than fixed in place (same text later passed) | 124 of 125 |

Rounds per node (node screens, from `node_rounds.py`):

| | Value |
|---|---|
| Nodes screened | 25 |
| Node screens | 149, of which 124 failed (83%) |
| Median screens per node | 7 |
| Task nodes (scaffold/build/wire) | 5 to 11 screens each, 4 to 10 failed before the last passed |
| Span from first to last screen, scaffold/build nodes | 19 to 131 min (overlaps worker time) |
| Fail -> pass transitions with no text change | 1 of 20 |

Every node passed only after its content was edited. What the edits were (`node_diff.py`): on every task node, the planner removed the task instructions and the worker's report. Note lines ever screened -> still there at the last screen: Test scaffold M1 29 -> 3, Build M1 30 -> 2, Test scaffold M2 38 -> 2, Test scaffold M3 30 -> 4, Test scaffold M5 31 -> 1, and so on. Note lines citing loaded test output (worker evidence): 32 -> 5 across all nodes. Example, Build M1 maze grid at the end: title, summary, "keep the build going", "interfaces were approved", 5 open-item lines, 2 decisions. The TASK text and the turn-in were gone.

So the node screen does not just cost rounds; it pushes the planner to delete the record of what was asked and what was built.

## 3. Quality

### 3a. Content reviews: 125 distinct failed claims, all classified (`content_labels.py`)

| Label | Count | Examples |
|---|---|---|
| real catch | 30 | "Approved: start and exit at random cells" citing a status message; "77 pass" citing a 76-test log; "repo and Pages are set up" citing only the request; M7 report says three.js not loaded "because loading is open" when the user had chosen CDN; "about 12 by 12" weakening "12 by 12" |
| uncited, by rule (#60 (4)) | 45 | 20 planner TASK instructions, 20 worker turn-ins / hand-offs, 5 DRAFT proposals |
| nitpick | 27 | "the command 'npm test' is not stated; the reference gives only counts" (14 of these); file name not in the commit line; 10 fail = 27 - 17 not printed |
| nothing-lost on a split requirement | 12 | "Free static hosting; no paid services" fails for omitting "load fast on a phone", which is its own item; "Keep all work on main" fails for omitting "merge first" |
| arguable | 9 | "One input module: one place maps keys and buttons to actions" (elaboration of an approved decision) |
| citation bug #78 (fixed in run) | 2 | cited "t." |

Real catches are 30 of 125 (24%); with arguable, 39 (31%). The two biggest groups are uncited items (by rule) and nitpicks about commands and file names that cited output can't show.

Reviewer flip-flop: "Keep all work on main from now on" with the same citation got 22 passes and 6 fails in 28 reviews.

### 3b. Node screens: 124 failed, 1255 statement findings, 431 distinct statements

| Where the flagged statement sat | Findings |
|---|---|
| note | 771 |
| open_items | 207 |
| technical | 142 |
| context summary | 74 |
| documentation | 40 |
| decision | 14 |
| requirement | 6 |
| plan | 1 |

- open_items: 206 of 207 findings were the second sentence of an open item ("This is my choice.", "Is that what you want?"). The sentence split cuts it from its `VERIFY WITH USER:` prefix, so the prompt's open-items exemption no longer applies. All false alarms.
- note: mostly planner TASK lines ("3. Do not implement the behaviour; the build task does that." flagged 28 times; "Report the files created, ..." 28 times) and worker reports. These items already got their own content review.
- Repeats: 1114 of 1255 findings (89%) were statements already flagged in an earlier screen. After the first screen of a node, later screens mostly repeat themselves.
- Items with their own content review (technical, documentation, decision, requirement, plan: 203 findings) were judged twice, once per item and again per node.

By inspection: the screen's real value is catching guesses in the title and summary (74 findings, e.g. "browser 3D maze game" when no quote says browser) and uncited lines. Most of the rest is double review or the open-items split bug.

### 3c. Trials: 38 failed (28 at the end)

- 36 are user-quote trials. They started 3 to 10 s after a failed quote check (23:06, 23:10, 23:57), so they came from quote-check candidates, not only from same-source detection (#85). The trial prompt is shaped for documents ("THE SAME LINES IN THE NEW COPY (matched by diff)"). For a later chat message it matches unrelated status text, so every one fails ("new copy lacks the cited line"). All false alarms.
- 2 are a reloaded test log (76 -> 77 tests). The trial is right that the count changed; the claim was about the earlier run. Arguable.

### 3d. Quote checks: 40 decided (34 pass, 6 fail), 74 unparseable attempts

- The 6 fails all say the new answer "makes more specific" an earlier one (W moves "one cell per press"; arrows "up and down tilt"). The rule counts adding detail as a change, so a refinement becomes a supersede candidate. A refinement adds to a quote; it does not replace it. Arguable at best, and it feeds the false trials in 3c.
- 73 of the 74 unparseable attempts are ONE review (40 quotes listed; the answer names "U41", which is not in the list). It was taken, failed twice, released, and taken again 37 times. One more came from the batching bug: batch 2 (U41..U42) runs in the same conversation, and the model named U7 from batch 1.

### 3e. Compare mode

67 compared: 65 agreed, 2 disagreed. In both, per_sentence failed and bulk passed: "Approved: the commit author as it is" and "Approved: cells with x and y ..." both cite a status/tool-output message, not a user approval. per_sentence was right both times. So compare mode cost 6.4x the calls to find 2 extra catches in 67 reviews (3%).

## 4. Where the time went

| | Value | Source |
|---|---|---|
| Run, whole | ~3 h 15 min | results.md |
| Review log window | 21:20 to 00:48 UTC (3 h 28 min) | review log |
| Reviewer model time | 43.9 min (32.5 + 11.4) | review log |
| Empty review polls | 5811 x 5 s poll = ~8.1 loop-hours idle | server.log |

With two loops for most of the window, reviewers were idle most of the time. After the second (bulk) loop was added, reviewer capacity was not the wait. The wait was rounds: a node needed a median of 7 screens, and each failed screen needs a planner edit and another screen. Time spent in the planner and workers, and the open -> decided latency, are not in these logs.

## 5. Keep / tweak

Keep:
- Content review in bulk on Haiku: 2.5 s, 1 call, catches real errors (30 of 125, plus wrong citations and stale counts).
- Nothing-lost check: real catches ("about 12 by 12", dropped account name) where the item is the only record of the quote.
- Superseding a pending node screen on the next change: already debounces ~285 screens for free.
- Review logging: every number here came from it.
- The planner's response to fails: fix citations, add VERIFY WITH USER items, hold the chain.

Tweak, ranked by expected effect:

1. **Node screen: skip open_items items and lines already covered by their own content review.** Screen only the title, the summary and items that have no review of their own (notes). Effect: removes 207 + 203 of 1255 findings (33%) outright, including the open-items split bug (206 false alarms). Also keep each open item whole (don't sentence-split items whose line starts with a prefix).
2. **Don't let the screen push deletion of task instructions and turn-ins.** Either exempt the planner's task text and worker reports from guess hunting (they are instructions and records, already reviewed as notes), or give them a tag of their own with the same exemption as open_items. Effect: the 771 note findings fall to the real ones; task nodes keep their TASK text and evidence (32 -> 5 evidence lines in this run). Needs a user decision (it changes #60 (4)).
3. **Quote check: tolerate unknown labels and stop the poison loop.** Ignore (and log) a label not in the batch instead of failing the attempt; run each batch in a fresh conversation, or number every batch from U1; after N releases, mark the review failed with "reviewer could not answer" so it shows to the planner. Effect: removes 74 wasted attempts (37 take/release cycles) on one review.
4. **User-quote supersede: refinements are not changes, and trials need a quote-shaped prompt.** Drop "narrows, widens, adds to, makes more specific" from the change rule (keep replace / contradict / remove), and for a user-quote candidate show the trial the new answer, not a diff-matched "new copy". Effect: the 6 quote-check fails and 36 false trials (and their requirement-request nodes) go away. #86 (5) (no same-source for user exchanges) alone does not cover these, by the timing above.
5. **Nothing-lost: count sibling items.** Give the reviewer the node's other items that cite the same quote lines, and fail only for a condition none of them keeps. Effect: removes the 12 split false alarms (and the 6 flip-flop fails on "Keep all work on main").
6. **Evidence carries its command.** Worker brief / a helper: save test output with the command line at the top (e.g. `$ npm test` first line), so a citation shows it. Effect: removes about half of the 27 nitpicks (14 are "command not stated") without loosening the reviewer.
7. **Drop compare mode by default.** Keep `--granularity both` as an opt-in experiment. Effect: 6.4x fewer calls per content review (443 -> ~69 here) for 2 missed catches in 67. If its catches matter, use per_sentence only for requirement / decision items.
8. **Node screen: report only new findings.** When a screen fails on statements that failed before and haven't changed, say so ("unchanged since rev-..."), or skip the call when the node's statement set equals one already screened. Effect: 89% of findings were repeats; fewer, shorter fail lists for the planner. Lower priority once 1 and 2 are in.

Not supported by the data (so not proposed): debouncing node screens by time (superseding pending screens already absorbs ~285 opens at no cost; only 29 were lost mid-review), and batching reviews per node (reviewer time was 44 min of a 3.5 h window; the loops were idle).

## Not measured

- Review latency (open -> taken -> decided): the server log has no timestamps and the DB is gone. Add `created_at` / `decided_at` to the review log or keep the DB next time.
- Node ids: node screens are keyed by title here; a renamed node splits (none seen except "GitHub repo and Pages" twice in the transition list).
- Exactly how many reviews were opened per trigger (content add vs replace vs PATCH vs supersede confirm): estimated from route counts.
- Which trials came from quote checks vs same-source: inferred from timing only.
- Planner and worker time, and how long a planner waited on reviews.
- Whether the 45 uncited items should have been cited or exempted: that is the rule (#60 (4)), not reviewer quality.
- My hand labels (3a) are one reader's judgment; the per-claim list is in `content_labels.py` to re-check.
