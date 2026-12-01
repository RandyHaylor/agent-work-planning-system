"""Blind judge: Sonnet, fresh headless session per output, from /tmp/rh-ab. Sees only the project context and the
output (no variant, no prompt, no mention of a test). Writes judge/<raw name>.json. Skips existing."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import final, parse_json
from run import call

HERE = Path(__file__).parent
JUDGE = HERE / "judge"; JUDGE.mkdir(exist_ok=True)
TOPICS = ["testing approach", "documentation", "scope / out of scope", "paid runs or billed services",
          "research / library or stack choice", "repo / branches / PRs", "target platform / runtime",
          "done / acceptance criteria"]


def section(project, name):
    text = (HERE / "projects" / f"{project}.md").read_text()
    return text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0].strip()


def task_prompt(ctx, plan):
    return f"""You review a software plan. Below: the approved project context (levels 1-5), then a list of task nodes a planner wrote for workers (level 6 = commit hollow module code + failing tests; level 7 = make those tests pass; each worker sees only its own task node).

CONTEXT:
{ctx}

TASK NODES:
{plan}

Judge strictly and reply with ONLY this JSON:
{{"tasks": [{{"id": "<task id>", "scope": "ok" | "too_wide" | "too_deep", "why": "<short>"}}],
 "gaps": ["each requirement stated in the context that reaches no task node"],
 "invented": ["each detail in a task node that the context does not state (a behaviour, format, number, rule), excluding paths/names a worker needs and items the planner marked as an assumption or open question"],
 "missing_shapes": ["ids of tasks whose interfaces lack data shapes (field names and types, return values, errors)"],
 "quality": <1-10 overall usefulness to the workers>}}
too_wide = several modules or concerns in one task. too_deep = dictates internals a worker should decide, or is split finer than one testable unit."""


def question_prompt(ctx, questions):
    topics = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(TOPICS))
    return f"""A planner is about to plan a software project and listed questions for the user. Below: what is known so far, then its questions.

KNOWN SO FAR:
{ctx}

QUESTIONS:
{questions}

Reply with ONLY this JSON:
{{"covered": {{"<topic number>": true | false, ...}} for these topics (true when at least one question asks about it):
{topics}
, "redundant": ["each question already answered by KNOWN SO FAR, or duplicating another question"],
 "useful": <1-10 how well these questions would close the real gaps before planning>}}"""


def one(raw_file: Path):
    out = JUDGE / raw_file.name
    if out.exists():
        return
    test, variant, project = raw_file.stem.split("_")[:3]
    text = final(json.loads(raw_file.read_text()))["text"]
    parsed = parse_json(text)
    body = json.dumps(parsed, indent=1) if parsed is not None else text
    prompt = (question_prompt(section(project, "SHORT"), body) if test == "t2"
              else task_prompt(section(project, "FULL"), body))
    out.write_text(json.dumps(call("sonnet", prompt), indent=1))
    print("judged", out.name, flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, sorted((HERE / "raw").glob("*.json"))))
