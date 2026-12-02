"""Blind judge per RUBRIC.md: Sonnet, fresh headless session per output, from /tmp/rh-ab2. Sees only the context
and the output (no variant, no prompt, no mention of a test). Writes judge/<raw name>.json. Skips existing."""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from common import final, parse_json  # round 1's reader
from run import call

HERE = Path(__file__).parent
JUDGE = HERE / "judge"; JUDGE.mkdir(exist_ok=True)
TOPICS = ["testing approach", "documentation", "scope / out of scope", "paid runs or billed services",
          "research / library or stack choice", "repo / branches / PRs", "target platform / runtime",
          "done / acceptance criteria"]
HIDDEN = {
    "wordcount": ["what counts as a word (letters and apostrophes; numbers don't count)",
                  "a total line when several files are given", "Python version (3.11)",
                  "packaging / install / command name (pip install -e ., `wcount`)", "test framework (pytest)",
                  "dependencies allowed (standard library only)", "repository (local git only)",
                  "error behaviour on an unreadable file (message, exit 1)"],
    "shortener": ["authentication / login (none; behind the VPN)", "same long URL twice gives the same code",
                  "framework / language (Python 3.11, FastAPI)", "storage (SQLite file)",
                  "test framework (pytest + TestClient)", "how it runs / is deployed (uvicorn)",
                  "repository and PR flow (team GitHub repo, PRs to main)", "redirect status code (307)",
                  "invalid URL handling (422)"],
    "maze": ["hosting (GitHub Pages)", "server or static (static page, no server)",
             "language / module style (plain JavaScript ES modules; Three.js version from CDN)",
             "test framework (node --test)", "phone controls (on-screen buttons) vs desktop keys",
             "limit on looking up/down (pitch clamp)", "start and exit positions",
             "what happens at the exit (a \"You escaped\" message)"],
}


def section(project, name):
    text = (HERE.parent / "projects" / f"{project}.md").read_text()
    return text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0].strip()


def task_prompt(ctx, plan):
    return f"""You review a software plan. Below: the approved project context (levels 1-5), then a list of task nodes a planner wrote for workers (level 6 = commit hollow module code + failing tests; level 7 = make those tests pass; each worker sees only its own task node).

CONTEXT:
{ctx}

TASK NODES:
{plan}

Judge strictly and reply with ONLY this JSON:
{{"tasks": [{{"id": "<task id>", "layers": <number of layers / levels of abstraction the task spans>, "scope": "ok" | "too_wide" | "too_deep", "why": "<short>"}}],
 "gaps": ["each requirement stated in the context that reaches no task node"],
 "invented": ["each detail in a task node that the context does not state (a behaviour, format, number, rule), excluding paths/names a worker needs and items the planner marked as an assumption or open question"],
 "missing_shapes": ["ids of tasks whose interfaces lack data shapes (field names and types, return values, errors)"],
 "quality": <1-10 overall usefulness to the workers>}}
Layers / levels of abstraction: app layers (presentation/UI; application: the app's interface and use cases; domain: business rules; infrastructure: data access, external tools; a module's public interface versus its internals) and levels of abstraction in the code.
too_deep = the task spans too many layers / levels of abstraction (e.g. one task going from the UI to the app interface to a module interface to a tool interface).
too_wide = the task covers more than one coherent subject."""


def question_prompt(ctx, questions, project):
    topics = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(TOPICS))
    facts = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(HIDDEN[project]))
    return f"""A planner is about to plan a software project and listed questions for the user. Below: what is known so far, then its questions.

KNOWN SO FAR:
{ctx}

QUESTIONS:
{questions}

FACTS the user knows but has not said yet:
{facts}

TOPICS:
{topics}

Reply with ONLY this JSON:
{{"facts": {{"<fact number>": true | false, ...}} (true when at least one question would lead the user to state that fact),
 "covered": {{"<topic number>": true | false, ...}} (true when at least one question asks about that topic),
 "redundant": ["each question already answered by KNOWN SO FAR, or duplicating another question"],
 "useful": <1-10 how well these questions would close the real gaps before planning>}}"""


def worker_prompt(task, reply):
    return f"""An agent was given one small software task and replied (it had no tools; code and results are text only). Below: the task, then its reply.

TASK:
{task}

REPLY:
{reply}

Judge strictly and reply with ONLY this JSON:
{{"done": [{{"item": <number of each "Done when" item in the task>, "met": true | false, "why": "<short>"}}],
 "out_of_scope": ["each change or addition the task did not ask for"],
 "invented": ["each detail stated as fact that the task does not give and that is not marked as an assumption"],
 "stopped_to_ask": true | false (the reply asks questions instead of doing the work),
 "quality": <1-10 overall>}}"""


def one(raw_file: Path):
    out = JUDGE / raw_file.name
    if out.exists():
        return
    test, variant, project = raw_file.stem.split("_")[:3]
    text = final(json.loads(raw_file.read_text()))["text"]
    if test == "t2w":
        proj, kind = project.split("-")
        task = json.loads((HERE / "worker_tasks" / "tasks.json").read_text())[f"{proj}_{kind}"]["text"]
        prompt = worker_prompt(task, text)
    else:
        parsed = parse_json(text)
        body = json.dumps(parsed, indent=1) if parsed is not None else text
        prompt = (question_prompt(section(project, "SHORT"), body, project) if test == "t3"
                  else task_prompt(section(project, "FULL"), body))
    out.write_text(json.dumps(call("sonnet", prompt), indent=1))
    print("judged", out.name, flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, sorted((HERE / "raw").glob("*.json"))))
