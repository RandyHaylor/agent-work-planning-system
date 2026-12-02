"""Blind judge (Sonnet, one fresh call per run): too wide / too deep per the user's definitions, gaps, invented
details, over the run's task nodes. It sees only the task nodes' text and the user's facts, not the arm.
Usage: .venv/bin/python judge.py RUN [RUN ...]  -> ../out/<run>/judge.json"""
import json
import os
import re
import sys
import uuid

from common import ROUND, WORK_ROOT, claude_turn

OUT = ROUND / "out"
FACTS = (ROUND / "answer_sheet.md").read_text().split("HOW TO ANSWER:")[0].split("FACTS", 1)[1]
SCOPE = ("Size each task in two directions. Breadth: how much it covers within a layer and in subject matter. Depth: "
         "how many layers or levels of abstraction it spans. That means app layers — presentation (UI), application "
         "(the app's interface and use cases), domain (business rules), infrastructure (data access, external tools), "
         "a module's public interface versus its internals — and levels of abstraction in the code itself: a "
         "top-level function like a main loop calls system-level functions and never has low-level detail written "
         "inline; each level of detail is encapsulated at its own level. Keep a task from spanning too many levels: "
         "one that runs from the UI down through the app interface, a module interface and a tool interface spans "
         "too many; split it at sensible boundaries. Keep breadth to one coherent subject.")
USER_DEF = ('The user: "a 2d look means broad in terms of scope in current level of abstraction/app layers/etc and what '
            'it touches subject wise, but the depth means how many layers/levels of abstraction does it involve? is it '
            'going from ui to app interface to server to module interface to tool interface all in one task? that\'s '
            'way too much."')


def text_of(content) -> str:
    items = content if isinstance(content, list) else (content.get("items", []) if isinstance(content, dict) else [])
    return "\n".join(f"  - [{i.get('type') or 'proposal'}] {i.get('text', '')}" for i in items
                     if isinstance(i, dict) and i.get("state", "open") not in ("withdrawn",))[:4000]


def task_nodes(tree: dict) -> list[dict]:
    out = []
    for nid, n in tree["nodes"].items():
        node = n["node"] if isinstance(n["node"], dict) else {}
        labels = node.get("labels") or []
        if n["depth"] == 0 or "review" in labels:
            continue
        out.append({"id": nid, "depth": n["depth"], "title": node.get("title"), "goal": node.get("goal_statement")
                    or node.get("goal"), "summary": node.get("summary") or node.get("context_summary"),
                    "items": text_of(n["content"]), "has_children": any(m["parent"] == int(nid) or str(m["parent"]) == nid
                                                                         for m in tree["nodes"].values())})
    return out


PROMPT = """You judge a plan for a small software project. Below: the user's facts, then the plan's nodes (each a unit of work; a node with children was split, its children carry the work).

Definitions (the user's):
{scope}
{user_def}
A LEAF node is one with has_children=false: that is a task a worker does.

USER FACTS:
{facts}

NODES:
{nodes}

Return ONLY JSON:
{{"leaves": [{{"id": "<id>", "layers": <int, how many app layers/levels of abstraction the task spans>, "too_deep": <bool>, "too_wide": <bool>, "why": "<short>"}}],
 "gaps": ["<a user fact that no node's text carries>"],
 "invented": ["<a specific detail in a node that no user fact supports and that is not a routine engineering choice>"],
 "quality": <1-10, how well a team could build exactly what the user asked from these nodes>}}"""


def judge(run: str) -> dict:
    tree = json.loads((OUT / run / "tree.json").read_text())
    nodes = task_nodes(tree)
    if not nodes:
        res = {"leaves": [], "gaps": ["(no task nodes)"], "invented": [], "quality": 0, "no_nodes": True}
    else:
        body = json.dumps(nodes, indent=1)[:60000]
        jdir = WORK_ROOT / "judge"
        jdir.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PLANNING_") and k != "CLAUDECODE"}
        r = claude_turn(jdir, PROMPT.format(scope=SCOPE, user_def=USER_DEF, facts=FACTS, nodes=body),
                        session_id=str(uuid.uuid4()), resume=False, env=env, model="sonnet",
                        extra=["--tools", "", "--setting-sources", ""], timeout=600)
        m = re.search(r"\{.*\}", r.get("result") or "", re.S)
        res = json.loads(m.group(0)) if m else {"parse_error": (r.get("result") or "")[:2000]}
    (OUT / run / "judge.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    for name in sys.argv[1:]:
        print(name, json.dumps(judge(name))[:400])
