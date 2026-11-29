"""Print the statements of the last screen of a node (title substring), and tag counts of the first vs last screen."""
import collections
import sys

from node_diff import statements
from node_rounds import TITLE
from review_stats import records

want = sys.argv[1]
rs = []
for r in records():
    if r["kind"] == "node":
        sent, st = statements(r)
        m = TITLE.search(sent)
        if m and want in m.group(1):
            rs.append(st)
tag = lambda st: collections.Counter(s.split("]")[0].strip("[").split()[-1] for s in st)
print("max-size screen tags", tag(max(rs, key=len)))
print("last screen tags", tag(rs[-1]))
for s in rs[-1]:
    print("  ", s[:220])
