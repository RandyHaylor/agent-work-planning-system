# Running the planning system: cold start

For an agent (or person) who has never seen this repo. Follow it top to bottom: setup, credentials, capture hooks, a reviewer loop, then your first project. Every command here was run against a throwaway database and server on 2026-12-01 (build log #146; again for #151, except a worker's `task start`).

Run everything from the repo root unless a step says otherwise. Two hard rules:
- **Never start a `claude -p` / Claude Code session with the repo as its working directory** (a Stop hook in this repo auto-resumes sessions there). Run planners, workers and review loops from a folder outside the repo; call the CLI as `uv run --project <repo> planning ...` or through a wrapper script.
- **Never start or stop the local model server** (llama.cpp on 127.0.0.1:8898). It is shared and has one slot.

## 1. Setup (once)

1. **Postgres:** `docker compose up -d --wait` (container on 127.0.0.1:5433).
2. **Install:** `uv sync --extra test`. Node is also needed (quick-json-reader).
3. **`.env`** (repo root, gitignored) holds `PLANNER_DB_PASSWORD` and `PLANNING_DSN=postgresql+psycopg://planner:<password>@127.0.0.1:5433/planning_system`.
4. **Database:** `uv run planning-server bootstrap` creates the database named in `PLANNING_DSN` if missing, runs the migrations and sets the admin password (prompted; or `PLANNING_ADMIN_PASSWORD` for a non-interactive run). Change it later with `uv run planning-server set-admin-password`. The admin password belongs to the user: an agent never types or reads it.
5. **Server:** `uv run planning-server run` serves HTTPS on `https://127.0.0.1:8788` with the self-signed certificate `certs/server.crt` (made on first run). It records its pid in `run/server-<port>.pid` while it runs.

Prototype: there is no data to keep. To start clean: `uv run planning-server teardown` (stops the server this config started, then drops the database named in `PLANNING_DSN`), then `bootstrap` again.

**A second server beside a running one** (for a test): copy `config/` to a folder of your own, change `server.http_api.port` in its `server.json`, and give it its own database by setting `PLANNING_DSN` to another database name for every `planning-server` command of that server (e.g. `PLANNING_DSN=postgresql+psycopg://planner:<password>@127.0.0.1:5433/planning_system_test2 uv run planning-server --config <folder> bootstrap`, then the same with `run`). The environment wins over `.env`, so the first server keeps its own database. Run from the repo root (`certs/` and `run/` are found relative to it). Every client then uses that port in `PLANNING_URL`. Stop it and drop its database with the same `PLANNING_DSN` and `uv run planning-server --config <folder> teardown`; the first server is untouched (each server's pid file is named by its port).

## 2. The client and credentials

The CLI is `uv run planning ...` (prints JSON; `--text` before the command for readable output; `planning <command> [<sub>] --help` for its options). Every client needs:

```
PLANNING_URL=https://127.0.0.1:8788
PLANNING_CA_CERT=<repo>/certs/server.crt
PLANNING_TOKEN=<token>
PLANNING_CLIENT_HOME=<folder>      # optional; default ~/.planning-client (captured prompts, review log, halt marker)
```

Every command that returns a token takes `--token-file F`: the token is written to F (owner-only, 0600) and never printed. Keep token files in `<work dir>/tokens/` and read them with `PLANNING_TOKEN="$(cat F)"`.

- **Admin session:** `planning admin login` opens a password popup for the user; it prints the session token. The agent gets the token, never the password. With no display: the user writes the password to a file of their own (owner-only) and runs `planning admin login --password-file <file> --token-file <work dir>/tokens/admin.token` (one attempt; a wrong password fails). `planning admin logout` ends it. `planning me` shows who a token is.
- **Project and planner:** `planning projects create --title T --summary S` (admin) returns the project node (its id is the project id). `planning credentials mint --role planner --project P --agent planner-1 --token-file <work dir>/tokens/planner-1.token` (admin). `credentials revoke|rotate ID`. Roles: `admin`, `planner`, `worker`; a worker token comes from `task assign` (below).
- **Quote (capture) key (your words as quotes, captured evidence):** `planning credentials quote-key --label <this machine>` (admin) mints the key and keeps it for this client home; it is never printed and never written as a plain file (build log #157). Where it goes: the OS keyring when Python `keyring` finds a usable one (Linux: GNOME Keyring / KWallet over D-Bus; service `planning-system-capture`, account `quote-key:<client home>`); otherwise an encrypted file `capture-key.sealed` in the client home, whose key comes from `PLANNING_CAPTURE_SECRET` (a value you choose and set in the client's environment, for this command and for every session that captures). With neither, the command refuses. Agents never need to know about it; a session that can't reach it gets "evidence capture is not set up on this machine; tell the operator".

### Isolating agents is your responsibility (recommended)

Agents run as whatever OS user you start them as. This system does not sandbox them: isolating agents is the responsibility of whoever runs it, not a feature it provides, and it works with any of the usual ways. Recommended: the harness's own sandbox (Claude Code's sandbox), a container, or a separate OS user for agents, so a session can't reach the client home, the keyring session, `PLANNING_CAPTURE_SECRET`, `.env` or the database. What the system does on its own (build log #156-#158): agents' prompts name only their own commands; the capture key sits in the keyring or a sealed file, never a plain file; the capture routes take only the client's signed request. That raises the bar for a same-user agent; it does not stop a determined one. The admin agent's session injections suggest isolation to the user when it sets agents up (#159).

## 3. Capture hooks (the user's words become quotes)

`planning client install-hooks [--settings FILE]` adds two hooks to a Claude Code settings file (default the user settings `~/.claude/settings.json`; for one project's folder `--settings <folder>/.claude/settings.json`; backed up first): UserPromptSubmit (every prompt) and PostToolUse on AskUserQuestion (the user's answers). Start a NEW Claude Code session so they load. Each prompt is captured to the client home with the text before it (the question it answers). An AskUserQuestion answer is stored as the whole question, then the chosen option as `label: description` (one line per chosen option; an "Other" answer as typed). Claude Code's background-command notices are not captured.

- `planning client exchanges [--last N]` lists captured exchanges with their local ids.
- `planning cite-exchange LOCAL_ID` syncs one to the server and prints its citation, e.g. `[ref-<id>:5-5]`. The stored text is the agent's text before the user's input (any number of lines, none for a first prompt), then the user's words, so the user's words start at line 1 only when nothing came before; the printed citation always covers exactly the user's words. Cite it as printed in an element's `--refs`; never write the line numbers yourself.

The hooks need the client home to hold a quote key (step 2), and the session's environment needs `PLANNING_URL` / `PLANNING_CA_CERT` / `PLANNING_CLIENT_HOME` (and `PLANNING_CAPTURE_SECRET` when the key is in the sealed file) for `cite-exchange`.

### Evidence of our own work (commits, files, command output, an agent's words)

The local client captures these itself and stores each as a copy in the references, with the same quote key (build log #153). The command needs the agent's own `PLANNING_TOKEN` too (it names who captured it). Each prints `{reference_id, citation, provenance}`; the citation covers every line (`[ref-<id>:1-N]`), so cite the lines that back the claim.

- `planning evidence run [--dir REPO] -- COMMAND ARGS...` runs any command (no shell; a pipeline is `-- sh -c '...'`), prints its output and exit code, and stores the output with the command, folder, commit, whether there were uncommitted changes, exit code, output hash, who ran it and start/end time. A failing run is stored too.
- `planning evidence commit [--rev SHA] [--repo REPO]` stores `git show --stat --patch` with the sha, branch, subject, changed files, git author and time.
- `planning evidence file PATH [--rev SHA] [--lines A-B] [--repo REPO]` stores the file's lines as committed at that commit (never the working copy; commit first), with the blob hash.
- `planning evidence messages AGENT [--last N]` lists the numbered text messages of a worker this client started (from its session log); `planning evidence agent-text AGENT NUMBER` stores one word for word. It backs only "agent W said X", never X itself: the reviewer is told so.
- An agent can't cite text it wrote itself: node content it authored, or agent text it said (422 naming the reference). What it captured itself (run, commit, file) is fine; the admin's writes are exempt (build log #154).
- Word it the GSN way: the Solution names the evidence item, the result is the Goal above it. Goal "Maze logic passes its 18 tests at 56207c2." <- Solution "Captured run of `node --test maze.test.js` at 56207c2." (build log #155).

The reviewer sees one `PROVENANCE:` line under every reference, built from its origin, owner and metadata (for user quotes and documents too). Nothing is updated when code changes later: a citation names its commit and time.

## 4. The reviewer loop

Every element is reviewed by a reviewer model. The review task is made once per project, right after the project and the planner credential exist (step 2) and before the planner session starts, by whoever holds the planner token (the person setting up, with `PLANNING_TOKEN="$(cat <work dir>/tokens/planner-1.token)"`). Nothing gets reviewed until a loop serves it:

```
planning nodes create --parent P --title "citation review" --level build --summary "Standing task: review cited claims." --labels review
planning task assign <review node> --agent reviewer-1 --branch main --token-file <work dir>/tokens/reviewer-1.token
planning nodes state <review node> in_progress
PLANNING_TOKEN="$(cat <work dir>/tokens/reviewer-1.token)" planning review serve --project P [--profile local|local-bulk|haiku|haiku-per-sentence] [--poll-seconds 5] [--once]
```

Run the loop from a folder outside the repo (and outside the planner's work directory).

**Several reviewers at once.** Start the same `review serve` command more than once (same token, same project) to review in parallel. Each take hands out a different pending review (the server locks it: `SELECT ... FOR UPDATE SKIP LOCKED`), each loop decides only the review it holds, and a loop that dies leaves its review to come back after the lease. Parallel loops help with the `haiku` profiles; the local gemma (127.0.0.1:8898) has one slot, so local loops would only queue behind each other. Profiles are in `config/reviewer_profiles.json`: `local` (default) = the local llama.cpp gemma at 127.0.0.1:8898, asked per sentence as chains of yes/no questions; `haiku` = headless `claude -p --model haiku` in bulk (billed). `--granularity both` runs both methods for data gathering only. `planning review log [--review ID] [--last N]` shows every turn the client sent and the answers (the log keeps whole records; a day file moves aside at 10 MB, and past 200 MB the oldest files go). Each Haiku review runs in a fresh `claude -p` session. A review left `taken` by a crashed loop goes back to the queue at the first take after `content_review.lease_minutes` (default 10, `config/server.json`). A reviewer that keeps failing releases each review and waits longer each time (up to 5 minutes) before taking again. Review tasks (label `review`) are never gated, never drafts, never part of the argument, and nobody writes elements onto them.

## 5. Your first project (the GSN workflow)

The whole project is one GSN argument (Goal Structuring Notation; see "The model" below). As the planner (planner token):

1. **The project's Goal:** `planning nodes update P --goal "the full claim of what we're doing"`. It's a draft until submitted.
2. **Ask the user, cite the answer.** The user's words are the evidence. Ask (AskUserQuestion is captured too), then `planning client exchanges`, `planning cite-exchange LOCAL_ID` -> the citation of the user's words, e.g. `[ref-x:5-5]` (use it as printed).
3. **Hang elements under the node's Goal:** `planning content add P --type Solution --text "The user's answer on X." --refs "[ref-x:5-5]"` (prints its id, e.g. Sn1); `planning content add P --type Goal --text "The claim" --refs "[ref-x:5-5]"` (G1), or `--under G1` to hang a Solution under G1 (`--under` reaches only elements of the same node; to back an element of another node, `planning argument link --project P <that element> <this one> --as SupportedBy`). Documents: `planning load <url|file>` (prints each loaded item with its `cache_id`) -> `toc ID` / `get ID --section N` / `lines ID START END` -> `planning cite ID START END` -> a citation to use the same way.
4. **Submit:** `planning nodes submit P` puts every changed part up for review once. Watch with `planning review list --project P` and `planning argument show --project P`.
5. **Fix failures** (below), submit again, until nothing is pending or failed. Then add the next level's node: `planning nodes create --parent P --title T --goal "..." --level LABEL --summary S`.
6. **Levels:** 1 What we're doing, 2 Definition of done, 3 High-level plan, 4 Walkthroughs (each one node, a straight chain), 5 Module specs (branching starts here), 6 Test scaffold (per module a task whose worker commits the hollow module and its tests to the project's repo), 7 Build (per module a task that depends on its level-6 task and makes those tests pass; a worker sees only its own task node, so each task node carries the interface with every data shape, the file paths and the test command). `planning guidance planner` is the full planner guidance; `planning brief NODE --role planner` is a session's short start prompt (also shows the node's review history).
7. **Workers:** `planning task assign NODE --agent A [--branch B] --token-file <work dir>/tokens/A.token` writes the worker token to that file (owner-only) and prints its path, never the token (without `--token-file` it prints the token) (default branch `task/<node id>-<slug>`; the worker commits there, the planner merges). `planning task start NODE --agent A --token-file <work dir>/tokens/A.token --dir <work dir>/repo [--role worker|planner] [--model M]` starts a headless Claude Code session (billed; the project's repo outside this repo). A worker never works in `repo/` itself: when `--dir` is a git repository, its session runs in its own worktree `<work dir>/worktrees/task-<node>` on the task's branch (made on first start, reused on a restart), with `TMPDIR` set to `<work dir>/scratch/task-<node>`, and its start prompt says to write only in those two folders. **Gap check (roadmap step 12):** before a worker starts, a reviewer (the project's `review serve` loop, so it must be running) judges whether the work can be done from the task node alone, using the worker's own brief (`planning brief NODE --role worker`), and lists what's missing (the local profile asks five yes/no questions; Haiku answers in one go). `task start` waits up to `--gap-check-wait` seconds (default 600) for that decision; with gaps it refuses (exit 1) and lists them. Fill them on the node, then `task start` again: a changed node gets a new check, an unchanged one keeps its verdict. `planning review list --project P --node NODE` shows the check (`gap_check`); the admin can `planning review override REVIEW_ID --note "why"` a failed one. Planner (dev manager) starts are not gap checked. Keep `repo/` on `main` (a branch can be checked out in one place only); you merge the task branches there. `planning wait --project P --node N [--timeout 540]` returns when the worker has exited and its reviews are decided, or after the timeout with `progress` (decided during the wait, pending, taken) and `next` (run it again). A worker writes proposals (`planning content add NODE --text "... [ref:a-b]"`, no type); the planner turns them into elements. `task stop A`, `task list`.
8. **Work directory:** the folder the planner's session starts in. The project's repo goes in `<work dir>/repo`, every token in `<work dir>/tokens/`; tokens are never printed and never written anywhere else.
9. **A worker's escalation** (`supplementary create`) arrives as a draft node with no goal statement, and drafts block new nodes. The planner handles it at once: give it a goal, record the answer, submit it, set it `done`, then `task start` the worker again (roadmap step 12, "Resume, fallback fresh"): it resumes the worker's earlier Claude session (its id is recorded at every start, `task list` shows it) with a message carrying the answer; when that session is still running, its transcript is gone, or it started more than `--resume-max-age-hours` ago (default 24), a fresh session starts instead, its prompt carrying the commits already on the task's branch and the answer. Or, when it no longer applies, `planning nodes update NODE --summary "Abandoned: <why>"` then `planning nodes state NODE abandoned`.

### The planner's Claude Code session

The planner is an ordinary interactive Claude Code session (how the maze tests do it: `scripts/live_maze_setup.py`). In the work directory (outside this repo):

1. **`planning` on PATH:** a wrapper `bin/planning` containing `#!/bin/sh` and `exec uv run --project <repo> planning "$@"` (or `exec <repo>/.venv/bin/planning "$@"`), made executable, and `export PATH=<work dir>/bin:$PATH` before starting `claude`. The session inherits PATH and the env vars.
2. **Env:** `PLANNING_URL`, `PLANNING_CA_CERT`, `PLANNING_CLIENT_HOME`, and `PLANNING_TOKEN="$(cat <work dir>/tokens/planner-1.token)"`.
3. **Hooks and permissions:** `planning client install-hooks --settings <work dir>/.claude/settings.json`, then add to that file `"permissions": {"allow": ["Bash(planning *)", "Bash(git *)", "Read", "Edit", "Write"]}`. That is what the planner needs: the `planning` CLI, git to merge task branches in `repo/`, and reading and writing files in its work directory (`ls`, `cat`, `grep`, `head` and the like are Claude Code's built-in read-only commands and need no rule). The planner guidance tells it to run one command per Bash call with no `cd` (`git -C repo ...`): Claude Code asks about every part of a chained command (`;`, `&&`, `|`, `$(...)`) that no rule allows, and always about `cd` into another directory followed by `git` (code.claude.com/docs/en/permissions, "Compound commands" and "Read-only commands"). Widening the list to cover chains would mean allowing an interpreter such as `python3`, which is broad shell access; don't.
4. **Prompt:** `planning brief P --role planner > prompt.md` then `planning guidance planner >> prompt.md` (the brief tells the planner the guidance is already there).
5. **Start:** `claude --setting-sources project --permission-mode acceptEdits --append-system-prompt "$(cat prompt.md)"`. Don't use auto mode: Claude Code's auto-mode dialogs (a "Teach auto mode" dialog blocked the cold-start planner's pane) appear only in auto mode, and no documented setting turns that dialog off. (`skipAutoPermissionPrompt` only skips the one-time notice when you switch to auto mode yourself, and only from user or managed settings, which `--setting-sources project` doesn't load. Sources: code.claude.com/docs/en/permission-modes.md, settings-reference.md.) Anything outside the allow list asks the user once.
6. **Context:** a long planning run grows the session (the cold-start planner reached about 380k tokens). Between levels, a planner can be restarted fresh with a new `planning brief` (it carries the node, the levels above, the quotes and the review history), or started with `claude --autocompact <tokens>` to compact earlier.

## The model: GSN, and the node tree is the argument

We model planning on **GSN**: the GSN Community Standard Version 3 of the Safety-Critical Systems Club (SCSC) Assurance Case Working Group, free at <https://scsc.uk/gsn> under CC BY 4.0; we use its vocabulary. Spec: `05-spec-gsn-node-tree.md` (design and the user's words: `GSN-as-node-tree.md`). Every node is a **Goal** (`N<node id>`: a brief title plus a reviewed goal statement); each main child's Goal supports its parent's (**SupportedBy**). A node's content items are GSN elements: **Goal** (a claim), **Strategy** (how a goal is broken into sub-goals), **Solution** (a reference to an evidence item: a user quote or a document), **Context**, **Assumption**, **Justification**, hung under the node's Goal by SupportedBy or **InContextOf**. A Goal or Strategy with nothing under it is **undeveloped**; an abandoned node is **Defeated**; an escalation that disputes an element is a **Challenge**. (These glosses are ours, not the standard's wording.)

- `planning content add NODE --type T --text T|--file F [--refs ...] [--under ID] [--tags ...]`; `content replace NODE ITEM --text T [--type ...] [--refs ...] [--under ...]` (author, or admin to repair; changing the type issues a new id, e.g. C1 -> G2, and its history follows); `content list NODE`; `content resolve|withdraw NODE ITEM --note "..." --type Justification [--refs ...]` (a planner's or admin's note is itself a typed element and is reviewed on the next submit like any other: one sentence that names what is closed (not by its id) and gives the reason as the quote states it, with that quote, e.g. `--note "The 15 by 15 size is withdrawn because the user changed the maze to 20 by 20 cells." --refs "[ref-x:5-5]"`; without references it fails and gates; a worker's note takes no `--type`); a closed element leaves the argument and its reviews stop gating. ITEM is an element id (G1, Sn2) or a proposal's number (`item` in `content list`), never a reference id. A write that would leave the argument ill-formed is refused (422) and nothing is stored.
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
- **Switches:** `config/server.json` `content_review.evidence_checks` `{"user_quotes": true, "documents": true}`. Turning one off records the evidence check of Solutions citing only that kind of reference as `skipped` (not gating); captured evidence (commits, files, command runs, agent text) counts as `documents`. The argument check always runs. Restart the server after a change.

## Knowledge bases

Knowledge bases (roadmap step 12) are separate from projects, not a level: notes kept across tasks and projects, written while working. Each is a nested wiki: pages with a title and a one-line summary, their text in the references (origin `knowledge_base`). Agents never get one dumped into their prompt: a brief names only the KBs its reader may use, and agents read the table of contents and drill down.

- **Admin:** `planning kb create --title T --summary S`, `kb expose KB --project P` / `kb unexpose KB --project P`, `kb list`, and write any page.
- **Which KBs workers see** (roadmap step 13; the project's planner's job, or the admin's): the project's worker defaults, `kb default KB --project P` / `kb undefault KB --project P` (any KB). A node can carry its own whitelist, `kb whitelist NODE --kbs KB KB ...` (replaces it) / `kb unwhitelist NODE`: a worker on that node then sees only the listed KBs, defaults or not. Without one, its workers see the defaults. `kb node NODE` shows the node's whitelist and what a worker there sees. Only the worker's own node's whitelist counts (none is inherited). The admin's exposure does not show a KB to workers; it decides which KBs the planner writes and merges into.
- **Read** (admin, any planner, a worker only the KBs its node shows: see above): `kb toc KB` (titles and summaries, nested), `kb read KB PAGE`, `kb search KB "terms"` (the reader's search over its pages; each hit names the page's reference id). A page's reference id works with `lines`, `get`, `toc` and `cite` like any reference, so a planner can cite a page in an element.
- **Write a page** (admin, or the planner of a project the KB is exposed to): `kb write KB --title T --summary "one line" --text ...|--file F [--parent PAGE] [--page PAGE]` (`--page` writes a new version; the old text is superseded).
- **Proposals (the hand-off rule):** a worker proposes durable information, for a KB it sees, on its own node: `kb propose KB --node TASK --title T --summary "one line" --text ... [--page PAGE]` (an ordinary content item tagged `kb_proposal`). The planner lists them (`kb proposals --project P`), then `kb merge NODE ITEM [--parent PAGE] [--page PAGE] [--title ...] [--summary ...]` writes the page and closes the proposal `resolved`, or `kb reject NODE ITEM --note "why"` closes it `withdrawn`. The admin can merge into any KB.

## Stopping things

- `planning halt` kills every process this client started (tasks, review loops, reviewer turns) and starts nothing until `planning resume`.
- **Teardown** (end of a run): `planning halt` (client processes, with that run's `PLANNING_CLIENT_HOME`), then `uv run planning-server [--config <folder>] teardown` with that server's `PLANNING_DSN`: it stops the server that config started (pid file `run/server-<port>.pid`) and drops its database. The work directory (repo, worktrees, tokens) is yours to delete. Never stop the local model server.
- `planning admin halt [--project P] [--reason ...]` (admin) refuses writes and review hand-outs on the server (reads still work); `admin unhalt [--project P]`; `admin halt-status`.

## Guidance and rules

`planning guidance planner|worker|admin|templates|rules`; `planning guidance-editor` opens the prompt-builder website to edit roles (presets) and rules.

**Task presets** (roadmap step 13, build log #171): a worker's (or dev manager's) rules come from its task node's preset, one of the user's prompt-builder presets (`planning guidance templates` lists them with a one-line description each; the planner's guidance ends with the same list).
- Set or clear: `planning nodes update NODE --preset "Tech spike"` / `--preset ""` (planner or admin; an unknown name is refused with the list).
- Show: `planning nodes preset NODE [--role worker|dev_manager]`: the preset, whether the node names it or it is the default, and why.
- Default with none set (`prompt_builder/data/task-preset-defaults.json`): label `tech spike` -> Tech spike, `review` -> Comprehensive code review, `requirement request` -> Research, any other task -> Careful developer; a dev manager -> Dev manager; planner and admin always get Planner.
- The composed rules are the preset's rules plus the role's own system rules (registering references, GSN claims) it lacks; a task preset's sample request text is left out. `planning task start` uses them; `planning guidance worker --node NODE` prints the same text.

## Tests and live checks

- `uv run --extra test python -m pytest -q tests/planning_system planning_system/prompt_builder/tests planning_system/fastreader/test` (storage tests use throwaway Postgres databases); `uv run --extra test lint-imports`.
- quick-json-reader JS: `node --test planning_system/quick_json_reader/tests/test_quick_json_reader.js planning_system/quick_json_reader/tests/test_stdin_runner.js`.
- Live scripts (each uses a throwaway database and port 8788, so none can run while another server is on 8788): `uv run python -I scripts/live_smoke_test.py`, `scripts/live_review_run.py [--skip-claude]`, `scripts/live_maze_setup.py [--teardown]`.
- **Live runs and new code:** a long-running process keeps the code it started with. After pushing client code during a live maze run, restart the review loop (`uv run python -I scripts/live_maze_setup.py --restart-review-loop`: it stops the loop and starts a new one with the reviewer token kept in the work folder's `tokens/`, appending to `review-loop.log`); after server code, `--restart-server` (the database, tokens, planner session and review loop stay). Mixing old in-memory code with new modules crashed the loop in maze run 2.

More: plan `BUILD-PLAN.md`; every call made during the build `BUILD-DECISIONS-LOG.md`; items for the user `BUILD-ISSUES.md`; where we're going `ROADMAP-to-usable.md`.
