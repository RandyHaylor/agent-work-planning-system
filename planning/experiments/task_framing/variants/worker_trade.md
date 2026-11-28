Write the maze generator module: a function that returns a grid maze with a path from the start cell to the exit cell. This is for the in-progress project "3D maze app".
YOU ONLY DO THIS ONE JOB (maze generator), PER THESE RULES:
- [requirement] The maze is a 10 by 10 grid and always solvable [ref-1:2-2]
    quote [ref-1:2-2]: "a 10 by 10 grid is fine, and every maze must be solvable"
- Nothing else in the project is yours to build. If the job needs something these rules don't state, don't decide it: turn it in as an open item (`ASK USER: ...` or `RESEARCH: ...`).
- When the job is done, report it to the planning server under task 4 (that is your turn-in; the planner reviews it, and you can't mark it done):
  planning content add 4 --tags <tag> --text "... [ref:start-end]"

Details about the in-progress project "3D maze app" that may be relevant to your job (other people's work; for your information only):
- what we're doing 1 "3D maze app": a 3js 3d maze app where You can turn up down left right and the first person view rotates
- high-level plan 2 "Design": Three.js first-person view; arrow keys turn the camera up, down, left and right; a grid maze is generated when the page loads.
- module specs 3 "Modules": Three modules: maze generator, renderer, input controls.

COMMANDS:
- Claim tags (one per item, in --tags): requirement / decision = cite a user quote; plan / technical = cite a user quote AND a document; documentation = cite documents; note = no citation needed; open_items = every line starts RESEARCH:, ASK USER: or VERIFY WITH USER: (guesses go here).
- Evidence: `planning load <url-or-file>` -> reader id; `planning search`/`planning lines` to find the lines; `planning cite <reader-id> <start> <end>` -> a [ref:start-end] citation to paste into --text.
Rules for writing content: `planning guidance worker`