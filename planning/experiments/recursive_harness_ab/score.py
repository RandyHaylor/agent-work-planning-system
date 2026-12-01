"""Scores raw/ + judge/ per RUBRIC.md; writes results.jsonl and prints markdown tables."""
import json, re, statistics as st
from pathlib import Path

from common import final, parse_json

HERE = Path(__file__).parent
INTEG = re.compile(r"integrat|join|wire|wiring|assembl|main entry|end-to-end|app_main|main\.js|cli", re.I)
PROJECTS = ["maze", "wordcount", "shortener"]


def words(x):
    return len(json.dumps(x).split()) if not isinstance(x, str) else len(x.split())


def task_row(tasks):
    if not isinstance(tasks, list) or not tasks:
        return {"parse_ok": False}
    tasks = [t for t in tasks if isinstance(t, dict)]
    sizes = [words(t.get("goal", "")) + words(t.get("contents", [])) + words(t.get("interfaces", "")) for t in tasks]
    l6 = [t for t in tasks if str(t.get("level")) == "6"]
    l7 = [t for t in tasks if str(t.get("level")) == "7"]
    ids6 = {str(t.get("id")) for t in l6}
    return {"parse_ok": True, "n_tasks": len(tasks), "n_l6": len(l6), "n_l7": len(l7),
            "mean_size": st.mean(sizes), "size_cv": st.pstdev(sizes) / st.mean(sizes) if st.mean(sizes) else 0,
            "test_cmd_frac": sum(bool(str(t.get("test_command", "")).strip()) for t in tasks) / len(tasks),
            "l7_dep_frac": (sum(any(str(d) in ids6 for d in (t.get("depends_on") or [])) for t in l7) / len(l7))
            if l7 else 0,
            "integration": any(INTEG.search(f"{t.get('title', '')} {t.get('goal', '')}") and
                               re.search(r"integrat|join|wire|wiring|assembl|whole|end-to-end", json.dumps(t), re.I)
                               for t in tasks)}


def judge_row(test, path):
    if not path.exists():
        return {}
    j = parse_json(final(json.loads(path.read_text()))["text"]) or {}
    cost = final(json.loads(path.read_text()))["cost"]
    if test == "t2":
        cov = j.get("covered", {})
        return {"coverage": sum(bool(v) for v in cov.values()), "covered": cov,
                "redundant": len(j.get("redundant", [])), "useful": j.get("useful"), "judge_cost": cost}
    scopes = [t.get("scope") for t in j.get("tasks", [])]
    return {"too_wide": scopes.count("too_wide"), "too_deep": scopes.count("too_deep"),
            "gaps": len(j.get("gaps", [])), "invented": len(j.get("invented", [])),
            "missing_shapes": len(j.get("missing_shapes", [])), "quality": j.get("quality"), "judge_cost": cost}


rows = []
for raw in sorted((HERE / "raw").glob("*.json")):
    test, variant, project, run = raw.stem.split("_")
    f = final(json.loads(raw.read_text()))
    row = {"file": raw.name, "test": test, "variant": variant, "project": project, "run": run,
           "cost": f["cost"], "input_tokens": f["input_tokens"], "output_tokens": f["output_tokens"]}
    parsed = parse_json(f["text"])
    if test == "t2":
        row.update({"parse_ok": isinstance(parsed, list), "n_questions": len(parsed) if isinstance(parsed, list) else 0})
    else:
        row.update(task_row(parsed))
    row.update(judge_row(test, HERE / "judge" / raw.name))
    rows.append(row)
(HERE / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def mean(rs, k):
    v = [r[k] for r in rs if isinstance(r.get(k), (int, float, bool))]
    return f"{st.mean(v):.2f}" if v else "-"


def table(title, pairs, keys):
    print(f"\n### {title}\n")
    print("| variant | project | n | " + " | ".join(keys) + " |")
    print("|---|---|---|" + "---|" * len(keys))
    for label, test, var in pairs:
        for proj in PROJECTS + ["all"]:
            rs = [r for r in rows if r["test"] == test and r["variant"] == var and (proj == "all" or r["project"] == proj)]
            print(f"| {label} | {proj} | {len(rs)} | " + " | ".join(mean(rs, k) for k in keys) + " |")


TK = ["parse_ok", "n_tasks", "mean_size", "size_cv", "too_wide", "too_deep", "gaps", "invented", "missing_shapes",
      "test_cmd_frac", "l7_dep_frac", "integration", "quality"]
table("Test 1: 2D scope", [("A shipped", "t13", "A"), ("B +2D scope", "t1", "B")], TK)
table("Test 3: rules for the task type only", [("A role-wide", "t13", "A"), ("B task-type only", "t3", "B")],
      ["input_tokens"] + TK)
table("Test 2: requirement checklist", [("A shipped", "t2", "A"), ("B +checklist", "t2", "B")],
      ["parse_ok", "n_questions", "coverage", "redundant", "useful"])
print("\n### Per-topic coverage, test 2 (share of runs)\n")
for var in "AB":
    rs = [r for r in rows if r["test"] == "t2" and r["variant"] == var and r.get("covered")]
    print(f"- {var}: " + ", ".join(f"{k}: {sum(bool(r['covered'].get(k)) for r in rs)}/{len(rs)}"
                                    for k in map(str, range(1, 9))))
gen = sum(r["cost"] for r in rows); jud = sum(r.get("judge_cost", 0) for r in rows)
print(f"\nCost: Haiku runs ${gen:.2f} ({len(rows)}), judge ${jud:.2f}, total ${gen + jud:.2f}")
