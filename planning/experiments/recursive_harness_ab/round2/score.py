"""Scores raw/ + judge/ per RUBRIC.md; writes results.jsonl and prints markdown tables."""
import json, re, statistics as st, sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from common import final, parse_json

HERE = Path(__file__).parent
INTEG = re.compile(r"integrat|join|wire|wiring|assembl|main entry|end-to-end|app_main|main\.js|cli", re.I)
PROJECTS = ["maze", "wordcount", "shortener"]
# Hidden facts about behaviour (not stack/process); RUBRIC.md "Bias note".
BEHAVIOUR = {"wordcount": {"1", "2", "8"}, "shortener": {"1", "2", "8", "9"}, "maze": {"5", "6", "7", "8"}}


def words(x):
    return len(json.dumps(x).split()) if not isinstance(x, str) else len(x.split())


def task_row(tasks):
    if not isinstance(tasks, list) or not tasks:
        return {"parse_ok": False}
    tasks = [t for t in tasks if isinstance(t, dict)]
    sizes = [words(t.get("goal", "")) + words(t.get("contents", [])) + words(t.get("interfaces", "")) for t in tasks]
    return {"parse_ok": True, "n_tasks": len(tasks), "mean_size": st.mean(sizes),
            "size_cv": st.pstdev(sizes) / st.mean(sizes) if st.mean(sizes) else 0,
            "integration": any(INTEG.search(f"{t.get('title', '')} {t.get('goal', '')}") and
                               re.search(r"integrat|join|wire|wiring|assembl|whole|end-to-end", json.dumps(t), re.I)
                               for t in tasks)}


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def judge_row(test, project, path):
    if not path.exists():
        return {}
    saved = json.loads(path.read_text())
    j = parse_json(final(saved)["text"]) or {}
    cost = final(saved)["cost"]
    if not j:
        return {"judge_cost": cost, "judge_parse_ok": False}
    if test == "t3":
        facts, cov = j.get("facts", {}), j.get("covered", {})
        beh = BEHAVIOUR[project]
        return {"facts": sum(bool(v) for v in facts.values()), "facts_total": len(facts),
                "facts_frac": sum(bool(v) for v in facts.values()) / max(len(facts), 1),
                "beh_frac": sum(bool(v) for k, v in facts.items() if k in beh) / len(beh),
                "stack_frac": sum(bool(v) for k, v in facts.items() if k not in beh) / max(len(facts) - len(beh), 1),
                "fact_map": facts, "coverage": sum(bool(v) for v in cov.values()), "covered": cov,
                "redundant": len(j.get("redundant", [])), "useful": j.get("useful"), "judge_cost": cost}
    if test == "t2w":
        done = j.get("done", [])
        return {"done_frac": sum(bool(d.get("met")) for d in done) / len(done) if done else None,
                "out_of_scope": len(j.get("out_of_scope", [])), "invented": len(j.get("invented", [])),
                "stopped_to_ask": bool(j.get("stopped_to_ask")), "quality": j.get("quality"), "judge_cost": cost}
    ts = j.get("tasks", [])
    scopes = [t.get("scope") for t in ts]
    layers = [num(t.get("layers")) for t in ts if num(t.get("layers")) is not None]
    return {"too_wide": scopes.count("too_wide"), "too_deep": scopes.count("too_deep"),
            "mean_layers": st.mean(layers) if layers else None, "max_layers": max(layers) if layers else None,
            "gaps": len(j.get("gaps", [])), "invented": len(j.get("invented", [])),
            "missing_shapes": len(j.get("missing_shapes", [])), "quality": j.get("quality"), "judge_cost": cost}


rows = []
for raw in sorted((HERE / "raw").glob("*.json")):
    test, variant, project, run = raw.stem.split("_")
    f = final(json.loads(raw.read_text()))
    proj = project.split("-")[0]
    row = {"file": raw.name, "test": test, "variant": variant, "project": proj, "task": project, "run": run,
           "cost": f["cost"], "input_tokens": f["input_tokens"], "output_tokens": f["output_tokens"]}
    if test == "t3":
        parsed = parse_json(f["text"])
        row.update({"parse_ok": isinstance(parsed, list), "n_questions": len(parsed) if isinstance(parsed, list) else 0})
    elif test == "t2w":
        row.update({"reply_words": len(f["text"].split())})
    else:
        row.update(task_row(parse_json(f["text"])))
    row.update(judge_row(test, proj, HERE / "judge" / raw.name))
    rows.append(row)
(HERE / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def mean(rs, k):
    v = [r[k] for r in rs if isinstance(r.get(k), (int, float, bool))]
    return f"{st.mean(v):.2f}" if v else "-"


def table(title, pairs, keys, groups, key="project"):
    print(f"\n### {title}\n")
    print("| variant | " + key + " | n | " + " | ".join(keys) + " |")
    print("|---|---|---|" + "---|" * len(keys))
    for g in groups + ["all"]:
        for label, test, var in pairs:
            rs = [r for r in rows if r["test"] == test and r["variant"] == var and (g == "all" or r[key] == g)]
            print(f"| {label} | {g} | {len(rs)} | " + " | ".join(mean(rs, k) for k in keys) + " |")


TK = ["parse_ok", "n_tasks", "mean_size", "size_cv", "too_wide", "too_deep", "mean_layers", "max_layers", "gaps",
      "invented", "missing_shapes", "integration", "quality"]
table("Test 1: 2D scope (approved wording)", [("A shipped", "t1", "A"), ("B +2D", "t1", "B")], TK, PROJECTS)
table("Test 2a: planner, task-type preset", [("A Planner", "t1", "A"), ("B Careful dev manager", "t2p", "B")],
      ["input_tokens"] + TK, PROJECTS)
kinds = sorted({r["task"].split("-")[1] for r in rows if r["test"] == "t2w"})
for r in rows:
    if r["test"] == "t2w":
        r["kind"] = r["task"].split("-")[1]
table("Test 2b: worker, task-type preset (by task type)", [("A Worker", "t2w", "A"), ("B matched", "t2w", "B")],
      ["input_tokens", "reply_words", "done_frac", "out_of_scope", "invented", "stopped_to_ask", "quality"],
      kinds, key="kind")
table("Test 2b: worker (by project)", [("A Worker", "t2w", "A"), ("B matched", "t2w", "B")],
      ["done_frac", "out_of_scope", "invented", "stopped_to_ask", "quality"], PROJECTS)
table("Test 3: requirement gathering", [("A shipped", "t3", "A"), ("B +category preset", "t3", "B")],
      ["parse_ok", "n_questions", "facts_frac", "beh_frac", "stack_frac", "coverage", "redundant", "useful"], PROJECTS)
for proj in PROJECTS:
    print(f"\nHidden facts drawn out, {proj} (runs of 5):")
    for var in "AB":
        rs = [r for r in rows if r["test"] == "t3" and r["variant"] == var and r["project"] == proj and r.get("fact_map")]
        ks = sorted({k for r in rs for k in r["fact_map"]}, key=int)
        print(f"- {var}: " + ", ".join(f"{k}: {sum(bool(r['fact_map'].get(k)) for r in rs)}" for k in ks))
print("\nOld 8 topics, test 3 (runs of 15):")
for var in "AB":
    rs = [r for r in rows if r["test"] == "t3" and r["variant"] == var and r.get("covered")]
    print(f"- {var}: " + ", ".join(f"{k}: {sum(bool(r['covered'].get(k)) for r in rs)}" for k in map(str, range(1, 9))))
bad = [r["file"] for r in rows if r.get("judge_parse_ok") is False or "judge_cost" not in r]
gen = sum(r["cost"] for r in rows); jud = sum(r.get("judge_cost", 0) for r in rows)
print(f"\nUnjudged / unparsed: {bad}")
print(f"Cost: Haiku runs ${gen:.2f} ({len(rows)}), judge ${jud:.2f}, total ${gen + jud:.2f}")
