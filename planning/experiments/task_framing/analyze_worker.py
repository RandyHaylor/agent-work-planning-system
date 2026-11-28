"""Per worker variant: outcome counts, turn-ins, and each run's planning calls and final reply."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
rows = [json.loads(line) for line in (HERE / "results_worker.jsonl").read_text().splitlines()]
groups = defaultdict(list)
for row in rows:
    if only is None or row["variant"] in only:
        groups[row["variant"]].append(row)
for variant, rs in groups.items():
    print(f"\n## {variant}: {dict(Counter(r['outcome'] for r in rs))}, turned in {sum(r['turned_in'] for r in rs)}/{len(rs)}")
    for r in rs:
        print(f"- run {r['run']} {r['outcome']} files={r['files'][:4]} calls={dict(Counter(r['planning_calls']))}")
        print("    " + r["final"].replace("\n", " ")[:420])
