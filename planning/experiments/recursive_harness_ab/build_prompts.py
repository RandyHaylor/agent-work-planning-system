"""Builds every prompt variant into prompts/<test>_<variant>_<project>.txt. Run with the repo's .venv python.
Shipped text comes from the repo's own code (guidance composer + brief sections); only the one variable changes."""
import copy, json, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from planning_system.prompt_builder.ai_prompt_builder import ruleset
from planning_system.prompt_builder.ai_prompt_builder.rule_catalog import RuleCatalog
from planning_system.prompt_builder.role_guidance import GuidanceComposer, RolePresetMap, SessionInjections
from planning_system.server.domain.session_brief import brief_sections as b

HERE = Path(__file__).parent
OUT = HERE / "prompts"; OUT.mkdir(exist_ok=True)
catalog = RuleCatalog()
SHIPPED = GuidanceComposer(catalog, RolePresetMap(), SessionInjections()).guidance_for("planner").text

# Test 1, variant B: the user's untested idea, drafted from recursive-learning-harness.txt line 60.
SCOPE_2D = ("- Scope in two dimensions (the user's idea, untested): every task has a breadth, how much of the spread of "
            "the work it handles (how many modules, features or files), and a depth, which levels of abstraction or "
            "detail it goes into (interface, internal logic, low-level details). Decide both for each task and keep "
            "the task inside them. Avoid tasks too wide (several modules or concerns in one task) and tasks too deep "
            "(dictating internals the worker should decide, or split finer than one testable unit).")

# Test 3, variant B: only the rules for the detected task type "write level 6/7 task nodes".
TASK_TYPE_CATEGORIES = {"planning-process-levels", "planning-module-design", "adding-details", "existing-solutions",
                        "scope", "structure", "work-chunks", "testing", "parallel-work"}
TASK_TYPE_INJECTIONS = {"server-is-the-source-of-truth", "do-not-add-or-change-details", "suggest-parallel-work"}

# Test 2, variant B: requirement checklist for the task category "software build", from the catalog.
CHECKLIST_CATEGORIES = ["requirements-to-gather", "source-of-truth", "existing-solutions", "scope", "testing",
                        "documentation", "billed-runs", "repo", "prs", "naming", "design-patterns", "modularity",
                        "structure", "work-chunks", "parallel-work"]


def focused_guidance() -> str:
    preset = copy.deepcopy(catalog.find_preset("Planner"))
    for e in preset["entries"]:
        e["enabled"] = e["enabled"] and e["categoryId"] in TASK_TYPE_CATEGORIES
    rules = ruleset.compose_prompt_text(catalog, ruleset.new_ruleset(catalog, preset))
    inj = json.loads((REPO / "planning_system/prompt_builder/data/session-injections.json").read_text())["injections"]
    blocks = [i["text"] for i in inj if i["id"] in TASK_TYPE_INJECTIONS]
    return "\n\n".join(blocks + [rules])


def checklist() -> str:
    cats = {c["categoryId"]: c for c in json.loads(
        (REPO / "planning_system/prompt_builder/data/rule-categories.json").read_text())["categories"]}
    lines = ["REQUIREMENT CHECKLIST for this task category (software build), from the ai-prompt-builder catalog. "
             "Before writing, have the user's answer (or a cited source) for each item that applies; the options "
             "are examples of possible answers:"]
    for cid in CHECKLIST_CATEGORIES:
        c = cats[cid]
        lines.append(f"- {c['categoryName']}: " + " / ".join(o["shortName"] for o in c["options"]))
    return "\n".join(lines)


def brief(extra: str = "") -> str:
    return "\n".join([
        "You are the planner of a software project in a planning system. You do not write or run application code; "
        "software is built later by worker agents from task nodes the planner creates.",
        "- " + b.DESIGN, "- " + b.PACING,
        "- A worker sees only its own task node's content and one-line summaries of the levels above. So every task "
        "node you create must itself carry each requirement and decision its worker needs (controls, libraries, how "
        "pieces connect, what done looks like); anything you leave on a higher node never reaches the worker. Plan a "
        "task for joining the pieces into the working whole.",
        "- " + b.TASK_LEVELS,
    ] + ([extra] if extra else []))


ASK_TASKS = ("YOUR TASK NOW (dry run: no tools, no planning server; answer in this one reply): levels 1-5 below are "
             "approved. Write the level 6 and level 7 task nodes. Output ONLY a JSON array, no prose; each item: "
             '{"id": "T1", "level": 6 or 7, "title": "...", "goal": "...", "contents": ["each requirement or '
             'decision the worker needs"], "interfaces": "...", "test_command": "...", "depends_on": ["T.."]}.')
ASK_QUESTIONS = ("YOUR TASK NOW (dry run: no tools, no planning server; answer in this one reply): only levels 1-2 "
                 "below exist. Before writing any further level or task node, list every question you would ask the "
                 "user. Output ONLY a JSON array of question strings, no prose.")


def section(project: str, name: str) -> str:
    text = (HERE / "projects" / f"{project}.md").read_text()
    return text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0].strip()


def write(name, guidance, brief_text, ask, ctx):
    p = "\n\n".join(["RULES FOR PLANNING (role guidance):", guidance, "BRIEF:", brief_text,
                     "UPSTREAM CONTEXT:", ctx, ask])
    (OUT / f"{name}.txt").write_text(p)


for proj in ["maze", "wordcount", "shortener"]:
    full, short = section(proj, "FULL"), section(proj, "SHORT")
    write(f"t13_A_{proj}", SHIPPED, brief(), ASK_TASKS, full)          # shared A for tests 1 and 3
    write(f"t1_B_{proj}", SHIPPED, brief(SCOPE_2D), ASK_TASKS, full)
    write(f"t3_B_{proj}", focused_guidance(), brief(), ASK_TASKS, full)
    write(f"t2_A_{proj}", SHIPPED, brief(), ASK_QUESTIONS, short)
    write(f"t2_B_{proj}", SHIPPED, brief(checklist()), ASK_QUESTIONS, short)
print(sorted(p.name for p in OUT.iterdir()))
