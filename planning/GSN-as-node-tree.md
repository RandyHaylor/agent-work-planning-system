# GSN as our node tree

APPROVED by the user on 2026-11-29 ("Approve and build"). Written to answer the user: "lets see if we can have gsn BE our node tree model, and how the work we have done already would alter/match/not match".

GSN terms come from `planning/source-material/GSN-v2-to-v3-changes-SCSC-ACWG-2021.txt`. Our current model comes from `05-spec-project-tree.md`, `process-levels.md` and build log #86-#122.

## The core idea

Each node is a GSN **Goal**: a claim about the project. Parent → child is **SupportedBy**. A node's content becomes the elements attached to that Goal. The whole project becomes one argument, "this plan and this build do what the user asked", and the evidence at the bottom is your quotes, documents, and finished work.

```
G  What we're doing: <claim>              (level 1)
└─ G  Done means: <claim>                 (level 2)
   └─ G  The high-level plan meets the DoD    (level 3)
      └─ G  The walkthroughs show the plan works   (level 4)
         └─ S  Argue over each module          (Strategy: the first branching)
            ├─ G  Module A meets its spec      (level 5)
            │  └─ G  Module A's tests pass     (6/7: task nodes)
            │     └─ Sn  evidence: test output, commit
            └─ G  Module B ...
```

## Match: what fits as it is

| Ours today | GSN | Notes |
|---|---|---|
| One generic node type | Goal | A node's GSN type is a property, not a new node type, so this keeps "one generic node type". |
| Parent / child | SupportedBy | |
| Level 5 branching into modules | Strategy ("argue over each module") | Shows *why* the split covers the parent. Today nothing records that. |
| Content: a requirement or decision with your quote | Goal or Context with references; Solution = the quote | Already built in the case layer. |
| Per-sentence review, gate on failure (#99) | independent review of each element | GSN v3: "use of GSN alone does not create a good argument – needs process including review and challenge". |
| Writer must not choose the type | reviewer judges the element type | Already built (#113). |
| A node with nothing backing it yet | undeveloped Goal | A state only, never a task (user, 2026-11-29). |
| Requirements not inherited (only the context summary passes down) | Context is attached to one element | Fits. |

## Alter: what would change

| Ours today | Change | Risk |
|---|---|---|
| Node `title` is "generic topic, no claims" (spec) | The title stays brief. A new Goal statement field holds the full claim, which is reviewed. | Planners write a reviewed claim for every node. |
| Content items (free text + citations) | Each item is a GSN element (Goal / Context / Assumption / Justification / Solution) on its node | Planners must pick a type for each item, and the reviewer checks it. |
| Separate per-node case + `planning case` commands (#110-#122) | Removed: the node tree *is* the case | Throws away the parallel layer, not the core package: the standalone core stays as the structure and vocabulary. |
| Open-items list (ASK USER / RESEARCH) | Dropped (user, 2026-11-29). Small gaps are resolved at once; big ones become nodes. | |
| Worker turn-in report | Worker writes a **proposal** (ordinary content); the planner or admin adds the real Solution (user, 2026-11-29) | |
| Escalation / requirement request (sibling task placed before) | Still a sibling task. It could also be recorded as a GSN **Challenge** to the element it disputes. | An option, not required. |

## No match: ours, GSN has nothing for it (keep as is)

GSN describes an argument. It does not describe running the work. These stay as node attributes and mechanisms, unchanged:

- order and `depends_on`, `ready_siblings`, `insert_before`
- state (assigned / in progress / done / abandoned), assignee, branch, merging
- levels 1-7 and their rules (1-4 a straight line, all levels every time)
- context summary passed down, session briefs
- quote capture, document cache, supersede, halt, permissions, workers never edit their task node

## Answered by the user (2026-11-29)

1. **Levels 1-4:** a plain SupportedBy chain. Answer: "Pure support chain".
2. **Node title:** the node keeps a brief, generic title and gets a separate field holding the full Goal statement, and that field is what's reviewed. User: "i'm worried claims are too long for titles here. why can't it be a generic/brief version of the goal with a field for the full written goal?"
3. **Abandoned nodes** are marked **Defeated**. Answer: "Abandoned = Defeated".
4. **Escalations:** only one that disputes an element also records a **Challenge** to it. Questions and requests for clarification stay plain sibling tasks. User: "an escalation can be a question, request for more info/clarification - is that a 'challenge'?" Answer: "Only disputes are Challenges".
5. **Spikes:** a spike is a Goal node. Its findings support something only when a planner explicitly links them. Answer: "Yes, explicit link only".
6. **Earlier answers in this conversation:**
   - fold GSN into content ("Fold GSN into content")
   - workers write proposals, and the planner or admin updates the real nodes
   - drop the open-items list ("Drop it")
   - child Goals support the parent ("Child Goals support parent")
   - undeveloped is a state, never a task

7. **Review timing:** a node's parts are a draft while it's being built. The planner submits the node, and all its parts are reviewed once. A node still in draft blocks new nodes the same way a failed review does. This replaces review on write (#102). User: "we'll want a node to be able to be built out without triggering a string of reviews for every single edit maybe". Answer: "Draft, then submit".

## Still open

- **Order of work vs. structure of the argument.** Ordering (`depends_on`) stays ours, since GSN has no notion of sequence. This is listed for completeness; nothing needs deciding.

## What happens to work already done

- **Kept unchanged:** the node tree code, levels, tasks, branches, workers, review ledger and gate, quotes, documents, supersede, briefs, halt, permissions.
- **Kept, re-used:** the standalone `assurance_case/` core (types, rules, schema, ReferenceProvider) and the inline reference format; the citation list table; the reviewer's type question.
- **Removed:** the separate per-node case (table `assurance_cases`, `planning case` commands), and the open-items list.
- **Changed:**
  - content items get a GSN type
  - each node gets a Goal statement field, and the title stays brief
  - worker reports become proposals
  - abandoned means Defeated
  - an escalation that disputes an element records a Challenge to it
