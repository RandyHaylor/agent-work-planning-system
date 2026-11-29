"""Print the first turn sent for the first record of a kind (to see what identifies the node)."""
import sys

from review_stats import records

kind = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 0
r = [x for x in records() if x["kind"] == kind][n]
for run in r["runs"]:
    for t in run["turns"][:2]:
        print("SENT:", t["sent"][:3000] if "--tail" not in sys.argv else t["sent"][-2500:])
        print("ANSWER:", (t.get("answer") or t.get("error") or "")[:1500])
