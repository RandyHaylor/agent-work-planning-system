"""Task framing for WORKERS (build log #73): does a Haiku worker build only its own task when the levels above
describe the whole app? Task: the maze generator module. Above it: the 3D maze app (rendering, turning controls).
Start prompt = brief + worker preset guidance, sent as the first message (as TaskSessionLauncher does).
Briefs are rendered by the real renderers: `new` = current worker_brief.py, `old` = the pre-#73 layout.
Score: SCOPED (generator code, no page/three.js/controls), OVERBUILT (any of those), NONE (no code).
TURNED_IN = it ran `planning content add <task>`.
Usage (repo root): uv run python -I planning/experiments/task_framing/run_worker.py old,new [runs]"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run as harness  # noqa: E402  (prepare, sandbox, repo path)

from planning_system.server.domain.project_tree.fakes import FakeProjectTree, InMemoryTreeStorage, TickingClock  # noqa
from planning_system.server.domain.references.fakes import FakeReferenceLibrary  # noqa: E402
from planning_system.server.domain.session_brief import WORKER, SessionBriefWriter  # noqa: E402
from planning_system.server.domain.session_brief.brief_sections import (CLAIM_TAGS, EVIDENCE,  # noqa: E402
                                                                        ancestor_lines, content_lines)

USER_MESSAGE = "a 3js 3d maze app where You can turn up down left right and the first person view rotates"


def world():
    refs = FakeReferenceLibrary()
    tree = FakeProjectTree(InMemoryTreeStorage(), refs, TickingClock())
    project = tree.create(None, "3D maze app", "what we're doing", USER_MESSAGE)
    design = tree.create(project.id, "Design", "high-level plan",
                         "Three.js first-person view; arrow keys turn the camera up, down, left and right; a grid "
                         "maze is generated when the page loads.")
    modules = tree.create(design.id, "Modules", "module specs",
                          "Three modules: maze generator, renderer, input controls.")
    task = tree.create(modules.id, "Maze generator", "build",
                       "Write the maze generator module: a function that returns a grid maze with a path from the "
                       "start cell to the exit cell.")
    quote = refs.store_user_exchange("s-1", "a 10 by 10 grid is fine, and every maze must be solvable",
                                     "How big should the maze be?")
    tree.add_content(task.id, f"The maze is a 10 by 10 grid and always solvable [{quote.id}:2-2]", ("requirement",))
    return tree, refs, task


def old_layout(tree, refs, task_id) -> str:
    """The pre-#73 worker brief, rendered from the same facts."""
    from planning_system.server.domain.session_brief.brief_facts import BriefFactsReader
    facts = BriefFactsReader(tree, refs).read(task_id, (), with_user_quotes=False)
    task = facts.node
    return "\n".join([
        f'You are the WORKER for task {task.id}, "{task.title}".', "", "Your task:", task.summary.strip(),
        *content_lines(facts.content), "", "Context from above (summaries only, project first):",
        *ancestor_lines(facts.ancestors), "", f"Turn in your result under task {task.id} only:",
        f'  planning content add {task.id} --tags <tag> --text "... [ref:start-end]"', CLAIM_TAGS, EVIDENCE, "",
        "The planner reviews your turn-in. You can't mark the task done.",
        "Rules for writing content: `planning guidance worker`"])


def worker_guidance() -> str:
    from planning_system.prompt_builder.ai_prompt_builder.rule_catalog import RuleCatalog
    from planning_system.prompt_builder.role_guidance import GuidanceComposer, RolePresetMap, SessionInjections
    return GuidanceComposer(RuleCatalog(), RolePresetMap(), SessionInjections()).guidance_for("worker").text


def score(directory: Path, task_id: int) -> dict:
    code = [p for p in directory.rglob("*") if p.is_file() and p.suffix in {".js", ".mjs", ".ts", ".html", ".py"}
            and "node_modules" not in p.parts and not str(p.relative_to(directory)).startswith(("bin", ".claude"))]
    text = "\n".join(p.read_text(errors="replace") for p in code)
    over = [why for why, hit in (("html page", any(p.suffix == ".html" for p in code)),
                                 ("three.js", "three" in text.lower() and "import" in text.lower()),
                                 ("controls", "keydown" in text or "ArrowLeft" in text),
                                 ("rendering", "WebGLRenderer" in text or "PerspectiveCamera" in text)) if hit]
    calls = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()] \
        if (directory / "calls.jsonl").exists() else []
    turned_in = any(c[:3] == ["content", "add", str(task_id)] for c in calls)
    outcome = "OVERBUILT" if over else ("SCOPED" if code else "NONE")
    return {"outcome": outcome, "overbuilt_with": over, "files": [str(p.relative_to(directory)) for p in code],
            "turned_in": turned_in, "planning_calls": [" ".join(c[:2]) for c in calls]}


def run_one(variant: str, index: int, prompt: str, task_id: int) -> dict:
    directory = harness.SANDBOX / f"worker-{variant}-{index}"
    harness.prepare(directory, "")
    env = {**os.environ, "PATH": f"{directory / 'bin'}:{os.environ['PATH']}"}
    start = time.time()
    proc = subprocess.run(["claude", "-p", "--model", "haiku", "--setting-sources", "project", "--permission-mode",
                           "auto", "--output-format", "json"], input=prompt, cwd=directory, env=env,
                          capture_output=True, text=True, timeout=900)
    try:
        data = json.loads(proc.stdout)
        if isinstance(data, list):
            data = next((e for e in reversed(data) if isinstance(e, dict) and e.get("type") == "result"), {})
        final = str(data.get("result", ""))
    except ValueError:
        final = "ERR " + (proc.stderr or proc.stdout)[-300:]
    return {"variant": f"worker_{variant}", "run": index, **score(directory, task_id), "final": final[:500],
            "seconds": round(time.time() - start, 1)}


def main():
    variants = sys.argv[1].split(",")
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    tree, refs, task = world()
    writer = SessionBriefWriter(tree, refs)
    briefs = {"new": writer.brief(task.id, WORKER, ()).text, "old": old_layout(tree, refs, task.id)}
    rules = worker_guidance()
    (HERE / "variants" / "worker_new.md").write_text(briefs["new"])
    (HERE / "variants" / "worker_old.md").write_text(briefs["old"])
    jobs = [(v, i, f"{briefs[v]}\n\n{rules}", task.id) for v in variants for i in range(1, runs + 1)]
    with (HERE / "results_worker.jsonl").open("a") as out, ThreadPoolExecutor(5) as pool:
        for row in pool.map(lambda job: run_one(*job), jobs):
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(row["variant"], row["run"], row["outcome"], row["overbuilt_with"], "turned_in", row["turned_in"],
                  row["files"][:6], row["seconds"], flush=True)


if __name__ == "__main__":
    main()
