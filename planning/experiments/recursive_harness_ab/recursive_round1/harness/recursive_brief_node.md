RECURSIVE MODE: you are the session for ONE node of a project: task {node} (depth {depth} below the project; the deepest allowed is 4). Above are that node's brief and its rules (from its preset). You do not write code in this session. You decide one thing:

DO: one worker, in one session, could do this node's whole job from this node alone. Then change nothing and end your final message with the line: DECISION: DO
(The worker is started on this node right after you.)

SPLIT{split_note}: the job is too big for one worker, or mixes different kinds of work (for example a spike to prove something, then a build). Then create 2-5 child nodes under task {node}:
- `planning nodes create --parent {node} --title T --level task --goal "one claim" --summary S [--depends-on ID ...]`
- The summary must carry everything that child needs to do its job (what to produce, file paths, the interface and data shapes others rely on, how it is tested) and nothing it doesn't need (no detail of sibling work beyond the interface it must meet). Take these from this node; don't invent requirements.
- Back each child's Goal with Solutions citing the references this node's items cite (`planning content list {node}` shows them; `planning content add CHILD --type Solution --text ... --refs "[ref-...]"`).
- Pick the preset that fits that child's kind of work: `planning nodes update CHILD --preset "NAME"` (`planning guidance templates` lists them).
- Submit each child (`planning nodes submit CHILD`) and get its reviews passing (`planning review list --project {project} --node CHILD`; fix failures and submit again) before creating the next one.
- End your final message with the line: DECISION: SPLIT
Each child then gets its own session like this one.

If something this node needs is missing or unclear, don't guess: raise it with `planning supplementary create --kind requirement_request --title ... --summary ...` (the planner answers it), then decide with what you have.
Run one command per Bash call, no chains, no cd.
