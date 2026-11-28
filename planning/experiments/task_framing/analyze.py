"""Per variant: BUILT / PLANNED / NEITHER counts, planning calls used, and the start of each final reply."""
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = [json.loads(line) for line in (HERE / "results.jsonl").read_text().splitlines()]
by_variant = defaultdict(list)
for row in rows:
    by_variant[row["variant"]].append(row)
for variant, rs in by_variant.items():
    print(f"\n## {variant}: {dict(Counter(r['outcome'] for r in rs))}")
    for r in rs:
        calls = Counter(r["planning_calls"])
        print(f"- run {r['run']} {r['outcome']} files={len(r['app_files'])} calls={dict(calls)} {r['seconds']}s")
        print("    " + r["final"].replace("\n", " ")[:260])
