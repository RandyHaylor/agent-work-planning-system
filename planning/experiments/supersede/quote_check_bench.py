"""Bench of the all-quotes check (QuoteCheck) on true and false contradiction pairs (build log #164). The probe
pair is the live probe of 2026-12-01 (/tmp/wc-live-1201): the technology answer was judged to replace the
"no constraints" answer. Runs the real QuoteCheck as it is now ("after": list call, then a fresh confirmation call per
flag) or as before #164 ("before": the list call alone).
Usage (repo root): uv run python -I planning/experiments/supersede/quote_check_bench.py {gemma|haiku|haiku-cc}
{before|after} RUNS"""
from __future__ import annotations

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(HERE.parent / "node_validation"))

import run as shared  # noqa: E402  (node_validation sessions: GemmaSession, HaikuSession)
from planning_system.local_client.review_mode import ReviewPacket  # noqa: E402
from planning_system.local_client.review_mode import quote_check  # noqa: E402
from planning_system.local_client.review_mode.review_conversation import ReviewConversation  # noqa: E402

TECH = ("Technology: the machine here has Python 3.10.12 and pytest 9.0.3. Shall wc.py target Python 3.10+ using only "
        "the standard library (argparse/sys for the CLI), with pytest as the only test dependency?",
        "Yes, Python 3.10+, stdlib only, pytest (Recommended): No third-party runtime dependencies; pytest is the only "
        "dev dependency; tests run with python3 -m pytest.")
PROBE_EARLIER = [     # word for word as the live check showed them (reviewer-thinking.log, rev-39c1fe42)
    ("", "Let's plan and build a tiny project: a Python command-line word counter. wc.py FILE prints the file's line "
         "count, word count and character count, like Unix wc. Tests in pytest. Keep it small: one module is fine. "
         "Ask me what you need, then take it level by level through to a built, merged, tested task."),
    ("What is this word counter for, and who will use it? This goes on node 1 as the purpose and audience.",
     "Demo of the planning process: A small exercise to run the planner/worker pipeline end to end; the user is the "
     "only user of wc.py."),
    ("What stage of work is this? It sets how much polish, error handling and documentation the definition of done "
     "asks for.",
     "Prototype (Recommended): Working, tested code with basic error handling; no packaging, no CI, no docs beyond a "
     "short README."),
    ("Scope of the command line: Unix wc also takes options (-l, -w, -c, -m), several files with a total line, and "
     "standard input when no file is given. Is wc.py limited to exactly one FILE argument with none of those?",
     "Exactly one FILE, nothing else (Recommended): No options, no multiple files, no standard input. Out of scope: "
     "-l/-w/-c/-m, totals, stdin, '-' as a file name."),
    ("Constraints: is there any deadline, budget limit, or system this must work with that I should record? Also, is "
     "there anything else the project depends on that I have not asked about?",
     "None (Recommended): No deadline, no budget limit, nothing else it must work with."),
]
# name: (new (pre, text), earlier [(pre, text)], labels expected to be flagged)
CASES = {
    "probe-tech-vs-no-constraints": (TECH, PROBE_EARLIER, set()),
    "true-ttl-value": (("Is 72 hours still right?", "No, make it 24 hours."),
                       [("How long should entries live?", "72 hours.")], {"U1"}),
    "true-database-switch": (("Anything to change on storage?", "Use SQLite instead of Postgres."),
                             [("Which database?", "Postgres.")], {"U1"}),
    "true-deadline-appears": (("Any update on timing?", "It must ship by Friday."),
                              PROBE_EARLIER[4:], {"U1"}),
    "false-format-detail": (("Separator between the counts?", "Single spaces, no padding."),
                            [("Output format?", "One line per file: lines, words, chars, then the file name.")], set()),
    "false-different-question": (("Test framework?", "pytest."),
                                 [("What stage of work is this?", "Prototype: no packaging, no CI.")], set()),
}


class HaikuAsReviewMode:
    """Haiku the way review mode's claude_code backend runs it: Claude Code's own system prompt and tools (no
    --tools "" or --setting-sources), one fresh session per conversation, primed with the reviewer priming prompt
    and then resumed for the check, as the live reviewer was."""

    def __init__(self):
        from planning_system.local_client.review_worker.types import REVIEWER_PRIMING_PROMPT
        self._id = str(shared.uuid.uuid4())
        self._claude(REVIEWER_PRIMING_PROMPT, ["--session-id", self._id])

    def say(self, text, max_tokens=None):
        return self._claude(text, ["--resume", self._id])

    @staticmethod
    def _claude(text, session):
        out = shared.subprocess.run(["claude", "-p", "--model", "haiku", "--output-format", "json", *session],
                                    input=text, capture_output=True, text=True, timeout=300, cwd=shared.CHILD_CWD)
        data = json.loads(out.stdout)
        if isinstance(data, list):
            data = next((e for e in reversed(data) if isinstance(e, dict) and e.get("type") == "result"), {})
        return data.get("result", "")


SESSIONS = {"gemma": shared.GemmaSession, "haiku": shared.HaikuSession, "haiku-cc": HaikuAsReviewMode}


class Conversation(ReviewConversation):
    def __init__(self, backend):
        self._backend = backend
        self._session = SESSIONS[backend]()

    def say(self, text, max_tokens=None):
        return self._session.say(text, max_tokens or 600)

    def fresh(self):
        return Conversation(self._backend)


def quote(i, pre, text):
    """The new statement is said last (build log #168: the confirmation shows the two in said order)."""
    said = "2026-12-01T18:00:00+00:00" if i == "new" else f"2026-12-01T17:00:{i:02d}+00:00"
    return {"citation": {"reference_id": f"ref-{i}", "start_line": 2, "end_line": 2}, "origin": "user_exchange",
            "quoted_text": text, "pre_text": pre, "said_at": said}


def packet(case):
    (new_pre, new_text), earlier, _ = CASES[case]
    return ReviewPacket.from_json({
        "review_id": "rev-bench", "kind": "quote_check", "node_title": "", "node_context_summary": "",
        "claim_tag": "", "claim_text": "", "against_reference_id": "ref-new",
        "subject": quote("new", new_pre, new_text),
        "citations": [quote(n, pre, text) for n, (pre, text) in enumerate(earlier, start=1)]})


def trial(backend, case):
    expected = {f"ref-{label[1:]}" for label in CASES[case][2]}
    try:
        verdict = quote_check.QuoteCheck().run(packet(case), Conversation(backend))
    except Exception as error:      # noqa: BLE001 (a bench records failures)
        return case, "error", str(error)[:200]
    return case, "ok" if set(verdict.findings) == expected else "wrong", verdict.reason[:200]


def main():
    backend, variant, runs = sys.argv[1], sys.argv[2], int(sys.argv[3])
    if variant == "before":         # the list call alone, as before #164
        quote_check.QuoteCheck._confirmed = staticmethod(lambda *args: True)
    only = sys.argv[4] if len(sys.argv) > 4 else ""        # optional: only the cases whose name starts with this
    jobs = [case for case in CASES if case.startswith(only) for _ in range(runs)]
    with ThreadPoolExecutor(2 if backend == "gemma" else 4) as pool:
        results = list(pool.map(lambda case: trial(backend, case), jobs))
    out = HERE / f"quote_check_bench_{backend}_{variant}{'_' + only if only else ''}.jsonl"
    out.write_text("".join(json.dumps(dict(zip(("case", "result", "reason"), r))) + "\n" for r in results))
    tally = Counter((case, result) for case, result, _ in results)
    for case in (case for case in CASES if case.startswith(only)):
        errors = tally[(case, "error")]
        print(f"{backend} {variant} {case}: {tally[(case, 'ok')]}/{runs} right" + (f", {errors} errors" if errors else ""))


if __name__ == "__main__":
    main()
