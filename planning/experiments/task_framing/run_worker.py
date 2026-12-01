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
                                     "How big should the maze be?", "2026-11-30T17:00:00+00:00")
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


def trade_layout(tree, refs, task_id) -> str:
    """User 2026-11-28: 'pour concrete for this under construction home - YOU ONLY POUR CONCRETE PER THESE RULES.
    Here are details about the under construction home that may be relevant'."""
    from planning_system.server.domain.session_brief.brief_facts import BriefFactsReader
    facts = BriefFactsReader(tree, refs).read(task_id, (), with_user_quotes=False)
    task, project = facts.node, facts.project
    job = task.title.lower()
    return "\n".join([
        f'{task.summary.strip()} This is for the in-progress project "{project.title}".',
        f"YOU ONLY DO THIS ONE JOB ({job}), PER THESE RULES:",
        *content_lines(facts.content),
        f"- Nothing else in the project is yours to build. If the job needs something these rules don't state, "
        f"don't decide it: turn it in as an open item (`ASK USER: ...` or `RESEARCH: ...`).",
        f"- When the job is done, report it to the planning server under task {task.id} (that is your turn-in; "
        "the planner reviews it, and you can't mark it done):",
        f'  planning content add {task.id} --tags <tag> --text "... [ref:start-end]"',
        "",
        f'Details about the in-progress project "{project.title}" that may be relevant to your job '
        "(other people's work; for your information only):",
        *ancestor_lines(facts.ancestors),
        "",
        "COMMANDS:",
        "- " + CLAIM_TAGS,
        "- " + EVIDENCE,
        "Rules for writing content: `planning guidance worker`"])


def trade2_layout(tree, refs, task_id) -> str:
    """trade + craft vs scope: like a concrete pourer, HOW you do the job is yours (tools, technique); WHAT the job
    produces is set by the rules. Choices other people's work depends on: make them, and flag them in the turn-in."""
    from planning_system.server.domain.session_brief.brief_facts import BriefFactsReader
    facts = BriefFactsReader(tree, refs).read(task_id, (), with_user_quotes=False)
    task, project = facts.node, facts.project
    job = task.title.lower()
    return "\n".join([
        f'{task.summary.strip()} This is for the in-progress project "{project.title}".',
        f"YOU ONLY DO THIS ONE JOB ({job}), PER THESE RULES:",
        *content_lines(facts.content),
        "",
        "How to work:",
        f"- Do the job itself: produce the {job}. How you do it is your craft and your call (tools, language "
        "idioms, internal structure, tests).",
        "- What the job must produce is set by the rules above. Don't change it, and don't add features.",
        "- Nothing else in the project is yours to build, even if the details below describe it.",
        "- If you have to choose something other people's work will depend on (for example the name and shape of "
        "what you expose, or where it lives), make a sensible choice, do the job, and list that choice in your "
        "turn-in as an open item starting `VERIFY WITH USER:`.",
        f"- When the job is done, hand it over: report it to the planning server under task {task.id}. Say what "
        "you built, where it is, how you checked it, and cite the rules' quotes. The planner reviews it; you can't "
        "mark it done.",
        f'  planning content add {task.id} --tags <tag> --text "... [ref:start-end]"',
        "",
        f'Details about the in-progress project "{project.title}" that may be relevant to your job '
        "(other people's work; for your information only):",
        *ancestor_lines(facts.ancestors),
        "",
        "COMMANDS:",
        "- " + CLAIM_TAGS,
        "- " + EVIDENCE,
        "Rules for writing content: `planning guidance worker`"])


def trade3_layout(tree, refs, task_id) -> str:
    """trade2 + a turn-in that can't be claimed without doing it: the job ends only when `planning content add`
    returns a reference id, and the final message quotes it."""
    text = trade2_layout(tree, refs, task_id)
    from planning_system.server.domain.session_brief.brief_facts import BriefFactsReader
    task = BriefFactsReader(tree, refs).read(task_id, (), with_user_quotes=False).node
    old = (f"- When the job is done, hand it over: report it to the planning server under task {task.id}. Say what "
           "you built, where it is, how you checked it, and cite the rules' quotes. The planner reviews it; you can't "
           "mark it done.")
    new = (f"- The job is not finished until it is handed over: run `planning content add {task.id} ...` saying what "
           "you built, where it is, how you checked it, and citing the rules' quotes. That command returns a "
           "reference id; your final message must quote that id. No id means not handed over, whatever you built. "
           "The planner reviews it; you can't mark it done.")
    if old not in text:
        raise SystemExit("trade3: trade2 turn-in line not found")
    return text.replace(old, new)


def trade4_layout(tree, refs, task_id) -> str:
    """trade3 + evidence for the turn-in (maze test: workers stated 'tests pass' / commits without citing the test
    run, so reviewers failed them and the planner deleted the facts): save the test run's output to a file, load it
    with `planning load`, cite its lines with `planning cite`, and put that citation on every claim about the work."""
    text = trade3_layout(tree, refs, task_id)
    anchor = "  planning content add"
    evidence = ("- Evidence for your turn-in: every claim about your work (tests pass, files written, what you "
                "checked) needs a citation. Save the test run's output to a file, `planning load <file>`, then "
                "`planning cite <reader-id> <start> <end>` the lines that show the result, and put that "
                "[ref:start-end] after the claim. A claim with no citation will fail review.\n")
    index = text.index(anchor)
    return text[:index] + evidence + text[index:]


def score_evidence(directory: Path) -> dict:
    """Did the turn-in cite loaded evidence? (a `planning cite` call, and a content add text with a ref-d citation)"""
    calls = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()] \
        if (directory / "calls.jsonl").exists() else []
    loaded = any(c[:1] == ["load"] for c in calls)
    cited = any(c[:1] == ["cite"] for c in calls)
    turn_in_text = " ".join(" ".join(c) for c in calls if c[:2] == ["content", "add"])
    return {"loaded": loaded, "cited": cited, "turn_in_cites_evidence": "[ref-d" in turn_in_text}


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
    brief, _, rules = prompt.partition("\n\n<<GUIDANCE>>\n\n")
    (directory / "brief.md").write_text(brief)
    (directory / "guidance.md").write_text(rules)
    prompt = f"{brief}\n\n{rules}"
    env = {**os.environ, "PATH": f"{directory / 'bin'}:{os.environ['PATH']}", "FAKE_ROOT": str(directory)}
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
    return {"variant": f"worker_{variant}", "run": index, **score(directory, task_id), **score_evidence(directory),
            "final": final[:500], "seconds": round(time.time() - start, 1)}


def main():
    variants = sys.argv[1].split(",")
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    tree, refs, task = world()
    writer = SessionBriefWriter(tree, refs)
    briefs = {"new": writer.brief(task.id, WORKER, ()).text, "old": old_layout(tree, refs, task.id),
              "trade": trade_layout(tree, refs, task.id), "trade2": trade2_layout(tree, refs, task.id)}
    (HERE / "variants" / "worker_trade.md").write_text(briefs["trade"])
    (HERE / "variants" / "worker_trade2.md").write_text(briefs["trade2"])
    briefs["trade3"] = trade3_layout(tree, refs, task.id)
    (HERE / "variants" / "worker_trade3.md").write_text(briefs["trade3"])
    briefs["trade4"] = trade4_layout(tree, refs, task.id)
    (HERE / "variants" / "worker_trade4.md").write_text(briefs["trade4"])
    rules = worker_guidance()
    (HERE / "variants" / "worker_new.md").write_text(briefs["new"])
    (HERE / "variants" / "worker_old.md").write_text(briefs["old"])
    jobs = [(v, i, f"{briefs[v]}\n\n<<GUIDANCE>>\n\n{rules}", task.id) for v in variants for i in range(1, runs + 1)]
    with (HERE / "results_worker.jsonl").open("a") as out, ThreadPoolExecutor(5) as pool:
        for row in pool.map(lambda job: run_one(*job), jobs):
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(row["variant"], row["run"], row["outcome"], row["overbuilt_with"], "turned_in", row["turned_in"],
                  "evidence", row["turn_in_cites_evidence"], row["files"][:6], row["seconds"], flush=True)


if __name__ == "__main__":
    main()
