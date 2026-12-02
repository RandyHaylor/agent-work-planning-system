"""brief_sections (private): the text blocks both briefs share. Plain text, one fact per line, kept short."""
from __future__ import annotations

QUOTE_CHARS = 240
SUMMARY_CHARS = 300

GSN_MODEL = ("Our model is GSN, Goal Structuring Notation (GSN Community Standard v3, SCSC Assurance Case Working "
             "Group, CC BY 4.0, https://scsc.uk/gsn). The node tree is one GSN argument: every node is a Goal (N<id>; "
             "its brief title plus a goal statement, the full claim), each child node's Goal supports its parent's "
             "(SupportedBy), and a node's content items are GSN elements: Goal (a claim), Strategy (how a goal is "
             "broken into sub-goals), Solution (a reference to the evidence), Context, Assumption, Justification. "
             "Goal / Strategy / Solution hang under the node's Goal by SupportedBy, the rest by InContextOf. A Goal "
             "or Strategy with nothing under it yet is undeveloped (a state, never a task); an abandoned node is "
             "Defeated. Any element can carry references (quotes), stored inline on it.")
REVIEWED = ("A node's parts (its goal statement and its elements) are drafts while you build it. "
            "`planning nodes submit <node>` puts every draft part up for review once, by one of two checks, chosen "
            "by the structure: an element with Goals, Strategies or Solutions under it gets the ARGUMENT check (for "
            "each sentence: do the elements under it, taken together, support it? Their statements are taken as "
            "given, since each is reviewed on its own; a Strategy is looked through to what is under it; a sentence "
            "that contradicts one of them fails); an element with nothing under it gets the EVIDENCE check (for "
            "each sentence: \"does this sentence make a claim not fully supported by an included user or document "
            "reference\"). The reviewer also judges whether each element is the right GSN type. No tag or label "
            "changes that. A node in draft blocks new nodes just like a failed review.")
DESIGN = ("Design decisions: don't restate requirements; argue the design. Put the decision as a Goal and the "
          "reasons under it (a Strategy and sub-Goals). A high-level Goal is backed by the Goals and Strategy under "
          "it; every branch bottoms out in evidence: a document (`planning load` + `planning cite`, e.g. the "
          "library's docs) or the user's approval. To get approval, propose the design to the user in one clear "
          "question; their answer is captured: `planning cite-exchange <local-id>` gives the citation, and a "
          "Solution citing it backs a Goal such as \"The user approved X\". A short \"yes\" backs exactly what "
          "you proposed, nothing more.")
PACING = ("Pace: don't stop for a go-ahead after each level; keep going. When you have questions for the user or need "
          "their approval, keep doing everything you can that doesn't need those answers or approvals yet. Stop only "
          "when nothing more can be done without them, then ask all the gathered questions and approvals together.")
TASK_LEVELS = ("Levels 6 and 7 are tasks for workers. Level 6 (test scaffold): per module, a task node whose worker "
               "commits the module's hollow code (its public interface and data shapes as real types, every body "
               "not implemented yet) and its tests to the project's repo; the tests fail until the module is built. "
               "Level 7 (build): per module, a task node with `--depends-on` its level-6 task, whose worker makes "
               "those tests pass. Each task node carries, as cited elements, the interface with every data shape "
               "(field names and types, return values, errors), the file paths of the module, its tests and what it "
               "imports, and the command that runs the tests.")
ESCALATIONS = ("A worker's escalation (`planning supplementary create`) arrives as a draft node with no goal "
               "statement, and any draft blocks new nodes. Handle it as soon as you see it, which is part of your "
               "job as planner: answer it (give it a goal with `planning nodes update <node> --goal \"...\"`, record "
               "the answer as elements, submit it), or, when it no longer applies, abandon it: `planning nodes "
               "update <node> --summary \"Abandoned: <why>\"`, then `planning nodes state <node> abandoned`.")
WORK_DIRECTORY = ("WORK DIRECTORY: the folder this session started in (`pwd`). The project's repo goes in "
                  "<work dir>/repo (workers get `--dir <work dir>/repo`); worker tokens go in <work dir>/tokens/: "
                  "`planning task assign <node> --agent <id> --token-file <work dir>/tokens/<id>.token`, then "
                  "`planning task start ... --token-file` with the same file. Never print a token, never read one "
                  "out, and never write one anywhere else.")
EVIDENCE = ("Evidence: `planning load <url-or-file>` -> reader id (for source code, test output or any file you "
            "cite line by line, add `--strategy text_passthrough` so every line is kept; the default turns HTML "
            "into its visible text); `planning search`/`planning lines` to find the lines; "
            "`planning cite <reader-id> <start> <end>` -> a [ref:start-end] citation (an element's --refs; inline in a "
            "worker's --text).")
# Roadmap step 11 (build log #153). User: "We use system captured evidence as a requirement but allow quoting agent
# text in a node as an optional inclusion that is encouraged over paraphrasing"; agent text: "Only 'agent said X'".
WORK_EVIDENCE = ("Evidence of our own work is captured by the system, never typed or pasted: `planning evidence run "
                 "[--dir <repo>] -- <command>` runs any command (tests, build) and stores its output with the exit "
                 "code and commit; `planning evidence commit [--rev <sha>] [--repo <repo>]` stores a commit; "
                 "`planning evidence file <path> [--rev <sha>] [--lines A-B] [--repo <repo>]` stores a file's lines "
                 "as committed (commit first). Each prints a citation [ref:1-N]: cite the lines that back the claim. "
                 "The reviewer sees where each reference came from. An agent's own words: quote them rather than "
                 "paraphrase (`planning evidence messages <agent>`, then `planning evidence agent-text <agent> "
                 "<number>`), but they back only that the agent said it (\"Worker W said the tests pass\"); the "
                 "thing itself needs a command run, commit or file. You can't cite text you wrote yourself (your own "
                 "node content or agent text; the write is refused): cite another agent's, or what you captured. "
                 "In GSN a Solution names the evidence item and the result is the Goal above it: Goal \"Maze logic "
                 "passes its 18 tests at 56207c2.\" <- Solution \"Captured run of `node --test maze.test.js` at "
                 "56207c2.\" (citing the run); never a Solution worded as the result (\"The run shows 18 of 18 "
                 "passing.\"), which fails the type check.")
FAILED_REVIEW = ("A failed review means the claim and its references don't line up. Neither side is assumed right: the "
                 "references may be wrong or not enough, the wording may be wrong, or both. Work out which, then make "
                 "them match: add, swap or remove references, ask the user for a quote, and/or update the wording.")
USER_QUOTES = ("User quotes: `planning client exchanges` lists what the user said; "
               "`planning cite-exchange <local-id>` stores one and prints its citation, e.g. [ref-...:3-3], covering "
               "exactly the user's words: paste it as is (don't change the line numbers).")


def one_line(text: str, limit: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit - 3].rstrip() + "..."


def node_label(node) -> str:
    return f'{node.level_label} {node.id} "{node.title}"'


def ancestor_lines(ancestors) -> list[str]:
    if not ancestors:
        return ["- (none: this is the project)"]
    return [f"- {node_label(a)}: {one_line(a.summary, SUMMARY_CHARS)}" for a in ancestors]


def content_lines(content) -> list[str]:
    if not content:
        return ["- (no content yet)"]
    lines = []
    for item in content:
        lines.append(f"- [{item.element}] {item.text.strip()}" if item.element else f"- {item.text.strip()}")
        lines += [f'    quote {q.citation}: "{one_line(q.text, QUOTE_CHARS)}"' for q in item.quotes]
    return lines


def level_position(level_label: str, level_names) -> str:
    """' You are on level N.' when the node's level label names one of the planning levels, else ''."""
    wanted = level_label.strip().lower()
    for number, name in enumerate(level_names, 1):
        if name.strip().lower() == wanted:
            return f" You are on level {number}."
    return ""


def knowledge_base_lines(knowledge_bases, node_id: int, planner: bool, project_id: int = 0) -> list[str]:
    """The knowledge bases the reader may use, named only (roadmap step 12: a table of contents to drill into, never
    dumped into context). A worker: [] when it sees none. A planner: always the duty of choosing what workers see
    (roadmap step 13)."""
    if planner:
        return [KB_DUTY.format(project=project_id, node=node_id), *_kb_section(knowledge_bases, node_id, planner)]
    return _kb_section(knowledge_bases, node_id, planner)


KB_DUTY = ("WHICH KNOWLEDGE BASES WORKERS SEE is your responsibility: set the project's worker defaults (`planning kb "
           "default <kb> --project {project}`, `planning kb undefault <kb> --project {project}`), and where a task "
           "needs other ones, a whitelist on its node: its workers then see only the KBs listed, defaults or not "
           "(`planning kb whitelist <node> --kbs <kb> <kb>`, `planning kb unwhitelist <node>`, `planning kb node "
           "<node>` shows what a worker there sees). `planning kb list` lists every KB.")


def _kb_section(knowledge_bases, node_id: int, planner: bool) -> list[str]:
    if not knowledge_bases:
        return [""] if planner else []
    write = ("merge the workers' proposals (`planning kb proposals --project <id>`, then `planning kb merge <node> "
             "<item>` or `planning kb reject <node> <item> --note ...`) or write a page yourself (`planning kb write "
             "<kb> --title ... --summary \"<one line>\" --text ...`)" if planner else
             f"propose it: `planning kb propose <kb> --node {node_id} --title ... --summary \"<one line>\" --text ...` "
             "(add `--page <page>` to replace a page)")
    heading = "KNOWLEDGE BASES of this project" if planner else "KNOWLEDGE BASES you can use"
    return [heading + " (notes kept across tasks; read only what you need): "
            "`planning kb toc <kb>` lists its pages (title and one-line summary), `planning kb read <kb> <page>` "
            "reads one, `planning kb search <kb> \"terms\"` searches them; a page's reference id works with "
            "`planning lines` and `planning cite`. Durable information worth keeping for later work: " + write + ".",
            *(f'- KB {kb.id} "{kb.title}": {one_line(kb.summary, SUMMARY_CHARS)}'
              + "".join(f" [{mark}]" for mark in kb.marks) for kb in knowledge_bases),
            ""]


def quote_lines(quotes) -> list[str]:
    if not quotes:
        return ["- (none cited yet)"]
    return [f'- {q.citation}: "{one_line(q.text, QUOTE_CHARS)}"' for q in quotes]


def review_history_lines(parts) -> list[str]:
    """Each part of the node and its reviews, oldest first (build log #138); failures in capitals."""
    if not parts:
        return ["- (no parts yet)"]
    lines = []
    for part in parts:
        if not part.reviews:
            lines.append(f"- {part.element}: never submitted")
            continue
        lines.append(f"- {part.element}:")
        for number, review in enumerate(part.reviews, 1):
            verdict = "FAILED" if review.verdict == "failed" else review.verdict
            if review.override_note:
                verdict += f", OVERRIDDEN ({one_line(review.override_note, SUMMARY_CHARS)})"
            if review.superseded and review.verdict != "superseded":
                verdict += " (superseded)"
            refs = f"refs {', '.join(review.references)}" if review.references else "no refs"
            reason = f": {one_line(review.reason, SUMMARY_CHARS)}" if review.reason.strip() else ""
            kind = f"{review.kind}: {review.because}" if review.because else review.kind
            lines.append(f'    #{number} {verdict} [{kind}] "{one_line(review.statement, SUMMARY_CHARS)}" '
                         f"{refs}{reason}")
    return lines
