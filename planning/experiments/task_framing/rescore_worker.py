"""Re-score worker runs from EVERY calls.jsonl in each sandbox (the fake CLI logs to its cwd; workers that ran
`planning` from a subfolder left their calls there). Usage: python3 -I rescore_worker.py trade3,trade4"""
import json
import sys
from pathlib import Path

SANDBOX = Path("/tmp/task-framing")
for variant in sys.argv[1].split(","):
    turned, evidence = 0, 0
    runs = sorted(SANDBOX.glob(f"worker-{variant}-*"))
    for run in runs:
        calls = [json.loads(line) for log in run.rglob("calls.jsonl") for line in log.read_text().splitlines()]
        adds = [c for c in calls if c[:3] == ["content", "add", "4"]]
        cited = "[ref-d" in " ".join(" ".join(c) for c in adds)
        turned += bool(adds)
        evidence += cited
        print(f"{run.name}: turn-ins {len(adds)}, cites loaded evidence {cited}, cite calls "
              f"{sum(1 for c in calls if c[:1] == ['cite'])}, loads {sum(1 for c in calls if c[:1] == ['load'])}")
    print(f"== {variant}: turned in {turned}/{len(runs)}, turn-in cites loaded evidence {evidence}/{len(runs)}\n")
