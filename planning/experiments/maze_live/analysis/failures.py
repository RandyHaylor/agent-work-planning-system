"""Group failed verdicts so each distinct finding is classified once.

Node screens: each failed reason lists 'statement N guessed ([where] "text"): why'. Key = the guessed text; count
how many failed screens repeated it and where it sat (context summary, title, content tag).
Content: key = the claim text (sentences joined); count failed attempts per claim and whether the same claim later
passed (fixed) or was never seen again (replaced or still failed at the end).
Run: python3 failures.py [node|content|trial|quote] [--full]
"""
import collections
import re
import sys

from review_stats import outcomes, records

GUESS = re.compile(r'statement \d+ (\w+) \(\[([^\]]*)\] "(.*?)"\): (.*?)(?=; statement \d+ |$)')


def node_report(recs, full):
    nodes = [r for r in recs if r["kind"] == "node" and r["verdict"] and not r["verdict"]["passed"]]
    seen = collections.defaultdict(list)
    where = collections.Counter()
    for r in nodes:
        for verb, place, text, why in GUESS.findall(r["verdict"]["reason"]):
            place_kind = place.split()[-1] if place else "?"
            seen[text].append((place_kind, verb, why, r["logged_at"][11:19]))
            where[place_kind] += 1
    print("failed node screens", len(nodes), "statement findings", sum(len(v) for v in seen.values()),
          "distinct statements", len(seen))
    print("findings by where the statement sat", dict(where))
    prefixes = ("RESEARCH:", "ASK USER:", "VERIFY WITH USER:")
    oi = [h for t, hs in seen.items() for h in hs if h[0] == "open_items"]
    oi_pref = sum(len(hs) for t, hs in seen.items() if hs[0][0] == "open_items" and t.startswith(prefixes))
    print("open_items findings", len(oi), "of which on a prefixed line", oi_pref,
          "(rest: continuation sentences of a prefixed item, split off by the sentence splitter)")
    print("distinct statements flagged in >= 2 screens", sum(1 for hs in seen.values() if len(hs) >= 2),
          "findings on them", sum(len(hs) for hs in seen.values() if len(hs) >= 2))
    unparsed = [r for r in nodes if not GUESS.search(r["verdict"]["reason"])]
    print("failed screens with no parsed statement", len(unparsed))
    for r in unparsed[:5]:
        print("   ", r["verdict"]["reason"][:300])
    for text, hits in sorted(seen.items(), key=lambda kv: -len(kv[1])):
        print(f"{len(hits):3d}x [{hits[0][0]}] {text[:160]}")
        print("      why:", hits[0][2][:220], "| first", hits[0][3], "last", hits[-1][3])
        if not full and len(hits) < 2:
            continue


def content_report(recs, full):
    content = [r for r in recs if r["kind"] == "content" and r["verdict"]]
    by_claim = collections.defaultdict(list)
    for r in content:
        by_claim[" ".join(r["sentences"])].append(r)
    failed_claims = {k: v for k, v in by_claim.items() if any(not x["verdict"]["passed"] for x in v)}
    later_pass = sum(1 for v in failed_claims.values() if v[-1]["verdict"]["passed"])
    print("content verdicts", len(content), "distinct claim texts", len(by_claim), "claims with a fail",
          len(failed_claims), "of which same text later passed", later_pass)
    mixed = {k: v for k, v in by_claim.items() if len({x["verdict"]["passed"] for x in v}) == 2}
    print("identical claim texts with both pass and fail verdicts (reviewer flip-flop or different node refs)",
          len(mixed), [(k[:50], sum(x["verdict"]["passed"] for x in v), len(v)) for k, v in mixed.items()])
    print("fail attempts per failed claim", collections.Counter(
        sum(1 for x in v if not x["verdict"]["passed"]) for v in failed_claims.values()))
    for i, (text, v) in enumerate(failed_claims.items()):
        fails = [x for x in v if not x["verdict"]["passed"]]
        print(f"\n#{i} {len(fails)} fail / {len(v)} verdicts tag={v[0]['claim_tag']} last={'P' if v[-1]['verdict']['passed'] else 'F'}")
        print("  CLAIM:", text[: 2000 if full else 400])
        print("  WHY:", fails[-1]["verdict"]["reason"][: 1200 if full else 500])


def simple_report(recs, kind):
    out = outcomes()
    for r in recs:
        if r["kind"] == kind and (r["error"] or (r["verdict"] and not r["verdict"]["passed"])):
            print("----", r["logged_at"][11:19], out.get(r["review_id"]))
            print("  WHY:", (r["verdict"] or {}).get("reason", "")[:400], (r["error"] or "")[:200])
            print("  F:", (r["verdict"] or {}).get("findings"))


if __name__ == "__main__":
    recs = records()
    which = sys.argv[1] if len(sys.argv) > 1 else "node"
    full = "--full" in sys.argv
    if which == "node":
        node_report(recs, full)
    elif which == "content":
        content_report(recs, full)
    else:
        simple_report(recs, {"trial": "trial", "quote": "quote_check"}[which])
