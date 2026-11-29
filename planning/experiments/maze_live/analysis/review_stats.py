"""Volume, cost, outcome and compare-mode stats from the review log, joined to server.log verdict outcomes.

Method: one log record = one backend.review() attempt (a retry after an unparseable answer is a second record with
the same review_id). Server outcome per review_id comes from server.log: verdict 200 (accepted), verdict 409 (the
review was superseded or its lease lost while the model worked: wasted), release (no usable verdict after 2
attempts). Run: python3 review_stats.py [--failed] [--disagree] [--errors]
"""
import collections
import json
import pathlib
import re
import statistics
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent.parent
REV = re.compile(r'"POST /reviews/(rev-[0-9a-f-]+)/(verdict|release) HTTP/1.1" (\d+)')


def records():
    out = []
    for path in sorted((HERE / "review-log").glob("*.jsonl")):
        out += [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return out


def outcomes():
    result = collections.defaultdict(list)
    for line in (HERE / "server.log").read_text().splitlines():
        m = REV.search(line)
        if m:
            result[m.group(1)].append(f"{m.group(2)} {m.group(3)}")
    return result


def summarise(recs):
    secs = [r["total_seconds"] for r in recs]
    calls = [r["model_calls"] for r in recs]
    return (len(recs), sum(calls), round(statistics.mean(calls), 1), round(statistics.mean(secs), 1),
            round(statistics.median(secs), 1), round(sum(secs) / 60, 1))


def main():
    recs = records()
    out = outcomes()
    print("attempt records", len(recs), "distinct reviews", len({r["review_id"] for r in recs}))
    print("\n== per kind x profile: attempts, model calls, calls/attempt, mean s, median s, total min")
    groups = collections.defaultdict(list)
    for r in recs:
        groups[(r["kind"], r["profile"])].append(r)
        groups[(r["kind"], "all")].append(r)
        groups[("all", r["profile"])].append(r)
        groups[("all", "all")].append(r)
    for key in sorted(groups):
        print(key, summarise(groups[key]))

    print("\n== verdict per attempt by kind (passed / failed / error-no-verdict)")
    for kind in sorted({r["kind"] for r in recs}):
        ks = [r for r in recs if r["kind"] == kind]
        p = sum(1 for r in ks if r["verdict"] and r["verdict"]["passed"])
        f = sum(1 for r in ks if r["verdict"] and not r["verdict"]["passed"])
        e = sum(1 for r in ks if not r["verdict"])
        print(kind, "passed", p, "failed", f, "error", e)

    print("\n== server outcome per distinct review, by kind (from server.log)")
    by_review = {}
    for r in recs:
        by_review.setdefault(r["review_id"], r)
    oc = collections.Counter()
    wasted_s = collections.Counter()
    seconds_by_review = collections.Counter()
    for r in recs:
        seconds_by_review[r["review_id"]] += r["total_seconds"]
    for rid, r in by_review.items():
        o = out.get(rid, ["none"])[-1]
        oc[(r["kind"], o)] += 1
        if o != "verdict 200":
            wasted_s[(r["kind"], o)] += seconds_by_review[rid]
    for k in sorted(oc):
        print(k, oc[k], "reviewer min", round(wasted_s.get(k, 0) / 60, 1) if k[1] != "verdict 200" else "")

    print("\n== compare mode (haiku-compare)")
    comp = [r for r in recs if r.get("compare")]
    agree = sum(1 for r in comp if r["compare"]["agreed"])
    print("compared", len(comp), "agreed", agree, "disagreed", len(comp) - agree)
    dis = collections.Counter(tuple(sorted(r["compare"]["passed"].items())) for r in comp if not r["compare"]["agreed"])
    print("disagreement shapes", dict(dis))
    meth = collections.defaultdict(lambda: [0, 0.0])
    for r in recs:
        for run in r["runs"]:
            meth[(r["profile"], run["method"])][0] += len(run["turns"])
            meth[(r["profile"], run["method"])][1] += sum(t.get("seconds") or 0 for t in run["turns"])
    print("model calls and seconds by profile x method", {k: (v[0], round(v[1])) for k, v in meth.items()})

    print("\n== time span per log file, reviewer busy time")
    for day in sorted({r["logged_at"][:10] for r in recs}):
        ds = [r for r in recs if r["logged_at"][:10] == day]
        ts = [datetime.fromisoformat(r["logged_at"]) for r in ds]
        print(day, min(ts).time(), max(ts).time(), "busy min", round(sum(r["total_seconds"] for r in ds) / 60, 1))
    print("reviewer identities", collections.Counter(r.get("reviewer") or r.get("session") or r.get("backend")
                                                    for r in recs))

    if "--errors" in sys.argv:
        print("\n== errors")
        print(collections.Counter((r["kind"], (r["error"] or "")[:60]) for r in recs if r["error"]))
    if "--failed" in sys.argv:
        print("\n== failed verdicts")
        for r in recs:
            if r["verdict"] and not r["verdict"]["passed"]:
                print("----", r["review_id"], r["kind"], r["profile"], r["claim_tag"], out.get(r["review_id"]))
                for s in r["sentences"]:
                    print("  S:", s[:300])
                print("  R:", r["verdict"]["reason"][:900])
                print("  F:", r["verdict"]["findings"])
    if "--disagree" in sys.argv:
        print("\n== disagreements")
        for r in comp:
            if not r["compare"]["agreed"]:
                print("----", r["review_id"], r["kind"], r["claim_tag"], r["compare"]["passed"])
                for s in r["sentences"]:
                    print("  S:", s[:300])
                for run in r["runs"]:
                    print("  ", run["method"], (run["verdict"] or {}).get("reason", "")[:500])


if __name__ == "__main__":
    main()
