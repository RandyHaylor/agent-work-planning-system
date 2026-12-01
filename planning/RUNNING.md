# Running the planning system: cold start

For an agent (or person) who has never seen this repo. Follow it top to bottom: setup, credentials, capture hooks, a reviewer loop, then your first project. Every command here was run against a throwaway database and server on 2026-12-01 (build log #146).

Run everything from the repo root unless a step says otherwise. Two hard rules:
- **Never start a `claude -p` / Claude Code session with the repo as its working directory** (a Stop hook in this repo auto-resumes sessions there). Run planners, workers and review loops from a folder outside the repo; call the CLI as `uv run --project <repo> planning ...` or through a wrapper script.
- **Never start or stop the local model server** (llama.cpp on 127.0.0.1:8898). It is shared and has one slot.

## 1. Setup (once)

1. **Postgres:** `docker compose up -d --wait` (container on 127.0.0.1:5433).
2. **Install:** `uv sync --extra test`. Node is also needed (quick-json-reader).
3. **`.env`** (repo root, gitignored) holds `PLANNER_DB_PASSWORD` and `PLANNING_DSN=postgresql+psycopg://planner:<password>@127.0.0.1:5433/planning_system`.
4. **Database:** `uv run planning-server bootstrap` creates the database named in `PLANNING_DSN` if missing, runs the migrations and sets the admin password (prompted; or `PLANNING_ADMIN_PASSWORD` for a non-interactive run). Change it later with `uv run planning-server set-admin-password`. The admin password belongs to the user: an agent never types or reads it.
5. **Server:** `uv run planning-server run` serves HTTPS on `https://127.0.0.1:8788` with the self-signed certificate `certs/server.crt` (made on first run).

Prototype: there is no data to keep. To start clean, drop the database and run `bootstrap` again.

**A second server beside a running one** (for a test): copy `config/` to a folder of your own, change `server.http_api.port` in its `server.json`, point `PLANNING_DSN` at another database name, and run `uv run planning-server --config <folder> bootstrap` then `uv run planning-server --config <folder> run` (from the repo root: `certs/` is found relative to it). Every client then uses that port in `PLANNING_URL`.

## 2. The client and credentials

The CLI is `uv run planning ...` (prints JSON; `--text` before the command for readable output; `planning <command> [<sub>] --help` for its options). Every client needs:

```
PLANNING_URL=https://127.0.0.1:8788
PLANNING_CA_CERT=<repo>/certs/server.crt
PLANNING_TOKEN=<token>
PLANNING_CLIENT_HOME=<folder>      # optional; default ~/.planning-client (captured prompts, review log, halt marker)
```

- **Admin session:** `planning admin login` opens a password popup for the user; it prints the session token. The agent gets the token, never the password. (Scripts post the password to `POST /admin/sessions {"password": ...}`, which is what the popup does.) `planning admin logout` ends it. `planning me` shows who a token is.
- **Project and planner:** `planning projects create --title T --summary S` (admin) returns the project node (its id is the project id). `planning credentials mint --role planner --project P --agent planner-1` (admin) returns the planner's token. `credentials revoke|rotate ID`. Roles: `admin`, `planner`, `worker`; a worker token comes from `task assign` (below).
- **Quote key (your words as quotes):** `planning credentials quote-key --label <this machine>` (admin) stores a key in the client home, so captured prompts can be synced to the server as user quotes.

## 3. Capture hooks (the user's words become quotes)

`planning client install-hooks` adds two hooks to Claude Code's user settings (`~/.claude/settings.json`, backed up first): UserPromptSubmit (every prompt) and PostToolUse on AskUserQuestion (the user's answers). Start a NEW Claude Code session so they load. Each prompt is captured to the client home with the text before it (the question it answers).

- `planning client exchanges [--last N]` lists captured exchanges with their local ids.
- `planning cite-exchange LOCAL_ID` syncs one to the server and prints its citation, e.g. `[ref-<id>:2-2]` (line 1 is the text before it; the user's words start at line 2). Cite that in an element's `--refs`.

The hooks need the client home to hold a quote key (step 2), and the session's environment needs `PLANNING_URL` / `PLANNING_CA_CERT` / `PLANNING_CLIENT_HOME` for `cite-exchange`.

## 4. The reviewer loop

Every element is reviewed by a reviewer model. The planner creates a standing review task, and a loop serves it:

```
planning nodes create --parent P --title "citation review" --level build --summary "Standing task: review cited claims." --labels review
planning task assign <review node> --agent reviewer-1 --branch main --token-file <work dir>/tokens/reviewer-1.token
planning nodes state <review node> in_progress
PLANNING_TOKEN="$(cat <work dir>/tokens/reviewer-1.token)" planning review serve --project P [--profile local|local-bulk|haiku|haiku-per-sentence] [--poll-seconds 5] [--once]
```

Run the loop from a folder outside the repo. Profiles are in `config/reviewer_profiles.json`: `local` (default) = the local llama.cpp gemma at 127.0.0.1:8898, asked per sentence as chains of yes/no questions; `haiku` = headless `claude -p --model haiku` in bulk (billed). `--granularity both` runs both methods for data gathering only. `planning review log [--review ID] [--last N]` shows every turn the client sent and the answers (the log keeps whole records; a day file moves aside at 10 MB, and past 200 MB the oldest files go). Each Haiku review runs in a fresh `claude -p` session. A review left `taken` by a crashed loop goes back to the queue at the first take after `content_review.lease_minutes` (default 10, `config/server.json`). A reviewer that keeps failing releases each review and waits longer each time (up to 5 minutes) before taking again. Review tasks (label `review`) are never gated, never drafts, never part of the argument, and nobody writes elements onto them.

## 5. Your first project (the GSN workflow)

The whole project is one GSN argument (Goal Structuring Notation; see "The model" below). As the planner (planner token):

1. **The project's Goal:** `planning nodes update P --goal "the full claim of what we're doing"`. It's a draft until submitted.
2. **Ask the user, cite the answer.** The user's words are the evidence. Ask (AskUserQuestion is captured too), then `planning client exchanges`, `planning cite-exchange LOCAL_ID` -> `[ref-x:2-2]`.
3. **Hang elements under the node's Goal:** `planning content add P --type Solution --text "The user's answer on X." --refs "[ref-x:2-2]"` (prints its id, e.g. Sn1); `planning content add P --type Goal --text "The claim" --refs "[ref-x:2-2]"` (G1), or `--under G1` to hang a Solution under G1. Documents: `planning load <url|file>` (prints each loaded item with its `cache_id`) -> `toc ID` / `get ID --section N` / `lines ID START END` -> `planning cite ID START END` -> a citation to use the same way.
4. **Submit:** `planning nodes submit P` puts every changed part up for review once. Watch with `planning review list --project P` and `planning argument show --project P`.
5. **Fix failures** (below), submit again, until nothing is pending or failed. Then add the next level's node: `planning nodes create --parent P --title T --goal "..." --level LABEL --summary S`.
6. **Levels:** 1 What we're doing, 2 Definition of done, 3 High-level plan, 4 Walkthroughs (each one node, a straight chain), 5 Module specs (branching starts here), 6 Test scaffold (per module a task whose worker commits the hollow module and its tests to the project's repo), 7 Build (per module a task that depends on its level-6 task and makes those tests pass; a worker sees only its own task node, so each task node carries the interface with every data shape, the file paths and the test command). `planning guidance planner` is the full planner guidance; `planning brief NODE --role planner` is a session's short start prompt (also shows the node's review history).
7. **Workers:** `planning task assign NODE --agent A [--branch B] --token-file <work dir>/tokens/A.token` writes the worker token to that file (owner-only) and prints its path, never the token (without `--token-file` it prints the token) (default branch `task/<node id>-<slug>`; the worker commits there, the planner merges). `planning task start NODE --agent A --token-file <work dir>/tokens/A.token --dir <work dir>/repo [--role worker|planner] [--model M]` starts a headless Claude Code session (billed; the project's repo outside this repo). `planning wait --project P --node N [--timeout 540]` returns when the worker has exited and its reviews are decided, or after the timeout with `progress` (decided during the wait, pending, taken) and `next` (run it again). A worker writes proposals (`planning content add NODE --text "... [ref:a-b]"`, no type); the planner turns them into elements. `task stop A`, `task list`.
8. **Work directory:** the folder the planner's session starts in. The project's repo goes in `<work dir>/repo`, every token in `<work dir>/tokens/`; tokens are never printed and never written anywhere else.
9. **A worker's escalation** (`supplementary create`) arrives as a draft node with no goal statement, and drafts block new nodes. The planner handles it at once: give it a goal, record the answer, submit it; or, when it no longer applies, `planning nodes update NODE --summary "Abandoned: <why>"` then `planning nodes state NODE abandoned`.

To run the planner itself as an ordinary interactive Claude Code session (how the maze tests do it, `scripts/live_maze_setup.py`): a folder outside the repo with the capture hooks in its `.claude/settings.json`, the planner's env vars, and a system prompt made of `planning brief P --role planner` followed by `planning guidance planner`; then `claude --setting-sources project --append-system-prompt "$(cat prompt.md)"`.

## The model: GSN, and the node tree is the argument

We model planning on **GSN**: the GSN Community Standard Version 3 of the Safety-Critical Systems Club (SCSC) Assurance Case Working Group, free at <https://scsc.uk/gsn> under CC BY 4.0; we use its vocabulary. Spec: `05-spec-gsn-node-tree.md` (design and the user's words: `GSN-as-node-tree.md`). Every node is a **Goal** (`N<node id>`: a brief title plus a reviewed goal statement); each main child's Goal supports its parent's (**SupportedBy**). A node's content items are GSN elements: **Goal** (a claim), **Strategy** (how a goal is broken into sub-goals), **Solution** (a reference to an evidence item: a user quote or a document), **Context**, **Assumption**, **Justification**, hung under the node's Goal by SupportedBy or **InContextOf**. A Goal or Strategy with nothing under it is **undeveloped**; an abandoned node is **Defeated**; an escalation that disputes an element is a **Challenge**. (These glosses are ours, not the standard's wording.)

- `planning content add NODE --type T --text T|--file F [--refs ...] [--under ID] [--tags ...]`; `content replace NODE ITEM --text T [--type ...] [--refs ...] [--under ...]` (author, or admin to repair; changing the type issues a new id, e.g. C1 -> G2, and its history follows); `content list NODE`; `content resolve|withdraw NODE ITEM --note "..." --type Justification [--refs ...]` (a planner's or admin's note is itself a typed element and is reviewed on the next submit like any other: one sentence that names what is closed (not by its id) and gives the reason as the quote states it, with that quote, e.g. `--note "The 15 by 15 size is withdrawn because the user changed the maze to 20 by 20 cells." --refs "[ref-x:2-2]"`; without references it fails and gates; a worker's note takes no `--type`); a closed element leaves the argument and its reviews stop gating. ITEM is an element id (G1, Sn2) or a proposal's number (`item` in `content list`), never a reference id. A write that would leave the argument ill-formed is refused (422) and nothing is stored.
- References: `[reference-id:start-end]` or the inline W3C Web Annotation JSON. A write is refused only for a bad citation (malformed, unknown, superseded, out of range) or a broken GSN rule; the reviewer judges whether the evidence is enough.
- `planning argument show --project P` (every element: node, type, references with quotes, links, undeveloped / defeated, review, draft, review history); `planning argument link|unlink --project P SOURCE TARGET --as SupportedBy|InContextOf|Challenges` (a node's Goal is `N<node id>`).
- Workers: `planning supplementary create --kind tech_spike|requirement_request --title T --summary S [--goal "..."] [--challenges ID]`.
- Reader: `planning load <url | file ...> [--strategy NAME]` or `load --search "terms"`; `toc ID`, `get ID --section N`, `search TERMS --ids ID ...`, `json ID`, `lines ID START END`, `cite ID START END`. `planning references search QUERY`, `references get|lines|render ...`, `references supersede OLD NEW --project P`.

## Review: draft, submit, two checks

- **Draft, then submit.** Parts are drafts while built; nothing is reviewed on write. `planning nodes submit NODE` (planner or admin) reviews every part changed since its last review, once.
- **Two checks, chosen by structure:**
  - **Evidence check** (an element with nothing under it: Solutions, Goals backed only by their own quotes, Context / Assumption / Justification): per sentence, "does this sentence make a claim not fully supported by an included reference?"
  - **Argument check** (a Goal or Strategy with elements under it): "do the elements under it, taken together, support this claim?" Their statements are taken as given (each is reviewed on its own); an added detail none of them states fails; a sentence contradicting one fails.
  - Every content element is also judged for its **GSN type** (a decision presented as Context, a claim presented as a Solution, ... fail with a suggested type).
- **Design decisions** are argued as a Goal with a Strategy and sub-Goals, and every branch bottoms out in a document (`load` + `cite`) or the user's approval: propose to the user, `cite-exchange` the answer, cite it in a Solution under a Goal "The user approved X".
- **Re-review:** an element is re-reviewed when something directly under it changes (same node or the direct parent node), or a Context / Assumption / Justification it is in context of changes. A quote contradicted by a newer one is superseded and everything citing it gets a supersede review.
- **The gate:** no new node can be added while any node of the project is in draft or any review is pending, taken or failed (409 naming them). Elements can still be changed; that's how a failure is fixed: make the claim and its references line up (add or swap references, ask the user, reword, fix the type) or withdraw it, then submit again. Reviews never block marking a node done.
- **Review history:** every element keeps its reviews (verdict, reason, the statement and references judged, why it was opened). See it in `planning argument show --project P` and in `planning brief NODE --role planner` (REVIEW HISTORY block). `planning review list --project P [--status pending|taken|passed|failed|changes_found|overridden|skipped|superseded] [--node N]`; `planning review show REVIEW_ID`.
- **Admin override:** `planning review override REVIEW_ID --note "why"` (admin only): a failed review stops blocking; it stays `failed` in the history with the note, status `overridden`.
- **Switches:** `config/server.json` `content_review.evidence_checks` `{"user_quotes": true, "documents": true}`. Turning one off records the evidence check of Solutions citing only that kind of reference as `skipped` (not gating). The argument check always runs. Restart the server after a change.

## Stopping things

- `planning halt` kills every process this client started (tasks, review loops, reviewer turns) and starts nothing until `planning resume`.
- `planning admin halt [--project P] [--reason ...]` (admin) refuses writes and review hand-outs on the server (reads still work); `admin unhalt [--project P]`; `admin halt-status`.

## Guidance and rules

`planning guidance planner|worker|admin|templates|rules`; `planning guidance-editor` opens the prompt-builder website to edit roles (presets) and rules.

## Tests and live checks

- `uv run --extra test python -m pytest -q tests/planning_system planning_system/prompt_builder/tests planning_system/fastreader/test` (storage tests use throwaway Postgres databases); `uv run --extra test lint-imports`.
- quick-json-reader JS: `node --test planning_system/quick_json_reader/tests/test_quick_json_reader.js planning_system/quick_json_reader/tests/test_stdin_runner.js`.
- Live scripts (each uses a throwaway database and port 8788, so none can run while another server is on 8788): `uv run python -I scripts/live_smoke_test.py`, `scripts/live_review_run.py [--skip-claude]`, `scripts/live_maze_setup.py [--teardown]`.
- **Live runs and new code:** a long-running process keeps the code it started with. After pushing client code during a live maze run, restart the review loop (`uv run python -I scripts/live_maze_setup.py --restart-review-loop`: it stops the loop and starts a new one with the reviewer token kept in the work folder's `tokens/`, appending to `review-loop.log`); after server code, `--restart-server` (the database, tokens, planner session and review loop stay). Mixing old in-memory code with new modules crashed the loop in maze run 2.

More: plan `BUILD-PLAN.md`; every call made during the build `BUILD-DECISIONS-LOG.md`; items for the user `BUILD-ISSUES.md`; where we're going `ROADMAP-to-usable.md`.
