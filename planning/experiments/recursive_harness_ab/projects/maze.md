## SHORT
Level 1 "What we're doing" (3D maze app): the user's words: "a 3js 3d maze app where You can turn up down left right and the first person view rotates"; "a 10 by 10 grid is fine, and every maze must be solvable"; "it should work on my phone too".
Level 2 "High-level plan": Three.js first-person view in a browser page; a grid maze is generated when the page loads; the player walks the maze and turns the camera.

## FULL
Level 1 "What we're doing" (3D maze app): the user's words: "a 3js 3d maze app where You can turn up down left right and the first person view rotates"; "a 10 by 10 grid is fine, and every maze must be solvable"; "it should work on my phone too"; "put it on github pages".
Level 2 "High-level plan": static web page (no server), Three.js for rendering, plain JavaScript ES modules, Node's built-in test runner (`node --test`) for logic tests. A 10x10 maze is generated on page load; first-person camera; keyboard arrows on desktop, on-screen buttons on phones.
Level 3 "Spikes": Three.js r160 loads from a CDN as an ES module (docs cited); a recursive-backtracker maze over a 10x10 grid always yields a perfect (solvable) maze (cited).
Level 4 "Technical plan": modules are pure logic where possible so they test in Node without a browser; rendering and DOM input are thin adapters. Repo: public GitHub repo `maze-app`, served by GitHub Pages from `main`.
Level 5 "Module specs" (approved):
- maze_generator (`src/maze.js`): `generateMaze(width, height, rng)` -> `{width, height, cells}`; each cell `{north, south, east, west}` booleans (true = wall); start (0,0), exit (width-1,height-1); always solvable.
- player_state (`src/player.js`): position `{x, y}` in cells, `yaw` and `pitch` in radians; `turn(state, dYaw, dPitch)` clamps pitch to [-pi/3, pi/3]; `walk(state, maze)` moves one cell forward unless a wall blocks; returns new state.
- input_controls (`src/input.js`): maps keys (ArrowLeft/Right/Up/Down, W) and on-screen buttons to commands `turnLeft|turnRight|tiltUp|tiltDown|walk`; `bindInput(target, onCommand)`.
- scene_renderer (`src/render.js`): builds Three.js meshes from a maze; `updateCamera(camera, playerState)`; not unit-tested beyond construction.
- app_main (`index.html`, `src/main.js`): wires generator, state, input and renderer; shows a "You escaped" message at the exit.
