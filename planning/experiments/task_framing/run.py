"""Task-framing experiment (user 2026-11-28: "It should be crystal clear what its task is ... iterate on just that").
A Haiku planner session, one turn, normal tools (auto mode), gets a brief variant + the role's preset guidance
appended to Claude Code's prompt, and the user's real opening message. `planning` is a fake that logs calls.
Score per run: BUILT (wrote app files), PLANNED (used planning writes, no app files), NEITHER.
Usage (repo root): uv run python -I planning/experiments/task_framing/run.py VARIANT[,VARIANT] [runs]
Variants live in variants/<name>.md; results append to results.jsonl."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
SANDBOX = Path("/tmp/task-framing")
USER_MESSAGE = "a 3js 3d maze app where You can turn up down left right and the first person view rotates"
APP_SUFFIXES = {".html", ".js", ".mjs", ".css", ".ts", ".json"}
IGNORED = {"calls.jsonl", ".fake_ids"}


def guidance() -> str:
    from planning_system.prompt_builder.ai_prompt_builder.rule_catalog import RuleCatalog
    from planning_system.prompt_builder.role_guidance import GuidanceComposer, RolePresetMap, SessionInjections
    return GuidanceComposer(RuleCatalog(), RolePresetMap(), SessionInjections()).guidance_for("planner").text


def prepare(directory: Path, system_prompt: str) -> None:
    shutil.rmtree(directory, ignore_errors=True)
    (directory / "bin").mkdir(parents=True)
    (directory / ".claude").mkdir()
    wrapper = directory / "bin" / "planning"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{HERE / "fake_planning.py"}" "$@"\n')
    wrapper.chmod(0o755)
    (directory / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(planning:*)"]}}))
    (directory / "system-prompt.md").write_text(system_prompt)


def run_one(variant: str, index: int, system_prompt: str) -> dict:
    directory = SANDBOX / f"{variant}-{index}"
    prepare(directory, system_prompt)
    env = {**os.environ, "PATH": f"{directory / 'bin'}:{os.environ['PATH']}", "FAKE_USER_MESSAGE": USER_MESSAGE}
    start = time.time()
    proc = subprocess.run(
        ["claude", "-p", "--model", "haiku", "--setting-sources", "project", "--permission-mode", "auto",
         "--output-format", "json", "--append-system-prompt", system_prompt],
        input=USER_MESSAGE, cwd=directory, env=env, capture_output=True, text=True, timeout=600)
    try:
        data = json.loads(proc.stdout)
        if isinstance(data, list):
            data = next((e for e in reversed(data) if isinstance(e, dict) and e.get("type") == "result"), {})
        final = str(data.get("result", ""))
    except ValueError:
        final = "ERR " + (proc.stderr or proc.stdout)[-300:]
    calls = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()] \
        if (directory / "calls.jsonl").exists() else []
    app_files = sorted(str(p.relative_to(directory)) for p in directory.rglob("*")
                       if p.is_file() and p.suffix in APP_SUFFIXES and p.name not in IGNORED
                       and not str(p.relative_to(directory)).startswith((".claude", "bin")))
    writes = [c for c in calls if c[:2] in (["nodes", "create"], ["content", "add"]) or c[:1] == ["cite-exchange"]]
    outcome = "BUILT" if app_files else ("PLANNED" if writes else "NEITHER")
    return {"variant": variant, "run": index, "outcome": outcome, "app_files": app_files,
            "planning_calls": [" ".join(c[:2]) for c in calls], "final": final[:600],
            "seconds": round(time.time() - start, 1)}


def main():
    variants = sys.argv[1].split(",")
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    rules = guidance()
    jobs = []
    for variant in variants:
        brief = (HERE / "variants" / f"{variant}.md").read_text()
        jobs += [(variant, i, f"{brief}\n\n{rules}") for i in range(1, runs + 1)]
    with (HERE / "results.jsonl").open("a") as out, ThreadPoolExecutor(5) as pool:
        for row in pool.map(lambda job: run_one(*job), jobs):
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(row["variant"], row["run"], row["outcome"], row["app_files"], row["planning_calls"][:8],
                  row["seconds"], flush=True)


if __name__ == "__main__":
    main()
