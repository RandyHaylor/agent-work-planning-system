"""Print the key paths of the first review log record and value counts of the identity fields."""
import collections
import json
import pathlib
import sys

LOG = pathlib.Path(__file__).resolve().parent.parent / "review-log"


def load():
    for path in sorted(LOG.glob("*.jsonl")):
        for line in path.read_text().splitlines():
            if line.strip():
                yield json.loads(line)


def walk(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items():
            walk(v, f"{p}.{k}")
    elif isinstance(o, list):
        print(p, f"[list {len(o)}]")
        if o:
            walk(o[0], p + "[0]")
    else:
        print(p, repr(o)[:100])


if __name__ == "__main__":
    recs = list(load())
    walk(recs[0])
    print("records", len(recs))
    for key in sys.argv[1:]:
        print(key, collections.Counter(str(r.get(key)) for r in recs).most_common(20))
