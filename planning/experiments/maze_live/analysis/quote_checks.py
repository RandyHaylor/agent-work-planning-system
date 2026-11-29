"""Quote checks: how many earlier quotes each check listed, how many calls (batches of 40) it took, which call
failed to parse and which label the answer named. Explains the 74 UnparseableVerdict errors."""
import collections
import re

from review_stats import outcomes, records

LABEL = re.compile(r"^\[(U\d+)\]", re.M)


def main():
    out = outcomes()
    rows = collections.Counter()
    for r in records():
        if r["kind"] != "quote_check":
            continue
        turns = [t for run in r["runs"] for t in run["turns"]]
        labels = [LABEL.findall(t["sent"]) for t in turns]
        total = sum(len(x) for x in labels)
        named = re.search(r"'quote': '(U\d+)'", r["error"] or "")
        failed_turn = len(turns) if r["error"] else 0
        in_turn = labels[failed_turn - 1] if failed_turn else []
        rows[(total, len(turns), "error" if r["error"] else ("fail" if not r["verdict"]["passed"] else "pass"),
              named.group(1) if named else "", f"turn{failed_turn} labels {in_turn[0]}..{in_turn[-1]}"
              if in_turn else "", out.get(r["review_id"], ["-"])[-1])] += 1
    print("(quotes listed, calls, result, label named in bad answer, labels of the failing call, server outcome): n")
    for k, n in sorted(rows.items()):
        print(k, n)
    attempts = collections.Counter(r["review_id"] for r in records() if r["kind"] == "quote_check" and r["error"])
    print("distinct quote checks with an unparseable attempt", len(attempts), "attempts each",
          collections.Counter(attempts.values()))
    secs = sum(r["total_seconds"] for r in records() if r["kind"] == "quote_check" and r["error"])
    print("reviewer seconds spent on unparseable attempts", round(secs))


if __name__ == "__main__":
    main()
