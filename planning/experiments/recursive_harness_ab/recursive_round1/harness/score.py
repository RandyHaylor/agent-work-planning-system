"""Rows per run from ../out/<run>/ -> ../results.jsonl and a printed table."""
import json
import statistics
import sys

from common import ROUND

OUT = ROUND / "out"
runs = sys.argv[1:] or ["A1", "A2", "A3", "B1", "B2", "B3"]
rows = []
for r in runs:
    d = OUT / r
    s = json.loads((d / "summary.json").read_text())
    acc = json.loads((d / "acceptance.json").read_text()) if (d / "acceptance.json").exists() else {}
    j = json.loads((d / "judge.json").read_text()) if (d / "judge.json").exists() else {}
    tree = json.loads((d / "tree.json").read_text()) if (d / "tree.json").exists() else {"nodes": {}}
    sess = json.loads((d / "sessions.json").read_text()) if (d / "sessions.json").exists() else []
    nodes = [n for n in tree["nodes"].values() if n["depth"] > 0 and "review" not in
             ((n["node"].get("labels") if isinstance(n["node"], dict) else None) or [])]
    def kind(x):
        name = x["dir"]
        return ("worker" if "worktrees" in name else "reviewer" if "review" in name else "node" if "nodes" in name
                else "planner")
    firsts = {}
    for x in sess:
        if x.get("first_input_tokens"):
            firsts.setdefault(kind(x), []).append(x["first_input_tokens"])
    leaves = j.get("leaves", [])
    qa = s.get("qa", [])
    rows.append({
        "run": r, "arm": r[0], "end": s.get("end"), "error": bool(s.get("error")),
        "acceptance": f"{acc.get('passed', 0)}/12", "own_tests_pass": acc.get("own_tests_exit") == 0,
        "nodes": len(nodes), "max_depth": max([n["depth"] for n in nodes], default=0),
        "splits": sum(1 for x in s.get("decisions", []) if x["decision"] == "SPLIT"),
        "dos": sum(1 for x in s.get("decisions", []) if x["decision"] == "DO"),
        "too_deep": sum(1 for l in leaves if l.get("too_deep")), "too_wide": sum(1 for l in leaves if l.get("too_wide")),
        "leaves_judged": len(leaves), "gaps": len(j.get("gaps", [])), "invented": len(j.get("invented", [])),
        "judge_quality": j.get("quality"),
        "q_to_user": sum(x["planner"].count("?") for x in qa if x["user"].strip() != "Continue."),
        "user_turns_answered": sum(1 for x in qa if x["user"].strip() != "Continue."),
        "no_preference_answers": sum(x["user"].count("No preference") for x in qa),
        "escalations": s.get("escalations"), "gap_refusals": s.get("gap_refusals"),
        "prompt_tokens_median": {k: int(statistics.median(v)) for k, v in firsts.items()},
        "prompt_tokens_max": {k: max(v) for k, v in firsts.items()},
        "usd": s.get("usd"), "wall_min": s.get("wall_min"), "time_cap_hit": s.get("time_cap_hit"),
        "depth_cap_hits": s.get("depth_cap_hits"), "planner_turns": s.get("planner_turns"),
    })
(ROUND / "results.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
for x in rows:
    print(json.dumps(x))
