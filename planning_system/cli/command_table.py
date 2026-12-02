"""The `planning` command list (planning/05-spec-cli.md "Commands"), as data: one entry per line, one call each."""
from __future__ import annotations

from .types import (TARGET_API, TARGET_GUIDANCE_EDITOR, TARGET_HELP, TARGET_LOCAL, TARGET_LOGIN, Arg,
                    CommandSpec)

GUIDANCE_ROLES = ("admin", "planner", "worker")

NODE_ID = Arg("node_id", "node_id", "int")
GSN_TYPE_HELP = ("planner / admin: the item's GSN element type: Goal | Strategy | Solution | Context | Assumption | "
                 "Justification (workers write proposals: no type)")
REFS_HELP = "the element's quotes: each [ref:start-end] or the inline reference JSON (a Solution needs one)"
UNDER_HELP = "the element of the same node it hangs under (default: the node's Goal)"
TOKEN_FILE_HELP = "write the token to this file (owner-only) instead of printing it; keep it in your work directory"
# build log #139: one item, never a reference id (items with the same text share one)
ITEM = Arg("item", "item", help="the one item: an element id (G1, Sn2), or a proposal's number; "
                                "`item` in `planning content list`")

KB_ID = Arg("kb", "kb_id", "int", help="the knowledge base id (`planning kb list`)")
PRESET_HELP = ("the preset its worker's rules come from (`planning guidance templates` lists them); \"\" = the "
               "default from its labels")
KB_SUMMARY ="one line, shown in the knowledge base's table of contents"

COMMANDS: tuple[CommandSpec, ...] = (
    # Identity and credentials
    CommandSpec(("admin", "login"), TARGET_LOGIN, arguments=(
        Arg("--password-file", "password_file", help="read the admin password from this file (written by the user) "
                                                     "instead of the popup; for a machine with no display"),
        Arg("--token-file", "token_file", help=TOKEN_FILE_HELP)), authenticated=False),
    CommandSpec(("admin", "logout"), TARGET_API, "end_admin_session"),
    # Server halt (build log #68): writes and review hand-outs refused until un-halted; reads still work
    CommandSpec(("admin", "halt"), TARGET_API, "halt_server", (
        Arg("--project", "project_id", "int", help="halt one project (default: the whole system)"),
        Arg("--reason", "reason", default=""))),
    CommandSpec(("admin", "unhalt"), TARGET_API, "unhalt_server", (
        Arg("--project", "project_id", "int", help="un-halt one project (default: the whole system)"),)),
    CommandSpec(("admin", "halt-status"), TARGET_API, "halt_status"),
    CommandSpec(("me",), TARGET_API, "me"),
    CommandSpec(("credentials", "mint"), TARGET_API, "mint_credential", (
        Arg("--role", "role", required=True), Arg("--project", "project_id", "int", required=True),
        Arg("--scope", "scope_node_id", "int"), Arg("--agent", "agent_id", required=True),
        Arg("--token-file", "token_file", help=TOKEN_FILE_HELP)), mapper="without_token_file", after="save_token"),
    # build log #157: the key goes only to client_credentials (keyring / sealed file); never printed, never a file
    CommandSpec(("credentials", "quote-key"), TARGET_API, "mint_quote_key",
                (Arg("--label", "install_label", required=True),), after="store_quote_key"),
    CommandSpec(("credentials", "revoke"), TARGET_API, "revoke_credential", (Arg("id", "credential_id"),)),
    CommandSpec(("credentials", "rotate"), TARGET_API, "rotate_credential", (Arg("id", "credential_id"),)),
    CommandSpec(("agents", "register"), TARGET_API, "register_agent", (
        Arg("agent_id", "agent_id"), Arg("--host", "host"), Arg("--platform", "platform"), Arg("--model", "model"),
        Arg("--path", "path"), Arg("--system", "system"), Arg("--url", "url")), mapper="drop_unset"),
    # Tree
    CommandSpec(("projects", "create"), TARGET_API, "create_project", (
        Arg("--title", "title", required=True), Arg("--summary", "context_summary", required=True))),
    CommandSpec(("nodes", "create"), TARGET_API, "create_node", (
        Arg("--parent", "parent_id", "int", required=True), Arg("--title", "title", required=True),
        Arg("--level", "level_label", required=True), Arg("--summary", "context_summary", required=True),
        Arg("--goal", "goal_statement", default="",
            help="the node's GSN Goal: the full claim, reviewed when the node is submitted (the title stays brief)"),
        Arg("--labels", "labels", "strs"), Arg("--depends-on", "depends_on", "ints"),
        Arg("--position", "position", "int"))),
    CommandSpec(("nodes", "list"), TARGET_API, "nodes_by_state", (
        Arg("--project", "project_id", "int", required=True), Arg("--state", "state", required=True))),
    CommandSpec(("nodes", "get"), TARGET_API, "get_node", (NODE_ID,)),
    CommandSpec(("nodes", "children"), TARGET_API, "children", (NODE_ID,)),
    CommandSpec(("nodes", "ancestors"), TARGET_API, "ancestors", (NODE_ID,)),
    CommandSpec(("nodes", "ready"), TARGET_API, "ready_children", (NODE_ID,)),
    CommandSpec(("nodes", "update"), TARGET_API, "update_node", (
        NODE_ID, Arg("--title", "title"), Arg("--goal", "goal_statement"), Arg("--summary", "context_summary"),
        Arg("--labels", "labels", "strs"), Arg("--depends-on", "depends_on", "ints"),
        Arg("--preset", "preset", help=PRESET_HELP)), mapper="drop_unset"),
    # build log #171: which preset a session on the node gets, and why
    CommandSpec(("nodes", "preset"), TARGET_API, "preset_choice", (
        NODE_ID, Arg("--role", "role", default="worker", help="worker (default) or dev_manager"))),
    # draft, then submit (build log #124): every draft part of the node goes up for review once
    CommandSpec(("nodes", "submit"), TARGET_API, "submit_node", (NODE_ID,)),
    CommandSpec(("nodes", "move"), TARGET_API, "move_node", (
        NODE_ID, Arg("--parent", "new_parent_id", "int", required=True),
        Arg("--position", "position", "int", required=True))),
    CommandSpec(("nodes", "state"), TARGET_API, "set_state", (NODE_ID, Arg("state", "state"))),
    CommandSpec(("nodes", "context"), TARGET_API, "context", (NODE_ID,)),
    # a session's short start prompt (build log #72)
    CommandSpec(("brief",), TARGET_API, "brief", (
        NODE_ID, Arg("--role", "role", default="worker", help="worker | planner"))),
    # a planner's or admin's item is a GSN element (a draft until `nodes submit`); a worker's is a proposal
    CommandSpec(("content", "add"), TARGET_API, "add_content", (
        NODE_ID, Arg("--text", "text"), Arg("--file", "file"), Arg("--tags", "tags", "strs"),
        Arg("--type", "gsn_type", help=GSN_TYPE_HELP), Arg("--refs", "references", "strs", help=REFS_HELP),
        Arg("--under", "under", help=UNDER_HELP)), mapper="text_or_file"),
    CommandSpec(("content", "replace"), TARGET_API, "replace_content", (
        NODE_ID, ITEM, Arg("--text", "text"), Arg("--file", "file"),
        Arg("--type", "gsn_type", help="a new GSN type for the element"),
        Arg("--refs", "references", "strs", help="replaces the element's quotes"),
        Arg("--under", "under", help=UNDER_HELP)), mapper="text_or_file"),
    # the node's items with author, GSN fields and review (build log #88, #124)
    CommandSpec(("content", "list"), TARGET_API, "content_list", (NODE_ID,)),
    # close an open item; the note is your own item (an element for a planner: give --type) (build log #89)
    CommandSpec(("content", "resolve"), TARGET_API, "resolve_content", (
        NODE_ID, ITEM, Arg("--note", "note", required=True),
        Arg("--tags", "tags", "strs", default=[], help="free labels (the code never reads them)"),
        Arg("--type", "gsn_type", help="the note's GSN type (planner / admin)"),
        Arg("--refs", "references", "strs", help=REFS_HELP))),
    CommandSpec(("content", "withdraw"), TARGET_API, "withdraw_content", (
        NODE_ID, ITEM, Arg("--note", "note", required=True),
        Arg("--tags", "tags", "strs", default=[]),
        Arg("--type", "gsn_type", help="the note's GSN type (planner / admin)"),
        Arg("--refs", "references", "strs", help=REFS_HELP))),
    # the project's argument, modelled on GSN (GSN Community Standard v3, SCSC ACWG, CC BY 4.0; build log #124)
    CommandSpec(("argument", "show"), TARGET_API, "argument_show",
                (Arg("--project", "project_id", "int", required=True),)),
    CommandSpec(("argument", "link"), TARGET_API, "argument_link", (
        Arg("--project", "project_id", "int", required=True), Arg("source", "source"), Arg("target", "target"),
        Arg("--as", "relationship", required=True, help="SupportedBy | InContextOf | Challenges"))),
    CommandSpec(("argument", "unlink"), TARGET_API, "argument_unlink", (
        Arg("--project", "project_id", "int", required=True), Arg("source", "source"), Arg("target", "target"),
        Arg("--as", "relationship", required=True, help="SupportedBy | InContextOf | Challenges"))),
    CommandSpec(("supplementary", "create"), TARGET_API, "create_supplementary_task", (
        Arg("--kind", "kind", required=True), Arg("--title", "title", required=True),
        Arg("--summary", "context_summary", required=True), Arg("--goal", "goal_statement", default=""),
        Arg("--challenges", "challenges",
            help="only when the escalation disputes an element: its id (records a GSN Challenge)")),
        mapper="own_task"),
    # Tasks (planner)
    CommandSpec(("task", "assign"), TARGET_API, "assign", (
        NODE_ID, Arg("--agent", "agent_id", required=True),
        Arg("--branch", "branch", help="default: the task's own branch task/<node id>-<title slug> (build log #91)"),
        Arg("--token-file", "token_file", help="write the worker token to this file (owner-only) instead of "
                                               "printing it; keep it in your work directory (build log #148)")),
        mapper="without_token_file", after="save_worker_token"),
    CommandSpec(("task", "start"), TARGET_LOCAL, "start_task", (
        NODE_ID, Arg("--agent", "agent_id", required=True), Arg("--token", "token"),
        Arg("--token-file", "token_file", help="read the worker token from this file (instead of --token)"),
        Arg("--dir", "working_directory", required=True), Arg("--role", "role"), Arg("--model", "model"),
        Arg("--allow-tools", "allowed_tools", "strs"),
        Arg("--gap-check-wait", "gap_check_wait_seconds", "float", default=600.0,
            help="a worker starts only once the gap check of its task passed (a reviewer judges whether the work can "
                 "be done from the task node alone); seconds to wait for its decision"),
        Arg("--resume-max-age-hours", "resume_max_age_hours", "float", default=24.0,
            help="a worker whose escalation was answered resumes its earlier session when it is no older than this; "
                 "otherwise it starts fresh with its earlier commits and the answer")),
        mapper="task_start_request"),
    CommandSpec(("task", "stop"), TARGET_LOCAL, "stop_task", (Arg("agent_id", "agent_id"),), authenticated=False),
    CommandSpec(("task", "list"), TARGET_LOCAL, "running_tasks", authenticated=False),
    CommandSpec(("wait",), TARGET_LOCAL, "wait_node", (
        Arg("--project", "project_id", "int", required=True), Arg("--node", "node_id", "int", required=True),
        Arg("--timeout", "timeout_seconds", "float", default=540.0,
            help="seconds; returns early once the node's worker has exited and its reviews are decided"))),
    # Halt (build log #68): this client kills everything it started and starts nothing until `planning resume`
    CommandSpec(("halt",), TARGET_LOCAL, "halt", authenticated=False),
    CommandSpec(("resume",), TARGET_LOCAL, "resume", authenticated=False),
    CommandSpec(("review", "ask"), TARGET_LOCAL, "ask_reviewer", (
        Arg("question", "question"), Arg("--context", "context_paths", "strs")), authenticated=False),
    # Content reviews (05-spec-citation-enforcement-and-review.md "CLI"); serve runs under the review task's token
    CommandSpec(("review", "serve"), TARGET_LOCAL, "serve_reviews", (
        Arg("--project", "project_id", "int", required=True),
        Arg("--profile", "profile", help="reviewer profile name (default: local)"),
        Arg("--backend", "backend", help="overrides the profile: local_llm | claude_code"), Arg("--model", "model"),
        Arg("--granularity", "granularity", help="overrides the profile: per_sentence | bulk | both (compare mode: "
                                                 "each method in its own conversation; fails if either fails; "
                                                 "for gathering data only, never a normal mode) "
                                                 "(default per_sentence for local_llm, else bulk)"),
        Arg("--poll-seconds", "poll_seconds", "float", default=5.0), Arg("--once", "once", "flag"))),
    CommandSpec(("review", "list"), TARGET_API, "list_reviews", (
        Arg("--project", "project_id", "int", required=True),
        Arg("--status", "status", help="pending | taken | passed | failed | changes_found (quote checks) | overridden | "
                                     "skipped | superseded"),
        Arg("--node", "node_id", "int"))),
    CommandSpec(("review", "show"), TARGET_API, "get_review", (Arg("review_id", "review_id"),)),
    # admin only (build log #142): a failed review stops gating; the note stays in the element's review history
    CommandSpec(("review", "override"), TARGET_API, "override_review", (
        Arg("review_id", "review_id"),
        Arg("--note", "note", required=True, help="why the failed review is overridden (kept in its history)"))),
    # the client's review log (build log #70): every turn, raw answer, timing and verdict of each review
    CommandSpec(("review", "log"), TARGET_LOCAL, "review_log", (
        Arg("--review", "review_id", help="only this review's records"),
        Arg("--last", "last", "int", default=20)), authenticated=False),
    # Reader
    CommandSpec(("load",), TARGET_API, "reader_load", (
        Arg("source", "source", "strs"), Arg("--search", "search_terms"), Arg("--strategy", "strategy"),
        Arg("--line-start", "line_start", "int"), Arg("--line-count", "line_count", "int")), mapper="load_source"),
    CommandSpec(("toc",), TARGET_API, "reader_toc", (Arg("id", "reader_id"),)),
    CommandSpec(("get",), TARGET_API, "reader_get", (
        Arg("id", "reader_id"), Arg("--section", "section"), Arg("--line-start", "line_start", "int"),
        Arg("--line-count", "line_count", "int")), mapper="drop_unset"),
    CommandSpec(("search",), TARGET_API, "reader_search", (Arg("terms", "terms"), Arg("--ids", "ids", "strs"))),
    CommandSpec(("json",), TARGET_API, "reader_json", (Arg("id", "reader_id"), Arg("flags", "flags", "remainder"))),
    CommandSpec(("lines",), TARGET_API, "reader_lines", (
        Arg("id", "reader_id"), Arg("start", "start", "int"), Arg("end", "end", "int"))),
    CommandSpec(("cite",), TARGET_API, "reader_cite", (
        Arg("id", "reader_id"), Arg("start", "start_line", "int"), Arg("end", "end_line", "int"))),
    CommandSpec(("cite-exchange",), TARGET_LOCAL, "cite_exchange", (Arg("local_id", "local_exchange_id"),),
                authenticated=False),
    # System-captured evidence (build log #153): the local client runs git / the command / reads the agent's session
    # log and stores a copy with the quote key; prints {reference_id, citation, provenance}. Cite the lines that back
    # the claim: `[ref:a-b]` within the printed citation's range.
    CommandSpec(("evidence", "commit"), TARGET_LOCAL, "evidence_commit", (
        Arg("--rev", "rev", default="HEAD", help="the commit (default HEAD)"),
        Arg("--repo", "repo", default=".", help="the repository folder (default: here)"))),
    CommandSpec(("evidence", "file"), TARGET_LOCAL, "evidence_file", (
        Arg("path", "path"), Arg("--rev", "rev", default="HEAD", help="the commit to copy it from (default HEAD)"),
        Arg("--lines", "lines", help="A-B: only those lines (default: the whole file)"),
        Arg("--repo", "repo", default=".", help="the repository folder (default: here)"))),
    CommandSpec(("evidence", "run"), TARGET_LOCAL, "evidence_run", (
        Arg("--dir", "cwd", default=".", help="where to run it (default: here)"),
        Arg("command", "argv", "remainder", help="after --: the command and its arguments (a pipeline: sh -c '...')")),
        mapper="command_argv"),
    CommandSpec(("evidence", "messages"), TARGET_LOCAL, "evidence_messages", (
        Arg("agent_id", "agent_id"), Arg("--last", "last", "int", default=5))),
    CommandSpec(("evidence", "agent-text"), TARGET_LOCAL, "evidence_agent_text", (
        Arg("agent_id", "agent_id"),
        Arg("number", "number", "int", help="the message's number in `planning evidence messages`"))),
    CommandSpec(("help",), TARGET_HELP, arguments=(Arg("command", "command", "strs"),), authenticated=False),
    # References
    CommandSpec(("references", "get"), TARGET_API, "get_reference", (Arg("id", "reference_id"),)),
    CommandSpec(("references", "lines"), TARGET_API, "reference_lines", (
        Arg("id", "reference_id"), Arg("--start", "start", "int"), Arg("--end", "end", "int"))),
    CommandSpec(("references", "render"), TARGET_API, "render_citation", (Arg("citation", "citation"),)),
    # Search first + document supersede (build log #100)
    CommandSpec(("references", "search"), TARGET_API, "search_references", (
        Arg("query", "query"), Arg("--limit", "limit", "int", default=10))),
    CommandSpec(("references", "supersede"), TARGET_API, "supersede_reference", (
        Arg("old", "old_reference_id"), Arg("new", "new_reference_id"),
        Arg("--project", "project_id", "int", required=True))),
    # Knowledge bases (roadmap step 12): separate from projects, exposed to them by the admin; a nested wiki read by
    # table of contents and drill down; workers propose, the project's planner (or the admin) merges
    CommandSpec(("kb", "create"), TARGET_API, "create_knowledge_base", (
        Arg("--title", "title", required=True), Arg("--summary", "summary", required=True))),
    CommandSpec(("kb", "list"), TARGET_API, "list_knowledge_bases"),
    CommandSpec(("kb", "expose"), TARGET_API, "set_knowledge_base_exposure", (
        KB_ID, Arg("--project", "project_id", "int", required=True)), fixed={"exposed": True}),
    CommandSpec(("kb", "unexpose"), TARGET_API, "set_knowledge_base_exposure", (
        KB_ID, Arg("--project", "project_id", "int", required=True)), fixed={"exposed": False}),
    # Which KBs workers see (roadmap step 13): the project's planner (or the admin) sets the worker defaults and a
    # node's whitelist; a worker sees its node's whitelist, else the defaults
    CommandSpec(("kb", "default"), TARGET_API, "set_knowledge_base_worker_default", (
        KB_ID, Arg("--project", "project_id", "int", required=True)), fixed={"on": True},
        help="the project's workers see this KB by default (the project's planner or the admin)"),
    CommandSpec(("kb", "undefault"), TARGET_API, "set_knowledge_base_worker_default", (
        KB_ID, Arg("--project", "project_id", "int", required=True)), fixed={"on": False},
        help="the project's workers no longer see this KB by default"),
    CommandSpec(("kb", "whitelist"), TARGET_API, "set_node_knowledge_base_whitelist", (
        NODE_ID, Arg("--kbs", "kb_ids", "ints", required=True,
                     help="the only KBs workers on this node see (defaults or not); replaces the node's whitelist")),
        help="set a node's KB whitelist (the project's planner or the admin)"),
    CommandSpec(("kb", "unwhitelist"), TARGET_API, "set_node_knowledge_base_whitelist", (NODE_ID,),
                fixed={"kb_ids": []}, help="remove a node's KB whitelist: its workers see the project defaults"),
    CommandSpec(("kb", "node"), TARGET_API, "node_knowledge_base_whitelist", (NODE_ID,),
                help="a node's KB whitelist and the KBs a worker on it sees"),
    CommandSpec(("kb", "toc"), TARGET_API, "knowledge_base_toc", (KB_ID,)),
    CommandSpec(("kb", "read"), TARGET_API, "knowledge_base_page", (KB_ID, Arg("page", "page_id", "int"))),
    CommandSpec(("kb", "search"), TARGET_API, "search_knowledge_base", (KB_ID, Arg("terms", "terms"))),
    CommandSpec(("kb", "write"), TARGET_API, "write_knowledge_base_page", (
        KB_ID, Arg("--title", "title", required=True), Arg("--summary", "summary", required=True, help=KB_SUMMARY),
        Arg("--text", "text"), Arg("--file", "file"), Arg("--parent", "parent_id", "int", help="the page it goes under"),
        Arg("--page", "page_id", "int", help="write a new version of this page")), mapper="text_or_file"),
    CommandSpec(("kb", "propose"), TARGET_API, "propose_knowledge_base_entry", (
        KB_ID, Arg("--node", "node_id", "int", required=True, help="your own task node"),
        Arg("--title", "title", required=True), Arg("--summary", "summary", required=True, help=KB_SUMMARY),
        Arg("--text", "text"), Arg("--file", "file"), Arg("--page", "page_id", "int", help="the page it replaces")),
        mapper="text_or_file"),
    CommandSpec(("kb", "proposals"), TARGET_API, "knowledge_base_proposals", (
        Arg("--project", "project_id", "int", required=True),)),
    CommandSpec(("kb", "merge"), TARGET_API, "merge_knowledge_base_proposal", (
        NODE_ID, ITEM, Arg("--parent", "parent_id", "int", help="the page it goes under"),
        Arg("--page", "page_id", "int", help="replace this page (default: the page the proposal names, else new)"),
        Arg("--title", "title"), Arg("--summary", "summary")), mapper="drop_unset"),
    CommandSpec(("kb", "reject"), TARGET_API, "reject_knowledge_base_proposal", (
        NODE_ID, ITEM, Arg("--note", "note", required=True, help="why it is not merged"))),
    # Guidance (one subcommand per role, so the cli never branches on a role)
    *(CommandSpec(("guidance", role), TARGET_API, "guidance", (
        Arg("--node", "node_id", "int", help="compose from this node's preset (build log #171)"),),
        fixed={"role": role}) for role in GUIDANCE_ROLES),
    CommandSpec(("guidance", "templates"), TARGET_API, "guidance_templates"),
    CommandSpec(("guidance", "rules"), TARGET_API, "guidance_rules"),
    CommandSpec(("guidance-editor",), TARGET_GUIDANCE_EDITOR, authenticated=False),
    # Local client setup
    CommandSpec(("client", "install-hooks"), TARGET_LOCAL, "install_hooks", (
        Arg("--settings", "settings_path", help="the Claude Code settings file to add the hooks to, e.g. a project's "
                                                "<folder>/.claude/settings.json (default: ~/.claude/settings.json)"),),
                authenticated=False),
    CommandSpec(("client", "exchanges"), TARGET_LOCAL, "list_exchanges", (Arg("--last", "last", "int", default=20),),
                authenticated=False),
)
