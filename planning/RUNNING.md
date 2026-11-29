# Running the planning system (local host + Claude Code)

Plan: `BUILD-PLAN.md`. Every call made during the build: `BUILD-DECISIONS-LOG.md`. Items for you: `BUILD-ISSUES.md`.

## One-time setup

1. **Start Postgres** (repo root): `docker compose up -d --wait`
2. **Install**: `uv sync --extra test` (Node is also required, for quick-json-reader)
3. **Create the database**: `uv run planning-server bootstrap` creates the `planning_system` database if missing, runs the migrations and sets the admin password (prompted, or taken from `PLANNING_ADMIN_PASSWORD` for a non-interactive run). The local test password is in `.planning-admin-password.local` (gitignored). Change it with `uv run planning-server set-admin-password`.

`.env` holds `PLANNING_DSN` for the local `planning_system` database (built from `PLANNER_DB_PASSWORD`). Prototype: there is no data to keep; to start clean, drop the database and run `bootstrap` again.

## Run the server

`uv run planning-server run` serves HTTPS on `https://127.0.0.1:8788`, using the self-signed certificate in `certs/server.crt`.

## Use it (CLI: `uv run planning ...`; prints JSON, `--text` for readable output, `planning help [COMMAND]`)

Environment for any client: `PLANNING_URL=https://127.0.0.1:8788`, `PLANNING_CA_CERT=<repo>/certs/server.crt`, `PLANNING_TOKEN=<token>`.

- **Admin:** `planning admin login` opens a popup; you type the password; it prints a session token (the agent gets the token, never the password). `planning admin logout` ends it. `planning credentials mint --role R --project P --agent A [--scope NODE]`, `credentials revoke|rotate ID`; `planning me`; `planning agents register ID [--host ...]`.
- **Server halt:** `planning admin halt [--project P] [--reason ...]` refuses writes and review hand-outs (reads still work); `admin unhalt [--project P]`; `admin halt-status`.
- **Projects and tree:** `planning projects create --title T --summary S`; `planning nodes create --parent ID --title T --level LABEL --summary S [--labels ...] [--depends-on ...] [--position N]`; `nodes get|children|ancestors|ready|context NODE`; `nodes update NODE [--title ...] [--summary ...] [--labels ...] [--depends-on ...]`; `nodes move NODE --parent P --position N`; `nodes state NODE STATE`; `nodes list --project P --state S`.
- **Session brief:** `planning brief NODE [--role worker|planner]` prints a session's short start prompt.
- **Assurance case (GSN):** `planning case show NODE` (every element with its review); `planning case add NODE --type Goal|Strategy|Solution|Context|Assumption|Justification --statement S [--id G1] [--refs "[ref:a-b]" ...] [--supports G1] [--in-context-of G1] [--undeveloped]`; `case update NODE ID [--statement ...] [--refs ...] [--undeveloped true|false] [--defeated true|false]`; `case remove NODE ID`; `case link|unlink NODE SOURCE TARGET --as SupportedBy|InContextOf|Challenges`. Editing is for the project's planner or admin. Quotes are the elements' references (any element may carry them; a Solution needs one; a statement holds no citations), stored inline in the case JSON as `{"source": "urn:planning:reference:<id>", "selector": {"type": "FragmentSelector", "conformsTo": "http://tools.ietf.org/rfc/rfc5147", "value": "line=<start-1>,<end>"}}`; `--refs` takes that JSON or the shorthand `[id:start-end]`. `case show` returns each reference with its quote loaded (`label`, `current`, `quote`).
- **Content:** `planning content add NODE --text T|--file F [--tags LABEL ...]` (tags are free labels the code never reads); `content replace NODE REF --text T|--file F` (only the item's author, or admin to repair); `content list NODE` (each item's id, text, tags, author, status and latest review); `content resolve NODE REF --note "..."` and `content withdraw NODE REF --note "..." [--tags ...]` close an open item (author, a planner or admin; the note is stored as your own content item, cited like any content). `planning open-items --project P` lists every open item's lines that start `RESEARCH:`, `ASK USER:` or `VERIFY WITH USER:`.
- **Tasks:** `planning task assign NODE --agent AGENT [--branch B]` returns the worker token; without `--branch` the task gets its own branch `task/<node id>-<title slug>` (the worker commits there and doesn't merge; the planner merges). `planning task start NODE --agent AGENT --token TOKEN --dir WORKDIR [--role worker|planner] [--model M] [--allow-tools ...]` starts a headless Claude Code session; `task stop AGENT`, `task list`. `planning wait --project P --node N [--timeout 540]` returns once the node's worker has exited and its reviews are decided (or on timeout).
- **Client halt:** `planning halt` kills every process this client started and starts nothing until `planning resume`.
- **Workers:** `planning supplementary create --kind tech_spike|requirement_request --title T --summary S` (placed before the worker's own task).
- **Reader (fastReader shape):** `planning load <url | file ...> [--strategy NAME]` or `planning load --search "terms"`; `toc ID`, `get ID --section N`, `search TERMS --ids ID ...`, `json ID [flags]`, `lines ID START END`, `cite ID START END` (moves the item into permanent references).
- **References:** `planning references get|lines|render ...`; `planning references search QUERY [--limit N]` (search stored references before loading or asking); `planning references supersede OLD NEW --project P` marks a newer document copy as superseding the old one (planner or admin).
- **Your words as quotes:** `planning credentials quote-key --label <this machine>` (stores the key locally), then `planning client install-hooks` (adds the Claude Code UserPromptSubmit + AskUserQuestion hooks; backs up settings first). Prompts are captured to the local cache (`~/.planning-client`); `planning client exchanges` lists them; `planning cite-exchange LOCAL_ID` syncs one to the server as a reference.
- **Guidance:** `planning guidance planner|worker|admin|templates|rules`; `planning guidance-editor` opens the prompt-builder website to edit roles (presets) and rules.

## Our model: GSN assurance cases

We model planning arguments on **GSN, Goal Structuring Notation**: the GSN Community Standard Version 3 of the Safety-Critical Systems Club (SCSC) Assurance Case Working Group [GSN_SWG], free at <https://scsc.uk/gsn> under CC BY 4.0, and we use its vocabulary. Spec: `05-spec-assurance-case.md`. Each node has an assurance case of GSN elements: **Goal** (a claim), **Strategy** (how a goal is broken into sub-goals), **Solution** (a reference to an evidence item; here a quote of the user or a document), **Context**, **Assumption**, **Justification**, joined by **SupportedBy** and **InContextOf**; a goal or strategy not yet argued is **undeveloped**; counter-arguments use **Challenges** and the **Defeated** decorator. (These one-line glosses are ours, not the standard's wording.)

Three layers: the standalone GSN core `assurance_case/` (structure only: no AI or verdicts; every element can carry references in one inline JSON form, a W3C Web Annotation SpecificResource, read through a ReferenceProvider the host injects; liftable into its own repo), our quote provider `planning_system/server/domain/case_quotes/` (reading a case loads its quotes), the verification wrapper `planning_system/server/domain/case_verification/` (puts each element up for review), and the planning integration (one case per node, `planning case ...`).

## Citations and automatic review

- Citations are `[reference-id:start-end]`. A write is refused (422) only for a bad citation (malformed, unknown, superseded, out of range) or, in a case, a broken GSN rule. No label or tag decides what evidence a claim needs: the reviewer judges that.
- **Reviews go by author.** Every content item and case element written by a planner or admin is reviewed as soon as it is written; a worker's turn-in is not (the planner evaluates it). The reviewer asks of each sentence: "does this sentence make a claim not fully supported by an included user or document reference". A case element's included references are its own references and those of the Solutions under it (through SupportedBy, never through a defeated element); the reviewer also judges whether the element is the right GSN type.
- **The gate is on adding nodes.** No new node (or supplementary task) can be added to a project until every earlier planning item and case element there has passed review (409 naming the reviews). Content can still be added to existing nodes; that is how a failed review gets fixed: make the claim and its references line up (add, swap or remove references, ask the user, and/or update the wording), or withdraw the item. Reviews never block marking a node done. Review tasks (label `review`) are never gated.
- **Supersede, never replace.** A newly cited user quote gets the all-quotes check; an earlier quote it contradicts is superseded at once. A newer document copy is marked with `planning references supersede`. Either way the old reference stays as history (reads lead to the newer one), and every reviewed item citing it gets a supersede review against the newer one (a case element citing it is reviewed again, reading the newer one), which gates new nodes like any review.
- **Running a reviewer:** the planner creates a task labelled `review`, assigns it and sets it `in_progress`; then with that worker token run `planning review serve --project ID [--profile NAME] [--backend local_llm|claude_code] [--model M] [--granularity per_sentence|bulk] [--once]`. Profiles are in `config/reviewer_profiles.json` (default `local`: the local llama.cpp gemma4 at 127.0.0.1:8898, shared, one slot; never start/stop it; `haiku`: headless `claude -p`, billed). `--granularity both` runs both methods for data gathering only.
- `planning review list --project ID [--status pending|taken|passed|failed|superseded] [--node N]`, `planning review show REVIEW_ID`, `planning review log [--review ID] [--last N]` (the client's record of every review turn), `planning review ask QUESTION [--context PATH ...]`.
- Live check: `uv run python -I scripts/live_review_run.py [--skip-claude]` (throwaway database, real HTTPS server and CLI).

## Tests

`uv run --extra test python -m pytest -q tests/planning_system planning_system/prompt_builder/tests planning_system/fastreader/test` (storage tests use throwaway Postgres databases); `uv run --extra test lint-imports`. quick-json-reader JS: `node --test planning_system/quick_json_reader/tests/test_quick_json_reader.js planning_system/quick_json_reader/tests/test_stdin_runner.js`.

Live smoke test: `uv run python -I scripts/live_smoke_test.py` (stop any server on 8788 first). It bootstraps a throwaway `planning_system_smoke` database, starts the real HTTPS server, drives the real CLI, and drops the database.
