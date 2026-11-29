"""Node screen rounds per node. The node packet has no node id, so a node is keyed by its title statement
('1. [title] ...'); a renamed node splits into two keys (noted in the evaluation).

Per node: screens taken, failed, passed, 409 (superseded while the model worked), time from first to last screen,
and the last outcome. Also gaps between consecutive node screens (how fast reopenings follow each other), and how
many statements a failed screen named that were on note / open_items lines (by design not guesses: open items; and
instructions inside planner notes).
"""
import collections
import re
import statistics
from datetime import datetime

from review_stats import outcomes, records

TITLE = re.compile(r"^1\. \[title\] (.*)$", re.M)
STATEMENT = re.compile(r"^\d+\. \[", re.M)


def main():
    out = outcomes()
    nodes = collections.defaultdict(list)
    for r in records():
        if r["kind"] != "node":
            continue
        sent = r["runs"][0]["turns"][0]["sent"] if r["runs"] and r["runs"][0]["turns"] else ""
        m = TITLE.search(sent)
        r["_statements"] = len(STATEMENT.findall(sent))
        r["_chars"] = len(sent)
        nodes[m.group(1).strip() if m else "?"].append(r)
    print(f"{'screens':>7} {'fail':>4} {'pass':>4} {'409':>3} {'span min':>8} {'stmts':>5} last  title")
    rows = []
    for title, rs in nodes.items():
        ts = [datetime.fromisoformat(r["logged_at"]) for r in rs]
        fail = sum(1 for r in rs if r["verdict"] and not r["verdict"]["passed"])
        ok = sum(1 for r in rs if r["verdict"] and r["verdict"]["passed"])
        c409 = sum(1 for r in rs if "verdict 409" in out.get(r["review_id"], []))
        last = "P" if rs[-1]["verdict"] and rs[-1]["verdict"]["passed"] else "F"
        rows.append((len(rs), fail, ok, c409, round((max(ts) - min(ts)).total_seconds() / 60), rs[-1]["_statements"],
                     last, title[:70]))
    for row in sorted(rows, reverse=True):
        print(f"{row[0]:7d} {row[1]:4d} {row[2]:4d} {row[3]:3d} {row[4]:8d} {row[5]:5d} {row[6]:>4}  {row[7]}")
    print("nodes", len(rows), "screens", sum(r[0] for r in rows), "median screens/node",
          statistics.median(r[0] for r in rows))
    all_node = sorted((r for rs in nodes.values() for r in rs), key=lambda r: r["logged_at"])
    print("prompt size chars: median", statistics.median(r["_chars"] for r in all_node), "max",
          max(r["_chars"] for r in all_node))


if __name__ == "__main__":
    main()
