"""Run the first cut: arms A and B, N runs each, in parallel, each on its own throwaway server.
Usage: .venv/bin/python run_all.py [--runs A1,B1,...] [--minutes 90] [--budget 65]
Writes ../out/<run>/ (tree.json, acceptance.json, sessions.json, summary.json) and stops everything at the budget."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import threading
import time
import traceback

import arms
from common import ROUND, Run, cost_of_dirs, kill_all_live, total_spend

OUT = ROUND / "out"
PORTS = {"A1": 8811, "A2": 8812, "A3": 8813, "B1": 8814, "B2": 8815, "B3": 8816, "P1": 8817}


def dump_tree(run: Run) -> dict:
    nodes = {}

    def walk(nid: int, depth: int, parent):
        node = run.cli(run.planner_token, "nodes", "get", str(nid), ok=False)
        content = run.cli(run.planner_token, "content", "list", str(nid), ok=False)
        nodes[nid] = {"depth": depth, "parent": parent, "node": node, "content": content}
        kids = run.cli(run.planner_token, "nodes", "children", str(nid), ok=False)
        kids = kids if isinstance(kids, list) else (kids.get("children", []) if isinstance(kids, dict) else [])
        for k in kids:
            walk(k["id"], depth + 1, nid)

    walk(run.project, 0, None)
    reviews = run.cli(run.planner_token, "review", "list", "--project", str(run.project), ok=False)
    return {"nodes": nodes, "reviews": reviews}


def one(name: str, minutes: float, results: dict) -> None:
    run = Run(name[0], int(name[1:]), PORTS[name])
    out = OUT / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    t0 = time.time()
    summary = {"run": name, "arm": name[0]}
    try:
        run.setup()
        clock = arms.Clock(minutes)
        res = arms.arm_a(run, clock) if name[0] == "A" else arms.arm_b(run, clock)   # P (pilot) runs arm B
        summary.update(res)
        summary["time_cap_hit"] = clock.left() <= 0
    except Exception:
        summary["error"] = traceback.format_exc()[-3000:]
    summary["wall_min"] = round((time.time() - t0) / 60, 1)
    try:
        (out / "tree.json").write_text(json.dumps(dump_tree(run), indent=1, default=str))
    except Exception:
        summary["tree_error"] = traceback.format_exc()[-1000:]
    try:
        run.teardown()
    except Exception:
        summary["teardown_error"] = traceback.format_exc()[-1000:]
    acc = subprocess.run([sys.executable, str(ROUND / "acceptance" / "run_acceptance.py"), str(run.repo),
                          str(out / "acceptance.json")], capture_output=True, text=True, timeout=1200)
    summary["acceptance_stdout"] = acc.stdout[-500:]
    cost, rows = cost_of_dirs(run.session_dirs())
    summary["usd"] = round(cost, 3)
    (out / "sessions.json").write_text(json.dumps(rows, indent=1))
    shutil.copytree(run.log_dir, out / "logs", dirs_exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
    results[name] = summary
    print(json.dumps({"done": name, "usd": summary["usd"], "wall_min": summary["wall_min"],
                      "acc": summary["acceptance_stdout"].strip()}), flush=True)


def monitor(budget: float, threads: list) -> None:
    while any(t.is_alive() for t in threads):
        spent = total_spend()
        print(json.dumps({"t": time.strftime("%H:%M:%S"), "spent_usd": round(spent, 2)}), flush=True)
        if spent >= budget and not arms.STOP["flag"]:
            print(json.dumps({"BUDGET_STOP": round(spent, 2)}), flush=True)
            arms.STOP["flag"] = True
            kill_all_live()
        time.sleep(60)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="A1,A2,A3,B1,B2,B3")
    ap.add_argument("--minutes", type=float, default=90)
    ap.add_argument("--budget", type=float, default=65)
    a = ap.parse_args()
    results: dict = {}
    threads = []
    for i, name in enumerate(a.runs.split(",")):
        t = threading.Thread(target=one, args=(name, a.minutes, results), daemon=True)
        t.start()
        threads.append(t)
        time.sleep(20)       # stagger setups
    monitor(a.budget, threads)
    for t in threads:
        t.join()
    print(json.dumps({"all_done": list(results), "total_spend": round(total_spend(), 2)}), flush=True)


if __name__ == "__main__":
    main()
