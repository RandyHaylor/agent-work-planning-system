"""Setup smoke: one throwaway server, print the planner brief size and a sample worker brief, teardown."""
import sys

from common import Run

r = Run("S", 0, 8819)
r.setup()
try:
    b = r.cli(r.planner_token, "brief", str(r.project), "--role", "planner")
    print("planner brief chars", len(b["text"]))
    g = r.cli(r.planner_token, "guidance", "planner")
    print("planner guidance chars", len(g["text"]))
    t = r.cli(r.planner_token, "guidance", "templates")
    print(str(t)[:1500])
    n = r.cli(r.planner_token, "nodes", "create", "--parent", str(r.project), "--title", "tokenizer", "--level", "build",
              "--summary", "Split text into words.", "--goal", "The tokenizer splits text into lowercase words.", ok=False)
    print("create:", str(n)[:500])
    if isinstance(n, dict) and n.get("id"):
        wb = r.cli(r.planner_token, "brief", str(n["id"]), "--role", "worker", ok=False)
        print("WORKER BRIEF:\n", wb["text"] if isinstance(wb, dict) else wb)
        wg = r.cli(r.planner_token, "guidance", "worker", "--node", str(n["id"]), ok=False)
        print("WORKER GUIDANCE chars", len(wg["text"]) if isinstance(wg, dict) else wg[:500])
finally:
    if "--keep" not in sys.argv:
        r.teardown()
