"""Runs every prompt N times with Haiku (headless `claude -p`, no tools, no settings) from /tmp/rh-ab2, outside the repo.
Usage: run.py [N_RUNS] [name-filter]. Skips runs already saved in raw/."""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
RAW = HERE / "raw"; RAW.mkdir(exist_ok=True)
CWD = Path("/tmp/rh-ab2"); CWD.mkdir(exist_ok=True)


def call(model: str, prompt: str) -> dict:
    r = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--setting-sources", "",
                        "--output-format", "json"], input=prompt, capture_output=True, text=True, cwd=CWD, timeout=900)
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"error": r.stdout[-2000:] + r.stderr[-2000:]}


def one(job):
    prompt_file, i = job
    out = RAW / f"{prompt_file.stem}_r{i}.json"
    if out.exists():
        return
    out.write_text(json.dumps(call("haiku", prompt_file.read_text()), indent=1))
    print("done", out.name, flush=True)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    flt = sys.argv[2] if len(sys.argv) > 2 else ""
    jobs = [(p, i) for p in sorted((HERE / "prompts").glob("*.txt")) if flt in p.name for i in range(1, n + 1)]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, jobs))
