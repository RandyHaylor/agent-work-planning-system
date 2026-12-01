# Spec: GSN as the node tree

Approved design: `GSN-as-node-tree.md` (user, 2026-11-29: "Approve and build"). Build log #123 onward. This spec replaces the per-node case of `05-spec-assurance-case.md` (#106-#122); the standalone `assurance_case/` core, the inline reference format, `case_quotes` and the verification wrapper are kept and re-used.

Lines marked **(agent interpretation)** are the build agent's reading, not the user's words; each is also in the build log.

## Our model

We model planning on **GSN, Goal Structuring Notation**: the GSN Community Standard Version 3 of the Safety-Critical Systems Club (SCSC) Assurance Case Working Group [GSN_SWG], CC BY 4.0, <https://scsc.uk/gsn>, and use its vocabulary. The whole project is one argument; the node tree **is** the case.

## The user's decisions (from `GSN-as-node-tree.md`)

| Decision | User's words |
|---|---|
| Each node is a Goal; parent -> child is SupportedBy; a node's content becomes the elements attached to that Goal | "lets see if we can have gsn BE our node tree model"; "Child Goals support parent" |
| Levels 1-4 are a plain SupportedBy chain; level 5 branching may use a Strategy | "Pure support chain" |
| The title stays brief; a separate Goal statement field holds the full claim, and that field is reviewed | "why can't it be a generic/brief version of the goal with a field for the full written goal?" |
| Content items are GSN elements (Goal / Strategy / Solution / Context / Assumption / Justification); the reviewer judges each one's type | "Fold GSN into content" |
| Workers write proposals (ordinary content); the planner or admin updates the real elements | "workers write proposals, and the planner or admin updates the real nodes" |
| Undeveloped is a state only, never a task | "undeveloped is a state, never a task" |
| Abandoned node = Defeated | "Abandoned = Defeated" |
| Only an escalation that disputes an element records a Challenge; questions and clarification requests stay plain sibling tasks | "Only disputes are Challenges" |
| A spike's findings support something only through an explicit planner link | "Yes, explicit link only" |
| The open-items list is dropped | "Drop it" |
| Draft, then submit: a node's parts are drafts while built; the planner submits the node and every part is reviewed once; a node in draft blocks new nodes like a failed review | "we'll want a node to be able to be built out without triggering a string of reviews for every single edit maybe"; "Draft, then submit" |

## Removed

1. The separate per-node case: table `assurance_cases`, `planning case ...`, the `/nodes/{id}/case...` routes and the api_client `case_*` methods.
2. The open-items list: `GET /projects/{id}/open-items`, `planning open-items`.
3. Review on write: no write opens a claim review any more; `planning nodes submit` does.

## Data

- `nodes.goal_statement` (text, default empty): the node's Goal statement. Editable by the planner or admin through `nodes create --goal` / `nodes update --goal`.
- `node_content` gains `gsn_type`, `element_id`, `element_references` (JSON list of inline references) and `under`. An item with a `gsn_type` is a GSN element; one without is a plain item (a worker's proposal).
- `argument_links (project_id, relationship, source, target)`: links a planner adds by hand (a Strategy over child Goals, a spike's findings, a Challenge).
- `element_citations (project_id, element_id, reference_id, start_line, end_line)`: the citation list, derived from the elements' inline references and rewritten on every element write (was `case_citations`). `reference_id` is a foreign key to `references`.

## The argument (derived, never stored)

`node_argument` builds the project's GSN case from the tree with the core (`CaseEditor`, so the core's structure rules check it) on every write that changes it, and on every read of it:

- **Node Goal** `N<node id>`: statement = the goal statement (the title until one is written). **Defeated** when the node is abandoned.
- **Content elements**: every open item with a `gsn_type`, identifier `element_id` (GSN-style, unique in the project: G1, S1, Sn1, C1, A1, J1), statement = the item's text, references = its inline references.
- **Relationships**:
  - a main child node (not a tech spike, requirement request or review task): parent Goal SupportedBy child Goal, unless a link already puts something SupportedBy over the child Goal (a Strategy) **(agent interpretation)**;
  - a content element hangs under its `under` element (an element of the same node) or else the node's Goal: SupportedBy for Goal / Strategy / Solution, InContextOf for Context / Assumption / Justification;
  - every link in `argument_links`.
- Side tasks (tech spike, requirement request, review) are not linked to the parent: they are their own Goals until a planner links them (spikes: "explicit link only") **(agent interpretation for requirement requests and review tasks)**.
- **Undeveloped** is computed: a Goal or Strategy with nothing SupportedBy under it. It is never stored and never a task.
- Closed items (resolved / withdrawn) are left out of the argument **(agent interpretation)**.
- A write whose result breaks a GSN rule is refused (422) and nothing is stored.

## Writing elements

- `planning content add NODE --type T --text "..." [--refs REF ...] [--under ID]` (planner or admin). The text holds no citations: quotes are the element's references, `[id:a-b]` or the inline JSON, each checked like any citation (exists, current, in range). A Solution needs one.
- Planner and admin content must have a type ("Planners must pick a type for each item"); worker content must not (a proposal). A worker's proposal keeps inline `[id:a-b]` citations as before.
- `content replace` (author or admin) may change text, references, type and `under`; the element keeps its id.
- `content replace|resolve|withdraw` name exactly one item: an element by its id, a proposal by its number on the node (`item` in `content list`); never a reference id, since items with the same text share one stored reference. Only that item changes; its old text is superseded only once no item holds it. The argument as stored is checked after every content write; an ill-formed one is refused (422) and rolled back.
- `content resolve|withdraw` close an item; the note is a new item, typed when written by a planner or admin (`--type`). Closing an element supersedes its reviews.
- `planning argument link|unlink --project P SOURCE TARGET --as SupportedBy|InContextOf|Challenges` (planner or admin): node Goals are `N<id>`.
- `planning supplementary create ... [--goal "..."] [--challenges ID]`: an escalation that disputes an element records a Challenge from the new node's Goal to it.
- `planning argument show --project P`: every element with its node, type, statement, references (quotes loaded), links, undeveloped / defeated, review status, whether it is a draft, and its review history (see Review).

## Draft, then submit

- A **part** of a node is its Goal statement or one of its open elements.
- A part is a **draft** while its fingerprint (type, statement, own references) differs from the fingerprint of its latest live review, i.e. it was never submitted or changed since **(agent interpretation: links and evidence further down do not make a part a draft)**.
- `planning nodes submit NODE` (planner or admin): refused without a Goal statement; every draft part gets its older reviews superseded and one new `element` review. A user quote an element cites that is new to the project gets the all-quotes check, once per element and quote.
- **Re-review on child submit** (user 2026-11-29: "Re-review on child submit"; build log #131, #134; user 2026-11-30: "Match GSN: re-review direct parent only"): when a child's submit opens a review for a part that is directly SupportedBy an element of the parent node (the child's Goal under the parent's Goal or under a Strategy of the parent node, or a Solution hand-linked there; an unlinked side task never counts), each such element of the parent node that is submitted and not a draft gets its older reviews superseded and one new `element` review. So a changed child Goal statement re-reviews the parent's Goal (or the Strategy over it), since the parent relies on that statement. Only the direct parent node; ancestors further up are not re-reviewed. A draft parent is left to its own submit. **(agent interpretation: "the direct parent" is taken element-to-element, as in GSN, restricted to elements of the parent node.)**
- **Re-review in the same node** (user 2026-11-30: "Yes, same rule" — "Any element whose direct support changed on submit is re-reviewed, same node or parent node."; build log #136): the same rule applies to elements of the submitted node itself: each submitted, non-draft element of the node with a part this submit opened directly SupportedBy it (e.g. G1 under the node's Goal, or Sn1 under G1) is re-reviewed. An element the submit already opened is opened once only. **(agent interpretation: "direct support changed" means a part directly under it was opened by this submit, i.e. its text or references changed; a re-review does not spread further up, so the node's Goal is not re-reviewed when only Sn1 under G1 changed.)**
- Spike/request drafts and non-passed reviews both block new nodes (user 2026-11-29: "Yes and that also means review pass required too"). Closing notes stay typed and reviewed ("Keep: typed + reviewed").
- **Gate**: no new node (or supplementary task) while any node of the project is in draft or any review of a gating kind is pending, taken or failed (409 naming them). Abandoned nodes and review tasks are not counted as drafts **(agent interpretation)**. A review task can always be added.

## Review

- Kinds: `element` (a node Goal or content element), `supersede`, `quote_check`. `element` and `supersede` gate.
- **Two checks** (user 2026-12-01: "it feels like the new gsn structure no longer fits with checking every sentence, agree?", then "Yes, two checks": "GSN elements get two kinds of review. Evidence check (Solutions, quote-backed Goals): 'does the quote say this?' (today's per-sentence question). Argument check (Goals/Strategies with support below): 'do the elements under it together support this claim?' Design decisions bottom out in docs or your approval."; build log #141). Which check an element gets is read from its structure, never from a label the writer sets (packet field `check`):
  - **argument**: the element has at least one non-defeated element SupportedBy it (Goal, Strategy or Solution). Per sentence of the claim: `Does this sentence make a claim that the elements under it, taken together, do not support?`, against the statements of the elements under it (relied-on claims), the references of its own and of the Solutions under it, and the statements of the Context / Assumption / Justification elements InContextOf it (packet field `context`). The elements under it are reviewed separately: their statements are taken as given, their evidence is not re-checked. The contradiction check stays (per_sentence: one yes/no turn per relied-on claim; bulk: the rule line).
  - **evidence**: everything else (Solutions; Goals backed only by their own references; Context, Assumption, Justification; an undeveloped Goal or Strategy). Today's per-sentence question, unchanged: `Does this sentence make a claim not fully supported by an included user or document reference?`.
  - Edge cases **(agent interpretations)**: a Goal with its own references AND elements under it gets the argument check, its own references included; an undeveloped Goal or Strategy gets the evidence check against its own references (so with none it fails until developed or backed); Context / Assumption / Justification get the evidence check (nothing is SupportedBy them); a node Goal follows the same rule.
  - **Through a Strategy (agent interpretation)**: a Strategy is a step of the argument, not a claim, so an element's support reaches through a Strategy under it to what is under that Strategy (recursively through Strategies): a design Goal over Strategy S1 over Goals G2, G3 is judged on S1, G2 and G3 together (user 2026-12-01: "a high-level Goal is backed by the Goals/Strategy under it"). The same reach is used for its references, re-review on submit and supersede.
  - Design decisions bottom out in documents (`planning load` / `cite`) or in the user's approval: the planner proposes the design to the user, the user's answer is captured, `planning cite-exchange` stores it with the proposal as its PRE-INPUT CONTEXT, and a Solution citing it gets the evidence check ("a brief confirmation supports exactly what the question or proposal offered").
- **Evidence scope is direct** (user 2026-11-30: "Direct parent, direct support" — "Match GSN: re-review direct parent only, and a Goal is judged on what's directly under it (child Goals + its Solutions), not all evidence below."; build log #134): an element's included references are its own references and those of the Solutions DIRECTLY SupportedBy it. The Goals and Strategies directly SupportedBy it are not evidence: their statements go in the packet as **claims this relies on (reviewed separately)**, never as quotes. Nothing below them is included. Defeated elements are left out of both. A Strategy is treated like a Goal: its scope is what is directly under it (its child Goals as relied-on claims, any Solutions under it as references), and a Goal over a Strategy relies on the Strategy's statement and on what is under the Strategy (see Two checks, "Through a Strategy") **(agent interpretation)**.
- **Contradiction fails** (user 2026-11-30: "Yes, contradiction fails" — "Add to the reviewer rule: a sentence that contradicts a relied-on claim or a cited reference is not supported."; build log #135): the reviewer rules say so; the per-sentence question stays the core wording. Example: a Goal "entries live 72 hours" relying on a child Goal "entries expire after 24 hours" fails. In per_sentence granularity the rule line is not sent; instead, after each sentence's support question, one yes/no turn per relied-on claim: `Does this sentence contradict this claim: "<claim>"?`; a "yes" fails the sentence ("contradicts <claim>: <reason>"). Asked only while the sentence still passes; stops at the first "yes" **(agent interpretation)**. Bulk keeps the rule line (user 2026-11-30: "both as yes/no chains IF the serial/local mode is set in profile"; build log #137).
- Element packet: claim = the statement; `check` (`evidence` | `argument`); included references = its evidence scope; relies-on claims (identifier, type, statement; "under S1" when reached through a Strategy); `context` (argument check only: the InContextOf Context / Assumption / Justification, one line each); its GSN neighbours; `judge_type` is true for content elements (the writer chose the type) and false for node Goals (every node is a Goal).
- The reviewer asks the per-sentence question, then, when `judge_type`, the GSN type question. Bulk: one turn (six glosses, `right_type` / `suggested_type`). Per_sentence: a chain of single yes/no questions, one per turn, each answered `{"answer": "yes"|"no", "reason": "..."}` (build log #137; questions and mapping are an **agent interpretation** for the user to review): first the question for the presented type; "yes" = right type, stop. "no" = wrong type; then the other types' questions in the order Goal, Solution, Context, Assumption, Justification, Strategy (presented type skipped), stopping at the first "yes", which is the suggested type; no "yes" = wrong type with no suggestion. The questions (glosses of GSN v3, SCSC ACWG, ours): Goal "Is this statement a claim: something stated as true about the system, the requirement or the plan?"; Strategy "Does this statement describe how a goal is broken down into sub-goals (the line of argument), rather than make a claim itself?"; Solution "Is this statement a brief description of a reference to an evidence item (a user quote, a document, test output)?"; Context "Does this statement only give the setting a goal or strategy is stated in (scope, definitions, the environment), and state no decision or requirement?"; Assumption "Is this statement something taken as true without argument for this case?"; Justification "Does this statement say why a goal or strategy is acceptable?". A sentence that a relied-on claim states counts as supported: that claim is reviewed on its own **(agent interpretation)**.
- **Review history on each element** (user 2026-11-30: "So when a review fails, the REASON it fails must be added somehow -to the task itself, I think, in a review history that is visible and presented to the planner/admin agent who's iterating on it."; chose "On each element + brief": "Every element carries its full review history (verdict, reason, the statement it judged); the node brief and `argument show` present it to the planner/admin."; build log #138):
  - Each `element` and `supersede` review record stores, when opened, the statement it judges and that element's own references as written (as citations, `[ref:a-b]`), so a later rewording never changes what an old review is shown to have judged. Superseded records are kept, as before.
  - `case_verification.history(project_id, element_id)`: every `element` / `supersede` record of the element, oldest first, each as {review_id, kind, verdict, superseded, reason, statement, references, created_at, decided_at}. `verdict` is `passed` / `failed` once decided, else the record's status (`pending`, `taken`, or `superseded` when it was superseded before anyone decided it); `superseded` says whether a later submit or close replaced it. The ledger stores the decided verdict on the record (column `verdict`), since superseding overwrites the status. Quote checks are not part of it **(agent interpretation: they judge a user quote against the project's quotes, not the element's statement)**. **(agent interpretation: a decided review that was later superseded keeps its verdict and reason, so the failure stays visible after the resubmit that superseded it.)**
  - `argument show` / GET /projects/{id}/argument: each element carries `history` (that list).
  - The planner brief (GET /nodes/{id}/brief?role=planner, used for planner and admin sessions) lists, under "review history", each part of the node (its Goal N<id> and each element) with one line per review, oldest first: `#<n> <verdict> [<kind>] "<statement judged>" <refs>: <reason>`; failed lines are marked `FAILED`. Parts never submitted say so. The worker brief is unchanged.
  - `planning wait` is unchanged (it reports failed reviews as before).
- **Admin override of a failed review** (user: "Always on + admin override", "give the admin an explicit review fail override ability"; roadmap step 4; build log #142): `planning review override <review> --note "..."` (POST /reviews/{id}/override {note}), admin only (403 otherwise). The review's status becomes `overridden`, which does not gate; its verdict stays `failed`, its reason is kept, and the note is stored on the record (`override_note`, `overridden_at`). The element's status reads `overridden` and it is not a draft. In the review history the entry keeps verdict `failed` and carries `override_note`; the planner brief line reads `FAILED, OVERRIDDEN (<note>)`. A later submit of a changed part supersedes it like any review. **(agent interpretations: only a decided `failed` review of a gating kind (`element`, `supersede`) can be overridden, anything else is 409; the note is required (422 when blank); overriding is not undone by a command, a resubmit replaces it.)**
- Supersede: a superseded reference opens a supersede review for every submitted element with it in its (direct) evidence scope (packet: the claim, its references as cited, the newer reference). A Goal that only relies on a child Goal over that Solution gets no supersede review: the child Goal does, and gates; if the fix changes the child Goal's statement, the child's submit re-reviews the parent **(agent interpretation)**.

## Removed vs kept (code)

- Removed: `commands/case_commands.py`, `commands/case_editing.py`, `commands/list_open_items.py`, `storage/postgres_case_store.py`, `CanEditCase` (now `CanEditArgument`), `Stores.cases`, review kinds `content` and `case_element` (now `element`).
- Kept: `assurance_case/` (unchanged), `case_quotes` (provider, locator; citation list now per project element), `case_verification` (evidence scope, fingerprint, packets; submit, statuses, drafts, supersede), the client's type check and per-sentence question.

## Tests

- `tests/planning_system/node_argument/`: derivation (chain, Strategy link, spike not linked, challenge, defeated, undeveloped, closed items left out), refused ill-formed writes, element ids.
- `tests/planning_system/case_verification/`: submit opens reviews only for draft parts; drafts; direct evidence scope and relied-on claims; re-review of the direct parent and of same-node elements; supersede reviews; packets; review history (failed then passed, statement judged kept after rewording).
- `tests/planning_system/session_brief/`: planner brief shows each part's review history with failure reasons; worker brief does not.
- `tests/planning_system/end_to_end/test_gsn_node_tree_in_process.py`: draft blocks; submit; failed part blocks; fix + resubmit unblocks; worker proposals; challenge escalation; spike link; argument show.
- storage: element citation list and argument links [fake, Postgres].
