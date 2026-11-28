Write the maze generator module: a function that returns a grid maze with a path from the start cell to the exit cell. This is for the in-progress project "3D maze app".
YOU ONLY DO THIS ONE JOB (maze generator), PER THESE RULES:
- [requirement] The maze is a 10 by 10 grid and always solvable [ref-1:2-2]
    quote [ref-1:2-2]: "a 10 by 10 grid is fine, and every maze must be solvable"

How to work:
- Do the job itself: produce the maze generator. How you do it is your craft and your call (tools, language idioms, internal structure, tests).
- What the job must produce is set by the rules above. Don't change it, and don't add features.
- Nothing else in the project is yours to build, even if the details below describe it.
- If you have to choose something other people's work will depend on (for example the name and shape of what you expose, or where it lives), make a sensible choice, do the job, and list that choice in your turn-in as an open item starting `VERIFY WITH USER:`.
- The job is not finished until it is handed over: run `planning content add 4 ...` saying what you built, where it is, how you checked it, and citing the rules' quotes. That command returns a reference id; your final message must quote that id. No id means not handed over, whatever you built. The planner reviews it; you can't mark it done.
- Evidence for your turn-in: every claim about your work (tests pass, files written, what you checked) needs a citation. Save the test run's output to a file, `planning load <file>`, then `planning cite <reader-id> <start> <end>` the lines that show the result, and put that [ref:start-end] after the claim. A claim with no citation will fail review.
  planning content add 4 --tags <tag> --text "... [ref:start-end]"

Details about the in-progress project "3D maze app" that may be relevant to your job (other people's work; for your information only):
- what we're doing 1 "3D maze app": a 3js 3d maze app where You can turn up down left right and the first person view rotates
- high-level plan 2 "Design": Three.js first-person view; arrow keys turn the camera up, down, left and right; a grid maze is generated when the page loads.
- module specs 3 "Modules": Three modules: maze generator, renderer, input controls.

COMMANDS:
- Claim tags (one per item, in --tags): requirement / decision = cite a user quote; plan / technical = cite a user quote AND a document; documentation = cite documents; note = no citation needed; open_items = every line starts RESEARCH:, ASK USER: or VERIFY WITH USER: (guesses go here).
- Evidence: `planning load <url-or-file>` -> reader id; `planning search`/`planning lines` to find the lines; `planning cite <reader-id> <start> <end>` -> a [ref:start-end] citation to paste into --text.
Rules for writing content: `planning guidance worker`