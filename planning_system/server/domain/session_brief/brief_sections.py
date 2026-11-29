"""brief_sections (private): the text blocks both briefs share. Plain text, one fact per line, kept short."""
from __future__ import annotations

QUOTE_CHARS = 240
SUMMARY_CHARS = 300

CLAIM_TAGS = ("Claim tags (one per item, in --tags): requirement / decision = cite a user quote; plan / technical = cite a "
              "user quote AND a document; documentation = cite documents; note = no citation needed; "
              "open_items = every line starts RESEARCH:, ASK USER: or VERIFY WITH USER: (guesses go here).")
EVIDENCE = ("Evidence: `planning load <url-or-file>` -> reader id (for source code, test output or any file you "
            "cite line by line, add `--strategy text_passthrough` so every line is kept; the default turns HTML "
            "into its visible text); `planning search`/`planning lines` to find the lines; "
            "`planning cite <reader-id> <start> <end>` -> a [ref:start-end] citation to paste into --text.")
FAILED_REVIEW = ("A failed review means the claim's evidence is missing or doesn't match. Fix the evidence, not the "
                 "claim: add the missing citation (load and cite the document, test output or code), or ask the user "
                 "for the quote (`ASK USER:`), then update the item with the citation. Change the claim's wording only "
                 "if the claim itself was wrong. Never delete or weaken a correct claim to pass a review.")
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
        tags = ",".join(item.tags) or "untagged"
        lines.append(f"- [{tags}] {item.text.strip()}")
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
