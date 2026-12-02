"""Per-run infrastructure for the recursive-mode A/B (first cut): a throwaway database and server on its own port,
started per RUNNING.md ("A second server beside a running one"), the project, credentials, quote key, a standing
review task with two Haiku review loops, the project repo, the planner's work folder. Plus the claude-session
runner, the scripted test user and the cost meter. Every claude session runs from a folder outside the repo.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import time
import uuid
from pathlib import Path

import httpx
import sqlalchemy

REPO = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
ROUND = HERE.parent
CERT = REPO / "certs" / "server.crt"
PLANNING_BIN = REPO / ".venv" / "bin" / "planning"
WORK_ROOT = Path.home() / "rec1w"
CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"
PLANNER_ALLOW = ["Bash(planning *)", "Bash(planning:*)", "Bash(git *)", "Bash(git:*)", "Bash(ls:*)", "Bash(cat:*)",
                 "Read", "Edit", "Write"]
# USD per million tokens: input, output, cache write (5m), cache read
PRICES = {"haiku": (1.0, 5.0, 1.25, 0.10), "sonnet": (3.0, 15.0, 3.75, 0.30), "opus": (5.0, 25.0, 6.25, 0.50)}

assert (REPO / "planning_system").is_dir(), REPO


def db_password() -> str:
    for line in (REPO / ".env").read_text().splitlines():
        if line.startswith("PLANNER_DB_PASSWORD="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("no PLANNER_DB_PASSWORD in .env")


def port_open(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_for(cond, seconds: float, step: float = 0.5) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(step)
    return cond()


def slug(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


class PlanningError(RuntimeError):
    pass


class Run:
    """One run of one arm: its own db, server, client home, work folder."""

    def __init__(self, arm: str, idx: int, port: int):
        self.arm, self.idx, self.port = arm, idx, port
        self.name = f"{arm}{idx}"
        self.db = f"planning_rec1_{self.name.lower()}"
        self.work = WORK_ROOT / self.name
        self.client_home = self.work / "client-home"
        self.tokens = self.work / "tokens"
        self.repo = self.work / "repo"
        self.log_dir = self.work / "logs"
        self.state_file = self.work / "state.json"
        self.state: dict = {}
        self.capture_secret = secrets.token_urlsafe(24)
        self.url = f"https://127.0.0.1:{port}"

    # ---- env ----
    def dsn(self) -> str:
        return f"postgresql+psycopg://planner:{db_password()}@127.0.0.1:5433/{self.db}"

    def client_env(self, token_file: Path | None = None) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith("PLANNING_") and k != "CLAUDECODE"}
        env.update({"PLANNING_URL": self.url, "PLANNING_CA_CERT": str(CERT),
                    "PLANNING_CLIENT_HOME": str(self.client_home), "PLANNING_CAPTURE_SECRET": self.capture_secret,
                    "PATH": f"{self.work / 'bin'}:{os.environ['PATH']}"})
        if token_file is not None:
            env["PLANNING_TOKEN"] = token_file.read_text().strip()
        return env

    def cli(self, token_file: Path | None, *args: str, ok: bool = True, timeout: float = 900) -> dict | list | str:
        proc = subprocess.run([str(PLANNING_BIN), *args], cwd=self.work, env=self.client_env(token_file),
                              capture_output=True, text=True, timeout=timeout)
        self.log("cli", {"args": list(args)[:6], "rc": proc.returncode, "err": proc.stderr[-400:]})
        if proc.returncode != 0 and ok:
            raise PlanningError(f"planning {' '.join(args[:3])}: rc={proc.returncode} {proc.stderr[-600:]} {proc.stdout[-600:]}")
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError:
            return proc.stdout

    def log(self, kind: str, data) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        with open(self.log_dir / "harness.jsonl", "a") as f:
            f.write(json.dumps({"t": round(time.time(), 1), "kind": kind, "data": data}) + "\n")

    def save_state(self) -> None:
        self.state_file.write_text(json.dumps(self.state, indent=2))

    # ---- setup / teardown ----
    def drop_db(self) -> None:
        engine = sqlalchemy.create_engine(f"postgresql+psycopg://planner:{db_password()}@127.0.0.1:5433/postgres",
                                          isolation_level="AUTOCOMMIT")
        with engine.connect() as c:
            c.execute(sqlalchemy.text(f'DROP DATABASE IF EXISTS "{self.db}" WITH (FORCE)'))
        engine.dispose()

    def setup(self) -> None:
        if port_open(self.port):
            raise SystemExit(f"port {self.port} in use")
        shutil.rmtree(self.work, ignore_errors=True)
        for d in (self.work / "bin", self.work / ".claude", self.log_dir, self.client_home):
            d.mkdir(parents=True, exist_ok=True)
        self.tokens.mkdir(mode=0o700)
        cfg = self.work / "config"
        shutil.copytree(REPO / "config", cfg)
        server_json = json.loads((cfg / "server.json").read_text())
        server_json["server"]["http_api"]["port"] = self.port
        (cfg / "server.json").write_text(json.dumps(server_json, indent=2))
        self.state["config"] = str(cfg)
        admin_pw = secrets.token_urlsafe(24)
        base = {**os.environ, "PLANNING_DSN": self.dsn(), "PLANNING_CLIENT_HOME": str(self.client_home)}
        self.drop_db()
        boot = subprocess.run(["uv", "run", "planning-server", "--config", str(cfg), "bootstrap"], cwd=REPO,
                              env={**base, "PLANNING_ADMIN_PASSWORD": admin_pw}, capture_output=True, text=True)
        if boot.returncode != 0:
            raise SystemExit("bootstrap failed: " + boot.stderr[-800:])
        server = subprocess.Popen(["uv", "run", "planning-server", "--config", str(cfg), "run"], cwd=REPO, env=base,
                                  start_new_session=True, stdout=open(self.log_dir / "server.log", "w"),
                                  stderr=subprocess.STDOUT)
        self.state["server_pid"] = server.pid
        self.save_state()
        if not wait_for(lambda: port_open(self.port), 60):
            raise SystemExit(f"{self.name}: server did not start")
        admin_token = httpx.post(f"{self.url}/admin/sessions", json={"password": admin_pw}, verify=str(CERT)).json()["token"]
        self.admin_token_file = self.tokens / "admin.token"
        self.admin_token_file.write_text(admin_token)
        self.admin_token_file.chmod(0o600)
        project = self.cli(self.admin_token_file, "projects", "create", "--title", "Word counter CLI",
                           "--summary", "A command line word counter; requirements come from the user.")
        self.project = project["id"]
        self.planner_token = self.tokens / "planner-1.token"
        self.cli(self.admin_token_file, "credentials", "mint", "--role", "planner", "--project", str(self.project),
                 "--agent", "planner-1", "--token-file", str(self.planner_token))
        self.cli(self.admin_token_file, "credentials", "quote-key", "--label", f"rec1-{self.name}")
        review_node = self.cli(self.planner_token, "nodes", "create", "--parent", str(self.project), "--title",
                               "citation review", "--level", "build", "--summary", "Standing task: review cited claims.",
                               "--labels", "review")
        self.review_node = review_node["id"]
        self.reviewer_token = self.tokens / "reviewer-1.token"
        self.cli(self.planner_token, "task", "assign", str(self.review_node), "--agent", "reviewer-1", "--branch", "main",
                 "--token-file", str(self.reviewer_token))
        self.cli(self.planner_token, "nodes", "state", str(self.review_node), "in_progress")
        loops = []
        for i in range(2):
            rdir = self.work / f"review-{i}"
            rdir.mkdir(exist_ok=True)
            p = subprocess.Popen([str(PLANNING_BIN), "review", "serve", "--project", str(self.project), "--profile",
                                  "haiku", "--poll-seconds", "3"], cwd=rdir, env=self.client_env(self.reviewer_token),
                                 start_new_session=True, stdout=open(self.log_dir / f"review-loop-{i}.log", "w"),
                                 stderr=subprocess.STDOUT)
            loops.append(p.pid)
        self.state["review_loops"] = loops
        # the project repo: empty git repo on main
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.repo, check=True)
        subprocess.run(["git", "-c", "user.email=user@example.com", "-c", "user.name=user", "commit", "-q",
                        "--allow-empty", "-m", "empty start"], cwd=self.repo, check=True)
        # planner session settings: capture hooks + allow list; `planning` on PATH
        import sys
        sys.path.insert(0, str(REPO))
        from planning_system.local_client.harness_adapters.claude_code.install import ClaudeCodeHookInstaller
        settings_path = self.work / ".claude" / "settings.json"
        ClaudeCodeHookInstaller(settings_path=settings_path,
                                python_executable=str(REPO / ".venv" / "bin" / "python3")).ensure_hook_entries()
        settings = json.loads(settings_path.read_text())
        settings["permissions"] = {"allow": PLANNER_ALLOW}
        settings_path.write_text(json.dumps(settings, indent=2))
        wrapper = self.work / "bin" / "planning"
        wrapper.write_text(f'#!/bin/sh\nexec "{PLANNING_BIN}" "$@"\n')
        wrapper.chmod(0o755)
        self.state.update({"project": self.project, "review_node": self.review_node, "port": self.port,
                           "db": self.db, "started": time.time()})
        self.save_state()
        self.log("setup", self.state)

    def teardown(self) -> None:
        subprocess.run([str(PLANNING_BIN), "halt"], cwd=self.work, env=self.client_env(), capture_output=True)
        for pid in [self.state.get("server_pid"), *self.state.get("review_loops", [])]:
            if pid:
                try:
                    os.killpg(pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
        wait_for(lambda: not port_open(self.port), 30)
        self.drop_db()
        self.log("teardown", {})

    # ---- cost ----
    def session_dirs(self) -> list[Path]:
        prefix = slug(self.work)
        return [d for d in CLAUDE_PROJECTS.glob(prefix + "*") if d.is_dir()]


def transcript_cost(path: Path) -> tuple[float, dict]:
    """USD and first-turn input tokens of one transcript (assistant usage, deduplicated by message id)."""
    seen, cost, first_input, model = set(), 0.0, None, None
    for line in path.open(errors="replace"):
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else None
        if ev.get("type") != "assistant" or not msg or not msg.get("usage"):
            continue
        mid = msg.get("id")
        if mid in seen:
            continue
        seen.add(mid)
        u = msg["usage"]
        model = msg.get("model") or model or ""
        fam = next((k for k in PRICES if k in (model or "")), "haiku")
        pi, po, pcw, pcr = PRICES[fam]
        inp, out = u.get("input_tokens", 0), u.get("output_tokens", 0)
        cw, cr = u.get("cache_creation_input_tokens", 0), u.get("cache_read_input_tokens", 0)
        cost += (inp * pi + out * po + cw * pcw + cr * pcr) / 1e6
        if first_input is None:
            first_input = inp + cw + cr
    return cost, {"first_input_tokens": first_input, "model": model, "turns": len(seen)}


def cost_of_dirs(dirs: list[Path]) -> tuple[float, list[dict]]:
    total, rows = 0.0, []
    for d in dirs:
        for t in d.glob("*.jsonl"):
            c, info = transcript_cost(t)
            total += c
            rows.append({"dir": d.name, "session": t.stem, "usd": round(c, 4), **info})
    return total, rows


def total_spend() -> float:
    """Everything under the work root plus the test-user / judge folders."""
    dirs = [d for d in CLAUDE_PROJECTS.glob(slug(WORK_ROOT) + "*") if d.is_dir()]
    return cost_of_dirs(dirs)[0]


# ---- claude sessions ----
LIVE: set = set()


def kill_group(proc) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.communicate(timeout=5)
    except Exception:
        pass


def kill_all_live() -> None:
    for p in list(LIVE):
        kill_group(p)


def claude_turn(cwd: Path, prompt: str, *, session_id: str, resume: bool, env: dict, model: str = "haiku",
                system_append: str | None = None, extra: list[str] | None = None, timeout: float = 1500,
                log_file: Path | None = None) -> dict:
    """One headless turn; returns the result event (result text, session id, cost) or a timeout marker."""
    cmd = ["claude", "-p", "--model", model, "--output-format", "json"]
    cmd += ["--resume", session_id] if resume else ["--session-id", session_id]
    if system_append:
        cmd += ["--append-system-prompt", system_append]
    cmd += extra or []
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, start_new_session=True)
    LIVE.add(proc)
    try:
        stdout, stderr = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        return {"timed_out": True, "result": "", "session_id": session_id}
    finally:
        LIVE.discard(proc)
    try:
        res = json.loads(stdout)
        if isinstance(res, list):
            res = next((e for e in reversed(res) if isinstance(e, dict) and e.get("type") == "result"), {"result": ""})
    except json.JSONDecodeError:
        res = {"result": stdout[-2000:], "error": stderr[-1000:], "rc": proc.returncode}
    if log_file:
        with open(log_file, "a") as f:
            f.write(json.dumps({"t": time.time(), "prompt": prompt[:4000], "result": res.get("result", "")[:8000],
                                "cost": res.get("total_cost_usd"), "is_error": res.get("is_error")}) + "\n")
    return res


ANSWER_SHEET = (ROUND / "answer_sheet.md").read_text()
TEST_USER_DIR = WORK_ROOT / "test-user"


def test_user_reply(planner_message: str) -> str:
    """The scripted test user: a fresh Haiku turn with the fixed answer sheet, no tools."""
    TEST_USER_DIR.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PLANNING_") and k != "CLAUDECODE"}
    res = claude_turn(TEST_USER_DIR, "The planner's message to you:\n\n" + planner_message[-12000:],
                      session_id=str(uuid.uuid4()), resume=False, env=env, system_append=ANSWER_SHEET,
                      extra=["--tools", "", "--setting-sources", ""], timeout=300)
    return (res.get("result") or "Continue.").strip()


def new_session_id() -> str:
    return str(uuid.uuid4())
