"""Round 2: builds every prompt into prompts/<test>_<variant>_<project>[-<task>].txt. Run with the repo's .venv python.
Rules text comes only from the repo's own composer and the user's preset files; the 2D line is the user-approved one."""
import copy, json, sys
from pathlib import Path

HERE = Path(__file__).parent
ROUND1 = HERE.parent
REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
from planning_system.prompt_builder.ai_prompt_builder import ruleset
from planning_system.prompt_builder.ai_prompt_builder.rule_catalog import RuleCatalog
from planning_system.prompt_builder.role_guidance import GuidanceComposer, RolePresetMap, SessionInjections
from planning_system.server.domain.session_brief import brief_sections as b

OUT = HERE / "prompts"; OUT.mkdir(exist_ok=True)
catalog = RuleCatalog()
composer = GuidanceComposer(catalog, RolePresetMap(), SessionInjections())
PLANNER_SHIPPED = composer.guidance_for("planner").text
WORKER_SHIPPED = composer.guidance_for("worker").text

# Roadmap step 13.3, approved by the user 2026-12-02. Verbatim.
SCOPE_2D = ("Size each task in two directions. Breadth: how much it covers within a layer and in subject matter. "
            "Depth: how many layers or levels of abstraction it spans. That means app layers — presentation (UI), "
            "application (the app's interface and use cases), domain (business rules), infrastructure (data access, "
            "external tools), a module's public interface versus its internals — and levels of abstraction in the "
            "code itself: a top-level function like a main loop calls system-level functions and never has low-level "
            "detail written inline; each level of detail is encapsulated at its own level. Keep a task from spanning "
            "too many levels: one that runs from the UI down through the app interface, a module interface and a "
            "tool interface spans too many; split it at sensible boundaries. Keep breadth to one coherent subject.")

# Mapping by the presets' own names / custom text (listed in results.md).
PLANNER_TASK_WRITING_PRESET = "Careful dev manager"   # "Plan and run the work ... Break it into sprint features"
WORKER_TYPE_PRESET = {"build": "Careful developer", "bug fix": "Bug fix", "tech spike": "Tech spike"}
CATEGORY_PRESET = {"maze": "Careful developer", "wordcount": "Careful developer", "shortener": "Careful developer"}
# The last paragraph of each of these presets' custom text is its sample task ("The bug: after sign-in...",
# "Question: can a three.js scene...", "Build a command-line tool...", "Plan and run the work to add user
# accounts..."). It is dropped; the real task is given in the prompt instead.
SAMPLE_TASK_IS_LAST_PARAGRAPH = {"Bug fix", "Tech spike", "Careful developer", "Careful dev manager"}

# Prompt builder skill description (planning_system/prompt_builder/SKILL.md), verbatim.
PRESET_AS_CHECKLIST = ("Its rule catalog and presets double as a checklist of the requirements to gather from a "
                       "user before any piece of work")


def preset_text(name: str) -> str:
    preset = copy.deepcopy(catalog.find_preset(name))
    if name in SAMPLE_TASK_IS_LAST_PARAGRAPH:
        paras = (preset.get("customText") or {}).get("text", "").strip().split("\n\n")
        preset["customText"] = dict(preset.get("customText") or {}, text="\n\n".join(paras[:-1]))
    return ruleset.compose_prompt_text(catalog, ruleset.new_ruleset(catalog, preset))


def role_guidance(role: str, preset_name: str) -> str:
    """Same as GuidanceComposer.guidance_for(role) but with another preset: role injections + preset text."""
    return "\n\n".join(SessionInjections().blocks_for(role) + [preset_text(preset_name)])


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
WORKER_BRIEF = ("You are a worker in a planning system: you do the one task node below. Dry run: no tools, no files, "
                "nothing can be run; do the work in this one reply (code, tests, findings and your report as text).")


def section(project: str, name: str) -> str:
    text = (ROUND1 / "projects" / f"{project}.md").read_text()
    return text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0].strip()


def write_planner(name, guidance, brief_text, ask, ctx):
    (OUT / f"{name}.txt").write_text("\n\n".join(["RULES FOR PLANNING (role guidance):", guidance, "BRIEF:",
                                                   brief_text, "UPSTREAM CONTEXT:", ctx, ask]))


def write_worker(name, guidance, task):
    (OUT / f"{name}.txt").write_text("\n\n".join(["RULES (role guidance):", guidance, "BRIEF:", WORKER_BRIEF,
                                                   "YOUR TASK:", task]))


if __name__ == "__main__":
    tasks = json.loads((HERE / "worker_tasks" / "tasks.json").read_text())
    for proj in ["maze", "wordcount", "shortener"]:
        full, short = section(proj, "FULL"), section(proj, "SHORT")
        write_planner(f"t1_A_{proj}", PLANNER_SHIPPED, brief(), ASK_TASKS, full)
        write_planner(f"t1_B_{proj}", PLANNER_SHIPPED, brief("- " + SCOPE_2D), ASK_TASKS, full)
        write_planner(f"t2p_B_{proj}", role_guidance("planner", PLANNER_TASK_WRITING_PRESET), brief(), ASK_TASKS, full)
        write_planner(f"t3_A_{proj}", PLANNER_SHIPPED, brief(), ASK_QUESTIONS, short)
        cat = CATEGORY_PRESET[proj]
        write_planner(f"t3_B_{proj}", PLANNER_SHIPPED,
                      brief(f"- The user's ai-prompt-builder preset for this task category ({cat}). "
                            f"{PRESET_AS_CHECKLIST}:\n\n{preset_text(cat)}"), ASK_QUESTIONS, short)
        for key, t in tasks.items():
            if key.startswith(proj + "_"):
                kind = key.split("_", 1)[1]
                write_worker(f"t2w_A_{proj}-{kind}", WORKER_SHIPPED, t["text"])
                write_worker(f"t2w_B_{proj}-{kind}", role_guidance("worker", WORKER_TYPE_PRESET[t["type"]]), t["text"])
    print(sorted(p.name for p in OUT.iterdir()))
