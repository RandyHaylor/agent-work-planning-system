# Spec: references + reader

APPROVED by the user, 2026-11-23, in Slack: "approve references + reader (draft 2)". Decisions and the user's words are in `05-module-specs.md` ("Phase 2: references", "Reader direction change"). Answers folded in: Node is a requirement; the DuckDuckGo scraper stays and agents are encouraged to use it, and a reference can only be registered by pulling the URL up through the reader (prompting and tooling must say so); the two tools are copied in as our own independent modules (not "vendored"), loosely coupled, evolved as the app needs.

## 1. Copied-in reader modules (kept mostly intact)

```
fastReader/                 our copy of ai-agent-fastReader (source repo and commit noted once)
                            scanners, toc, get, search, slicing (load --line), help menus (--help-examples,
                            --help-use-cases), its 108 tests: all kept
quick_json_reader/          our copy of quick-json-reader (JavaScript, run with Node), with its 25 tests and SKILL.md
```

**Only these change (adaptations):**

| fastReader part | Today | Adapted to |
|---|---|---|
| `cache.py` (save/load text + manifest under `~/.fastReader`) | files keyed by 8-char hash | an adapter onto the server's **temp cache store**, per agent, full SHA-256 |
| `load` of a file or URL | reads local path; `web.py` fetch | takes text produced by **document_extraction** (fixes the HTML, encoding, PDF problems); Word via a new docx strategy |
| `web.py search` (DuckDuckGo) | writes `/tmp` file | result loaded into the agent's temp cache like any document |
| `/tmp` output paths, global dirs | shared | per-agent, in the store |
| quick-json-reader pass-through | exec of a sibling binary | called on cached JSON text; results reported with line ranges of the stored text so they can be cited |
| (new) cite | n/a | `cite(cache_id, start_line, end_line)` moves the item into references |

Everything else (scanner logic, TOC options, get, search options, slicing, help text, tests) is untouched.

## 2. How agents use it

The server exposes the reader's commands as read commands over HTTPS. The thin CLI passes them through, so agents keep fastReader's command shape and help menus:

```
load <url | uploaded file | web-search terms> [--strategy NAME] [--search ...] [--line START COUNT]
                                                   -> cache id(s) + TOC + the extraction strategy used
                                                   (agent picks the strategy, or the fallback order picks; output says which)
toc <cache id> [same options as today]
get <cache id> --section N ...
search <terms> --manifests <ids...> [--exact --all --case-sensitive]
json <cache id> [quick-json-reader flags]
cite <cache id> <start line> <end line>                                            -> reference id
```

Local files (Word, PDF, ...): the CLI or local client uploads the bytes, because the server can't see the agent's disk.

## 3. Stores and types

```
temp_cache store        per agent; visible to that agent + admin; wiped freely; TTL purge
references store        permanent; Reference = one fixed item: id, origin, text, sha256, metadata, owner, superseded_by
Citation                reference id + start line + end line
```

`cite` keeps the item's ID when it moves it, so anything holding the ID still works. Identical content (same hash) reuses the stored copy. Loading a URL always fetches live.

## 4. ReferenceLibrary (permanent references only)

```
get(ref_id, follow_superseded=True)      read_lines(ref_id, start, end)
store_user_exchange(...)                 store_proposal_response(...)
store_node_text(text, node_id, replaces=None)
render(citation)                         supersede(old_id, new_id)
```

Reading the cache (load, toc, get, search, json) belongs to the copied-in reader (fastReader), not here. You can also load a stored reference into the reader to browse it with toc/search.

## 5. System-captured evidence and provenance (roadmap step 11, build log #153)

Requirements, in the user's words (2026-12-01, `ROADMAP-to-usable.md` step 11):
- "We use system captured evidence as a requirement but allow quoting agent text in a node as an optional inclusion that is encouraged over paraphrasing."
- The evidence set: commits, files at a commit, command output, an agent's own text recorded word for word and marked as a statement. "when something is cited it's added as a citation to the citation system not just trusted that repo or agent comment will always be there": citing stores a copy, not a pointer.
- "Code citations have timestamps and commits. ... A quote about work in a commit stands as a fact though time. Doesn't require any automatic updates": no staleness handling.
- Provenance uses `origin`, `owner`, `metadata`; "New origin per kind"; metadata filled consistently per origin; the reviewer sees one line built from those fields.
- Agent text: "Only 'agent said X'".

Origins and their metadata (every key always present, values are strings; AGENT INTERPRETATION: the key names and values):

| origin | text (the stored copy) | metadata | owner |
|---|---|---|---|
| `commit` | `git show --stat --patch` of the commit | sha, branch, message (subject line), changed_files (comma list), author_agent (git author name), time (commit time, ISO) | the capturing agent |
| `repo_file` | the file's lines as committed (`git show REV:PATH`) | repo (top-level folder name), commit, path, lines ("a-b" or "all"), blob_hash | the capturing agent |
| `command_run` | combined stdout+stderr ("(no output)" when empty) | command, cwd, commit ("" outside a repo), dirty ("true"/"false"), exit_code, output_sha256, run_by, started_at, ended_at | run_by |
| `agent_text` | one message of the agent, word for word | agent_id, role, node_id, time (capture time), verbatim ("true") | the agent who said it |

- Only the local client stores these: `POST /references/captured` takes the quote key (as `user-exchange`), so an agent token can't write one, and the client fills text and metadata itself (runs git, runs the command, reads the session log). Each capture is a new reference: identical text is NOT deduplicated, since the same output at another commit is other evidence. The response is `{reference_id, citation (all lines), provenance}`.
- `provenance_line(reference)` (`references/provenance`) builds the one line for every origin, including the older ones (`user_exchange`, `proposal_response`, `node`, `document`, `knowledge_base`). Every citation in a review packet carries it; the reviewer sees it under the reference header.
- Reviewer rule, sent when a packet cites `agent_text`: such a reference backs only a sentence that the agent said it, never what it says.

Self-citation (user 2026-12-01: "An agent can't quote its own authored node only other except an admin override"; asked whether captured evidence the agent itself triggered is citable by it: "Yes, captured evidence OK"):
- Every write that stores citations (an element's `--refs`, a proposal's inline citations, the note that closes an item; add and replace alike) is refused with 422 when the writer cites text it authored itself: a `node` reference held by a content item (a status note is an item too) whose author is the writer, or an `agent_text` reference whose `agent_id` is the writer. The message names each such reference and why, together with any other citation problem.
- `commit`, `repo_file` and `command_run` references are citable by the agent that captured them; every other origin is unaffected.
- Admin override: an admin's writes are exempt (AGENT INTERPRETATION: the admin acts for the user, so "except an admin override" is the admin writing that content, not a separate flag).
- Who wrote a `node` text: `ProjectTree.text_authors(reference_id)` (authors of every item holding it). `CitationEnforcement.check_content(text, citer)`; `citer` None means an admin write.

CLI (local client): `planning evidence commit [--rev REV] [--repo DIR]`, `planning evidence file PATH [--rev REV] [--lines A-B] [--repo DIR]`, `planning evidence run [--dir DIR] -- COMMAND ...`, `planning evidence messages AGENT [--last N]`, `planning evidence agent-text AGENT NUMBER`.

## Answered (user)

1. quick-json-reader stays JavaScript; Node is a server requirement.
2. The DuckDuckGo scraper stays as is and agents are encouraged to use it.
3. Plain copies we own and modify directly; no upstream updates expected.
