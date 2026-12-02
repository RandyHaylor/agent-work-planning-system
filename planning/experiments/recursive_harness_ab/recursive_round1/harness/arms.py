"""The two arms. A: the shipped planner walks levels 1-7 itself. B: recursive mode (root planner gathers requirements
and splits once; every node below gets its own session that decides DO or SPLIT; DO nodes get the real worker).
Both: the same scripted test user, Haiku everywhere, the same server, review loops and caps."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from common import HERE, PlanningError, Run, claude_turn, new_session_id, test_user_reply

OPENING = ("I want a command line tool that counts words in text files, like wc but smarter. "
           "I want the top 10 most common words too. Ignore case.")
DEPTH_CAP = 4
MAX_ROOT_TURNS = 40
STOP = {"flag": False}           # set by the budget monitor


def harness_note(run: Run) -> str:
    return (
        "SESSION MECHANICS FOR THIS RUN: you run headless. AskUserQuestion is not available: to ask the user, end your "
        "turn with your questions (numbered) or your proposal for approval; your next prompt is the user's reply. It "
        "is captured like any user prompt (`planning client exchanges`, then `planning cite-exchange LOCAL_ID`). "
        f"Work directory: {run.work}. The project's repo: {run.work}/repo (git, branch main, one empty commit). "
        f"Tokens go in {run.work}/tokens/. The project id is {run.project}. The standing review task "
        f"(node {run.review_node}) and two review loops are already running; don't create another. Start workers "
        "with `--model haiku`. When the work is finished (built, merged to main in repo/, its tests passing), end "
        "your final message with the line PROJECT COMPLETE.")


class Clock:
    def __init__(self, minutes: float):
        self.start = time.time()
        self.deadline = self.start + minutes * 60

    def left(self) -> float:
        return self.deadline - time.time()

    def over(self) -> bool:
        return self.left() <= 0 or STOP["flag"]


class RootPlanner:
    """The planner session (both arms) and its conversation with the scripted test user."""

    def __init__(self, run: Run, system_prompt: str, clock: Clock):
        self.run, self.clock = run, clock
        self.sid = new_session_id()
        self.system = system_prompt
        self.started = False
        self.turns = 0
        self.qa: list[dict] = []
        (run.work / "planner-system-prompt.md").write_text(system_prompt)
        self.env = run.client_env(run.planner_token)

    def turn(self, prompt: str) -> str:
        res = claude_turn(self.run.work, prompt, session_id=self.sid, resume=self.started, env=self.env,
                          system_append=None if self.started else self.system,
                          extra=["--setting-sources", "project", "--permission-mode", "acceptEdits",
                                 "--disallowedTools", "AskUserQuestion"],
                          timeout=max(60, min(1800, self.clock.left())), log_file=self.run.log_dir / "planner.jsonl")
        self.started = True
        self.turns += 1
        self.run.log("planner_turn", {"n": self.turns, "timed_out": res.get("timed_out", False),
                                      "tail": (res.get("result") or "")[-600:]})
        return res.get("result") or ""

    def converse(self, first_prompt: str, until: tuple[str, ...]) -> str:
        """Turns until a stop marker, the clock, or the turn cap. The test user answers every turn."""
        msg = self.turn(first_prompt)
        while True:
            hit = next((m for m in until if m in msg), None)
            if hit:
                return hit
            if self.clock.over():
                return "TIME"
            if self.turns >= MAX_ROOT_TURNS:
                return "TURNS"
            reply = test_user_reply(msg)
            self.qa.append({"planner": msg[-3000:], "user": reply})
            self.run.log("test_user", {"q_marks": msg.count("?"), "reply": reply[:1500]})
            msg = self.turn(reply)


# ---------------- arm A ----------------
def arm_a(run: Run, clock: Clock) -> dict:
    brief = run.cli(run.planner_token, "brief", str(run.project), "--role", "planner")["text"]
    guidance = run.cli(run.planner_token, "guidance", "planner")["text"]
    planner = RootPlanner(run, f"{brief}\n\n{guidance}\n\n{harness_note(run)}\n", clock)
    end = planner.converse(OPENING, ("PROJECT COMPLETE",))
    return {"end": end, "planner_turns": planner.turns, "qa": planner.qa, "planner_session": planner.sid}


# ---------------- arm B ----------------
class Recursion:
    def __init__(self, run: Run, clock: Clock, planner: RootPlanner):
        self.run, self.clock, self.planner = run, clock, planner
        self.decisions: list[dict] = []
        self.depth_cap_hits = 0
        self.node_sessions: dict[int, str] = {}       # node -> decision session id (to resume for gap fixes)
        self.node_tpl = (HERE / "recursive_brief_node.md").read_text()
        self.merged: list[str] = []
        self.escalations = 0
        self.gap_refusals = 0
        self.workers = 0

    # -- tree helpers --
    def children(self, node: int) -> list[dict]:
        kids = self.run.cli(self.run.planner_token, "nodes", "children", str(node))
        kids = kids if isinstance(kids, list) else kids.get("children", kids.get("nodes", []))
        return [k for k in kids if k["id"] != self.run.review_node and "review" not in (k.get("labels") or [])
                and not _is_supplementary(k)]

    def ordered(self, kids: list[dict]) -> list[dict]:
        done, out, pending = set(), [], list(kids)
        ids = {k["id"] for k in kids}
        for _ in range(len(kids) + 1):
            for k in list(pending):
                deps = [d for d in (k.get("depends_on") or []) if d in ids]
                if all(d in done for d in deps):
                    out.append(k)
                    done.add(k["id"])
                    pending.remove(k)
        return out + pending

    def wait_reviews(self, max_s: float = 900) -> list:
        end = time.time() + max_s
        while time.time() < end and not self.clock.over():
            rows = self.run.cli(self.run.planner_token, "review", "list", "--project", str(self.run.project), ok=False)
            rows = rows if isinstance(rows, list) else (rows.get("reviews", []) if isinstance(rows, dict) else [])
            open_ = [r for r in rows if r.get("status") in ("pending", "taken")]
            if not open_:
                return [r for r in rows if r.get("status") == "failed"]
            time.sleep(10)
        return []

    def handle_escalations(self) -> None:
        drafts = self.run.cli(self.run.planner_token, "nodes", "list", "--project", str(self.run.project),
                              "--state", "draft", ok=False)
        drafts = drafts if isinstance(drafts, list) else (drafts.get("nodes", []) if isinstance(drafts, dict) else [])
        for d in drafts:
            if d["id"] == self.run.project:
                continue
            self.escalations += 1
            self.run.log("escalation", d)
            self.planner.converse(
                f"A worker or node session escalated: node {d['id']} \"{d.get('title')}\": {d.get('summary')}. "
                "Handle it as the guidance says (answer it, asking the user if needed, or abandon it). Then end "
                "your turn with the line ESCALATION HANDLED.", ("ESCALATION HANDLED", "PROJECT COMPLETE"))

    # -- the recursion --
    def run_root(self) -> None:
        for kid in self.ordered(self.children(self.run.project)):
            if self.clock.over():
                return
            self.handle(kid, 1, parent_session=None)

    def handle(self, node: dict, depth: int, parent_session: str | None) -> None:
        nid = node["id"]
        brief = self.run.cli(self.run.planner_token, "brief", str(nid), "--role", "worker")["text"]
        rules = self.run.cli(self.run.planner_token, "guidance", "worker", "--node", str(nid))["text"]
        split_note = "" if depth < DEPTH_CAP else " (NOT ALLOWED HERE: this node is at the depth cap; you must DO)"
        tpl = self.node_tpl.format(node=nid, depth=depth, project=self.run.project, split_note=split_note)
        system = f"{brief}\n\nRULES FOR THIS NODE (its preset):\n{rules}\n\n{tpl}"
        ndir = self.run.work / "nodes" / str(nid)
        ndir.mkdir(parents=True, exist_ok=True)
        sid = new_session_id()
        self.node_sessions[nid] = sid
        res = claude_turn(ndir, "Decide for this node now: DO or SPLIT.", session_id=sid, resume=False,
                          env=self.run.client_env(self.run.planner_token), system_append=system,
                          extra=["--setting-sources", "", "--allowedTools", "Bash(planning *)", "Read",
                                 "--disallowedTools", "AskUserQuestion"],
                          timeout=max(60, min(1500, self.clock.left())), log_file=self.run.log_dir / "nodes.jsonl")
        text = res.get("result") or ""
        kids = self.children(nid)
        decision = "SPLIT" if kids else "DO"
        self.decisions.append({"node": nid, "depth": depth, "decision": decision, "said": text[-200:],
                               "children": [k["id"] for k in kids], "system_chars": len(system)})
        self.run.log("decision", self.decisions[-1])
        self.handle_escalations()
        if kids:
            if depth >= DEPTH_CAP:
                self.depth_cap_hits += 1
            failed = self.wait_reviews()
            if failed:
                claude_turn(ndir, "These reviews failed; fix them and submit again, then end with DECISION: SPLIT.\n"
                            + json.dumps(failed)[:6000], session_id=sid, resume=True,
                            env=self.run.client_env(self.run.planner_token),
                            extra=["--setting-sources", "", "--allowedTools", "Bash(planning *)", "Read"],
                            timeout=max(60, min(900, self.clock.left())), log_file=self.run.log_dir / "nodes.jsonl")
                self.wait_reviews()
            for kid in self.ordered(kids):
                if self.clock.over():
                    return
                if depth >= DEPTH_CAP:
                    self.do(kid["id"], fixer=sid, fixer_dir=ndir)
                else:
                    self.handle(kid, depth + 1, parent_session=sid)
            self.run.cli(self.run.planner_token, "nodes", "state", str(nid), "done", ok=False)
        else:
            self.do(nid, fixer=parent_session, fixer_dir=None)

    def do(self, nid: int, fixer: str | None, fixer_dir: Path | None) -> None:
        run = self.run
        agent = f"w-{nid}"
        tok = run.tokens / f"{agent}.token"
        run.cli(run.planner_token, "task", "assign", str(nid), "--agent", agent, "--token-file", str(tok), ok=False)
        self.workers += 1
        for attempt in range(6):
            if self.clock.over():
                return
            out = subprocess.run([str(run.work / "bin" / "planning"), "task", "start", str(nid), "--agent", agent,
                                  "--token-file", str(tok), "--dir", str(run.repo), "--model", "haiku",
                                  "--gap-check-wait", "600"], cwd=run.work, env=run.client_env(run.planner_token),
                                 capture_output=True, text=True, timeout=900)
            run.log("task_start", {"node": nid, "rc": out.returncode, "out": (out.stdout + out.stderr)[-1500:]})
            if out.returncode == 0:
                break
            self.gap_refusals += 1
            msg = (f"The gap check refused to start the worker on node {nid}. Fill the gaps on that node (its summary "
                   f"with `planning nodes update`, or items with `planning content add`), submit it, wait for its "
                   f"reviews, then end your turn with the line GAPS FILLED.\n{(out.stdout + out.stderr)[-3000:]}")
            if fixer is None:
                self.planner.converse(msg, ("GAPS FILLED", "PROJECT COMPLETE"))
            else:
                claude_turn(fixer_dir or (run.work / "nodes" / "fix"), msg, session_id=fixer, resume=True,
                            env=run.client_env(run.planner_token),
                            extra=["--setting-sources", "", "--allowedTools", "Bash(planning *)", "Read"],
                            timeout=max(60, min(900, self.clock.left())), log_file=run.log_dir / "nodes.jsonl")
            self.wait_reviews()
        else:
            return
        # wait for the worker; handle escalations in between
        while not self.clock.over():
            w = run.cli(run.planner_token, "wait", "--project", str(run.project), "--node", str(nid), "--timeout",
                        str(int(max(30, min(540, self.clock.left())))), ok=False, timeout=700)
            run.log("wait", {"node": nid, "w": str(w)[:500]})
            before = self.escalations
            self.handle_escalations()
            if self.escalations > before:
                subprocess.run([str(run.work / "bin" / "planning"), "task", "start", str(nid), "--agent", agent,
                                "--token-file", str(tok), "--dir", str(run.repo), "--model", "haiku"],
                               cwd=run.work, env=run.client_env(run.planner_token), capture_output=True, text=True,
                               timeout=900)
                continue
            if isinstance(w, dict) and not w.get("next") and not w.get("timed_out"):
                break
        self.merge(nid)

    def merge(self, nid: int) -> None:
        run = self.run
        node = run.cli(run.planner_token, "nodes", "get", str(nid), ok=False)
        branch = node.get("branch") if isinstance(node, dict) else None
        if not branch:
            run.log("merge", {"node": nid, "error": "no branch", "node_raw": str(node)[:800]})
            return
        m = subprocess.run(["git", "-C", str(run.repo), "-c", "user.email=harness@example.com", "-c", "user.name=harness",
                            "merge", "--no-ff", "-m", f"merge {branch}", branch], capture_output=True, text=True)
        run.log("merge", {"node": nid, "branch": branch, "rc": m.returncode, "out": (m.stdout + m.stderr)[-800:]})
        if m.returncode != 0:
            subprocess.run(["git", "-C", str(run.repo), "merge", "--abort"], capture_output=True)
            self.planner.converse(f"Merging branch {branch} into main in {run.repo} conflicts. Merge it yourself "
                                  f"(`git -C {run.repo} merge {branch}`), resolve the conflict, commit, and end your "
                                  "turn with the line MERGED.", ("MERGED", "PROJECT COMPLETE"))
        else:
            self.merged.append(branch)
        run.cli(run.planner_token, "nodes", "state", str(nid), "done", ok=False)


def _is_supplementary(node: dict) -> bool:
    labels = " ".join(node.get("labels") or []).lower()
    return "requirement" in labels or "supplementary" in labels or node.get("kind") in ("tech_spike", "requirement_request")


def arm_b(run: Run, clock: Clock) -> dict:
    brief = run.cli(run.planner_token, "brief", str(run.project), "--role", "planner")["text"]
    guidance = run.cli(run.planner_token, "guidance", "planner")["text"]
    root_brief = (HERE / "recursive_brief_root.md").read_text()
    planner = RootPlanner(run, f"{brief}\n\n{guidance}\n\n{root_brief}\n\n{harness_note(run)}\n", clock)
    end = planner.converse(OPENING, ("CHILDREN READY", "PROJECT COMPLETE"))
    rec = Recursion(run, clock, planner)
    if end == "CHILDREN READY" or rec.children(run.project):
        try:
            rec.run_root()
        except PlanningError as e:
            run.log("recursion_error", str(e)[:2000])
    return {"end": end, "planner_turns": planner.turns, "qa": planner.qa, "planner_session": planner.sid,
            "decisions": rec.decisions, "depth_cap_hits": rec.depth_cap_hits, "escalations": rec.escalations,
            "gap_refusals": rec.gap_refusals, "workers": rec.workers, "merged": rec.merged}
