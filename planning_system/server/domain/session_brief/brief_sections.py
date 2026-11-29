"""brief_sections (private): the text blocks both briefs share. Plain text, one fact per line, kept short."""
from __future__ import annotations

QUOTE_CHARS = 240
SUMMARY_CHARS = 300

GSN_MODEL = ("Our model is GSN, Goal Structuring Notation (GSN Community Standard v3, SCSC Assurance Case Working "
             "Group, CC BY 4.0, https://scsc.uk/gsn). Each node has an assurance case of GSN elements: Goal (a claim), "
             "Strategy (how a goal is broken into sub-goals), Solution (a reference to the evidence), Context, "
             "Assumption, Justification; linked SupportedBy (goal -> sub-goal, strategy or solution; strategy -> "
             "goal) or InContextOf (goal or strategy -> context, assumption or justification). A goal or strategy "
             "not yet argued is marked undeveloped. Any element can carry references (quotes), stored inline in "
             "the case.")
REVIEWED = ("Every element and item a planner or admin writes is reviewed as soon as it is written: for each sentence, "
            "\"does this sentence make a claim not fully supported by an included user or document reference\" (an "
            "element's included references are its own references and those of the Solutions under it). For a case element the "
            "reviewer also judges whether it is the right GSN type. No tag or label changes that.")
EVIDENCE = ("Evidence: `planning load <url-or-file>` -> reader id (for source code, test output or any file you "
            "cite line by line, add `--strategy text_passthrough` so every line is kept; the default turns HTML "
            "into its visible text); `planning search`/`planning lines` to find the lines; "
            "`planning cite <reader-id> <start> <end>` -> a [ref:start-end] citation to paste into --text.")
FAILED_REVIEW = ("A failed review means the claim and its references don't line up. Neither side is assumed right: the "
                 "references may be wrong or not enough, the wording may be wrong, or both. Work out which, then make "
                 "them match: add, swap or remove references, ask the user for a quote (`ASK USER:`), and/or update "
                 "the wording.")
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
        lines.append(f"- {item.text.strip()}")
        lines += [f'    quote {q.citation}: "{one_line(q.text, QUOTE_CHARS)}"' for q in item.quotes]
    return lines


def level_position(level_label: str, level_names) -> str:
    """' You are on level N.' when the node's level label names one of the planning levels, else ''."""
    wanted = level_label.strip().lower()
    for number, name in enumerate(level_names, 1):
        if name.strip().lower() == wanted:
            return f" You are on level {number}."
    return ""


def quote_lines(quotes) -> list[str]:
    if not quotes:
        return ["- (none cited yet)"]
    return [f'- {q.citation}: "{one_line(q.text, QUOTE_CHARS)}"' for q in quotes]
