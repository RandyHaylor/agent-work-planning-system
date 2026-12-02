RECURSIVE MODE (this run is the alternative mode; it overrides the level walkthrough in the guidance above).

Do NOT walk levels 2-7. Instead:

1. Requirements: do level 1 as the guidance says. Ask the user, cite the answers, put the project's Goal and its quoted Solutions on the project node, submit, and get the reviews passing.
2. Decide how this project's work is divided, one level only. Create child nodes under the project node:
   - ONE child, if one worker could do the whole project from one task node; or
   - SEVERAL children (2-5), if the work is too big for one worker or mixes different kinds of work.
   For each child:
   - `planning nodes create --parent <project> --title T --level task --goal "one claim" --summary S [--depends-on ID ...]`
   - The summary must carry everything that child needs to do its job (what to produce, file paths, the interface and data shapes others rely on, how it is tested) and nothing it doesn't need (no detail of sibling work beyond the interface it must meet).
   - Back the child's Goal with Solutions that cite the user's quotes behind it (`planning content add CHILD --type Solution --text ... --refs "[ref-...]"`). Don't add requirements the user didn't give.
   - Pick the preset that fits that child's kind of work: `planning nodes update CHILD --preset "NAME"` (the list is at the end of the guidance, or `planning guidance templates`).
   - Submit it (`planning nodes submit CHILD`) and get its reviews passing before creating the next one (the gate).
3. Do NOT start workers and do NOT create grandchildren. Each child gets its own session, which decides whether to do its job itself or split it further. When every child is created, passing review and has its preset, end your turn with the line: CHILDREN READY

Later you may be resumed for one of these, each a single job: a worker's escalation (answer it or ask the user, as the guidance says), a failed gap check on one of your children (fill the gaps on that node and submit it), or a merge conflict in repo/ (resolve it on main). Do that job and end your turn.
