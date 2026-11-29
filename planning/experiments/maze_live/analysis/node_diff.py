"""For each node: what changed in its statements between consecutive screens, and the verdict each time. Shows
whether a fail -> pass came from an edit (statement removed/changed) or from the same text passing (reviewer noise).
Run: python3 node_diff.py [title-substring]"""
import re
import sys

from node_rounds import TITLE
from review_stats import outcomes, records

LINE = re.compile(r"^\d+\. (\[[^\]]*\] .*)$", re.M)


def statements(r):
    sent = r["runs"][0]["turns"][0]["sent"] if r["runs"] and r["runs"][0]["turns"] else ""
    return sent, [re.sub(r"^\[ref-[0-9a-f]+ ", "[", s) for s in LINE.findall(sent.split("REFERENCES:")[-1])]


def main():
    want = sys.argv[1] if len(sys.argv) > 1 else ""
    out = outcomes()
    byt = {}
    for r in records():
        if r["kind"] == "node":
            sent, st = statements(r)
            m = TITLE.search(sent)
            byt.setdefault(m.group(1).strip() if m else "?", []).append((r, st))
    same_text_flip = 0
    flips = 0
    removed_on_pass = []
    for title, rs in byt.items():
        if want and want not in title:
            continue
        prev = None
        for r, st in rs:
            v = "P" if r["verdict"] and r["verdict"]["passed"] else "F"
            if prev is not None:
                added = [s for s in st if s not in prev[1]]
                removed = [s for s in prev[1] if s not in st]
                if prev[0] == "F" and v == "P":
                    flips += 1
                    same_text_flip += not added and not removed
                    removed_on_pass.append((title[:40], len(removed), len(added),
                                            sum(1 for s in removed if s.startswith("[note]")),
                                            sum(1 for s in removed if s.startswith("[note]") and "[tmp-" in s)))
                if want:
                    print(f"  {r['logged_at'][11:19]} {v} {out.get(r['review_id'])} +{len(added)} -{len(removed)}")
                    for s in added:
                        print("     +", s[:150])
                    for s in removed:
                        print("     -", s[:150])
                    if v == "F":
                        print("     why:", r["verdict"]["reason"][:400])
            prev = (v, st)
    print("fail->pass transitions", flips, "with identical statements", same_text_flip)
    print("at each fail->pass: (node, statements removed, added, removed note lines, removed note lines citing a"
          " tmp- load i.e. worker evidence)")
    for row in removed_on_pass:
        print("  ", row)
    print("per node: distinct note lines ever screened / still there at the last screen; same for note lines that"
          " cite a tmp- load (worker evidence)")
    for title, rs in byt.items():
        ever = {s for _, st in rs for s in st if s.startswith("[note]")}
        final = {s for s in rs[-1][1] if s.startswith("[note]")}
        ev = {s for s in ever if "[tmp-" in s}
        print(f"   {title[:40]:40s} notes {len(ever):3d} -> {len(final & ever):3d}   evidence {len(ev):3d} -> "
              f"{len(final & ev):3d}")


if __name__ == "__main__":
    main()
