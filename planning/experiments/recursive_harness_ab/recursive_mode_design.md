# Test 4: how to A/B test a recursive mode (design only, not run)

User: "Let's a/b to see if a recursive mode makes sense, but we wouldn't replace the primary mode". So the test compares an **alternative mode** against the primary 7-level flow on the same requests; the primary mode stays the default whatever the result.

## The two arms

- **A, primary mode (as shipped):** planner walks levels 1-7 top down; levels 6/7 tasks go to workers (`planning task start`), reviews as today.
- **B, recursive mode (alternative):** concept steps, from `recursive-learning-harness.txt`: each node receives a request, classifies its type, loads the rules for that type, decides to ask (escalating a question to its parent, which answers, rewrites or passes it up) and then decides to **do it itself or split it** into child nodes (research / spike / planning / work / review / test). Children get narrowed context. Same server, same node type, same reviews; only the session brief and the split/do decision differ.

## What is held identical

Same user (a scripted test user answering from a fixed answer sheet, so both arms get the same answers), same model per role (Haiku), same projects (the three in `projects/`, plus one larger: maze with phone controls), same repo start state, same review settings, same budget caps.

## What is measured

- **Outcome:** the built project's acceptance test suite (written in advance per project, hidden from both arms) pass rate; maze also the phone check script.
- **Shape:** node count, depth, nodes rated too wide / too deep by the blind judge (as in test 1).
- **Context per node:** brief size in tokens (median, max): the recursive claim is that narrowed context shrinks prompts.
- **Questions:** questions reaching the user, answered-in-the-tree vs escalated, redundant questions.
- **Requirement drift:** user requirements that reach no worker (gaps), invented details.
- **Cost and time:** total USD per arm, wall-clock, failed reviews, reruns.
- **Runaway guard:** a depth cap (e.g. 4) and a time cap per run (the concept: "iterate for n depth or a limited amount of minutes"); count runs that hit a cap.

## Size and cost estimate

The maze live run took ~3 h with fixes; a clean run with Haiku workers and reviewers is roughly 60-150 Haiku calls. At the per-call costs seen here (~$0.01-0.05 for a one-shot; agentic sessions with tools run larger, assume ~$0.10-0.50 per session), one project run is roughly $5-25. 3 projects x 2 arms x 3 runs = 18 runs: ~$100-450 and ~1-2 days unattended. A cheaper first cut: wordcount only, 3 runs per arm (~$15-75), to check the recursive arm terminates and produces a working build before spending on the rest.

## Prerequisites (not built)

A recursive-mode brief (split-or-do decision, type detection, question pass-up), a scripted test user, hidden acceptance suites, and a harness that runs a whole project unattended and collects the metrics above.
