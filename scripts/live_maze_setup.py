"""Live maze test setup (build log #67): the main session is the test user; a Haiku planner runs as an ORDINARY
interactive Claude Code session (in tmux) with the planning capture hooks, exactly like real use.

This script only prepares infrastructure, then exits:
  - throwaway db `planning_system_maze` + throwaway admin password (never printed), server started detached
  - project node, planner credential, quote key stored in the run's client home
  - a standing "citation review" task with a worker token, and a Haiku review loop (profile haiku; compare mode is for experiments only, build log #101) started
    detached and registered in the client home, so `planning halt` covers it
  - work folder OUTSIDE the repo, which is the planner's work directory (build log #148): the planner session starts
    there, the project's repo goes in repo/, every token in tokens/ (0700; files 0600, written by `--token-file`);
    .claude/settings.json with the two capture hooks + permission to run `planning`,
    bin/planning wrapper, planner system prompt (the server's short planner brief, then planner guidance; build log #72),
    start-planner.sh (launches `claude --model haiku` with that prompt), state.json (ids, pids; no secrets)
Usage: uv run python -I scripts/live_maze_setup.py
Restart:  --restart-server | --restart-review-loop   (picks up code changes; the loop reuses work/reviewer.token)
Teardown:uv run python -I scripts/live_maze_setup.py --teardown   (halts the client, stops the server, drops the db)
"""
import json
import os
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from live_halt_run import db_password, port_open, wait_for  # noqa: E402

import live_halt_run  # noqa: E402

DB = "planning_system_maze"
PORT = 8788
CERT = REPO / "certs" / "server.crt"
WORK = Path("/tmp/maze-planner")
CLIENT_HOME = WORK / "client-home"
STATE = WORK / "state.json"
TOKENS = WORK / "tokens"                          # 0700; the planner's worker tokens go here too (build log #148)
REVIEWER_TOKEN = TOKENS / "reviewer-1.token"      # 0600; read by --restart-review-loop, never printed
PLANNER_TOKEN = TOKENS / "planner-1.token"        # 0600; planner.env reads it, never printed
# what the planner session may run without asking (RUNNING.md "The planner's Claude Code session")
PLANNER_ALLOW = ["Bash(planning:*)", "Bash(git:*)", "Bash(ls:*)", "Bash(cat:*)", "Read", "Edit", "Write"]
PLANNING_BIN = REPO / ".venv" / "bin" / "planning"


def drop_db(pw: str) -> None:
    live_halt_run.DB = DB
    live_halt_run.drop_db(pw)


def cli(env: dict, *args: str) -> dict:
    proc = subprocess.run([str(PLANNING_BIN), *args], cwd=WORK, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"planning {args[:2]} failed: {proc.stderr.strip()[-600:]}")
    return json.loads(proc.stdout)


def write_executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)


def start_review_loop(project_id: int, log_mode: str) -> subprocess.Popen:
    """The Haiku review loop, run with the reviewer's worker token from REVIEWER_TOKEN."""
    env = {**os.environ, "PLANNING_URL": f"https://127.0.0.1:{PORT}", "PLANNING_CA_CERT": str(CERT),
           "PLANNING_CLIENT_HOME": str(CLIENT_HOME), "PLANNING_TOKEN": REVIEWER_TOKEN.read_text().strip()}
    env.pop("PLANNING_DSN", None)
    return subprocess.Popen([str(PLANNING_BIN), "review", "serve", "--project", str(project_id),
                             "--profile", "haiku", "--poll-seconds", "3"], cwd=WORK, env=env,
                            start_new_session=True, stdout=open(WORK / "review-loop.log", log_mode),
                            stderr=subprocess.STDOUT)


def setup() -> None:
    if port_open():
        raise SystemExit(f"port {PORT} already in use; stop the other server first")
    pw, admin_pw = db_password(), secrets.token_urlsafe(24)
    shutil.rmtree(WORK, ignore_errors=True)        # a clean slate: no earlier code, captures or halt marker
    WORK.mkdir(parents=True)
    (WORK / "bin").mkdir(exist_ok=True)
    (WORK / ".claude").mkdir(exist_ok=True)
    TOKENS.mkdir(mode=0o700)
    base = {**os.environ, "PLANNING_DSN": f"postgresql+psycopg://planner:{pw}@127.0.0.1:5433/{DB}",
            "PLANNING_CLIENT_HOME": str(CLIENT_HOME)}
    drop_db(pw)
    boot = subprocess.run(["uv", "run", "planning-server", "bootstrap"], cwd=REPO,
                          env={**base, "PLANNING_ADMIN_PASSWORD": admin_pw}, capture_output=True, text=True)
    if boot.returncode != 0:
        raise SystemExit("bootstrap failed: " + boot.stderr[-800:])
    server = subprocess.Popen(["uv", "run", "planning-server", "run"], cwd=REPO, env=base, start_new_session=True,
                              stdout=open(WORK / "server.log", "w"), stderr=subprocess.STDOUT)
    if not wait_for(port_open, 40, 0.5):
        raise SystemExit("server did not start; see server.log")

    url = f"https://127.0.0.1:{PORT}"
    admin_token = httpx.post(f"{url}/admin/sessions", json={"password": admin_pw}, verify=str(CERT)).json()["token"]
    common = {**base, "PLANNING_URL": url, "PLANNING_CA_CERT": str(CERT)}
    common.pop("PLANNING_DSN")
    admin = {**common, "PLANNING_TOKEN": admin_token}

    project = cli(admin, "projects", "create", "--title", "3D maze app",
                  "--summary", "A browser 3D maze game; requirements come from the user.")
    cli(admin, "credentials", "mint", "--role", "planner", "--project", str(project["id"]), "--agent", "planner-1",
        "--token-file", str(PLANNER_TOKEN))
    cli(admin, "credentials", "quote-key", "--label", "maze-live")     # kept by client_credentials (build log #157)
    planner = {**common, "PLANNING_TOKEN": PLANNER_TOKEN.read_text().strip()}

    review_node = cli(planner, "nodes", "create", "--parent", str(project["id"]), "--title", "citation review",
                      "--level", "build", "--summary", "Standing task: review cited claims.", "--labels", "review")
    cli(planner, "task", "assign", str(review_node["id"]), "--agent", "reviewer-1", "--branch", "main",
        "--token-file", str(REVIEWER_TOKEN))
    cli(planner, "nodes", "state", str(review_node["id"]), "in_progress")
    loop = start_review_loop(project["id"], "w")

    # the planner's ordinary Claude Code session: hooks + permission to use the planning CLI, nothing else special
    sys.path.insert(0, str(REPO))
    from planning_system.local_client.harness_adapters.claude_code.install import ClaudeCodeHookInstaller
    settings_path = WORK / ".claude" / "settings.json"
    ClaudeCodeHookInstaller(settings_path=settings_path, python_executable=str(REPO / ".venv" / "bin" / "python3")
                            ).ensure_hook_entries()
    settings = json.loads(settings_path.read_text())
    settings["permissions"] = {"allow": PLANNER_ALLOW}
    settings_path.write_text(json.dumps(settings, indent=2))
    write_executable(WORK / "bin" / "planning", f'#!/bin/sh\nexec "{PLANNING_BIN}" "$@"\n')

    # build log #72: the server's short brief first, then the role's preset-composed guidance; no JSON dump
    brief = cli(planner, "brief", str(project["id"]), "--role", "planner")["text"]
    guidance = cli(planner, "guidance", "planner")["text"]
    (WORK / "planner-system-prompt.md").write_text(f"{brief}\n\n{guidance}\n")
    env_lines = {"PLANNING_URL": url, "PLANNING_CA_CERT": str(CERT),
                 "PLANNING_CLIENT_HOME": str(CLIENT_HOME), "PATH": f"{WORK / 'bin'}:{os.environ['PATH']}"}
    (WORK / "planner.env").write_text("".join(f"export {k}='{v}'\n" for k, v in env_lines.items())
                                      + f'export PLANNING_TOKEN="$(cat {PLANNER_TOKEN})"\n')
    (WORK / "planner.env").chmod(0o600)
    # roadmap step 10: not in auto mode, so Claude Code's auto-mode dialogs ("Teach auto mode") never block the pane;
    # the allow list above covers what the planner runs
    write_executable(WORK / "start-planner.sh",
                     "#!/bin/bash\ncd /tmp/maze-planner\n. ./planner.env\n"
                     'exec claude --model haiku --setting-sources project --permission-mode acceptEdits '
                     '--append-system-prompt "$(cat planner-system-prompt.md)"\n')
    STATE.write_text(json.dumps({"project_id": project["id"], "review_node": review_node["id"],
                                 "server_pid": server.pid, "review_loop_pid": loop.pid, "url": url}, indent=2))
    print(json.dumps({"ready": True, "project_id": project["id"], "work": str(WORK),
                      "server_pid": server.pid, "review_loop_pid": loop.pid}))


def teardown() -> None:
    env = {**os.environ, "PLANNING_CLIENT_HOME": str(CLIENT_HOME)}
    subprocess.run([str(PLANNING_BIN), "halt"], cwd=WORK, env=env)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    for key in ("review_loop_pid", "server_pid"):
        if state.get(key):
            try:
                os.killpg(state[key], signal.SIGTERM)
            except ProcessLookupError:
                pass
    wait_for(lambda: not port_open(), 20, 0.5)
    drop_db(db_password())
    print(json.dumps({"torn_down": True}))


def restart_server() -> None:
    """Restart only the server (picks up code changes); the db, tokens, planner session and review loop stay."""
    state = json.loads(STATE.read_text())
    try:
        os.killpg(state["server_pid"], signal.SIGTERM)
    except ProcessLookupError:
        pass
    wait_for(lambda: not port_open(), 30, 0.5)
    base = {**os.environ, "PLANNING_DSN": f"postgresql+psycopg://planner:{db_password()}@127.0.0.1:5433/{DB}",
            "PLANNING_CLIENT_HOME": str(CLIENT_HOME)}
    server = subprocess.Popen(["uv", "run", "planning-server", "run"], cwd=REPO, env=base, start_new_session=True,
                              stdout=open(WORK / "server.log", "a"), stderr=subprocess.STDOUT)
    if not wait_for(port_open, 40, 0.5):
        raise SystemExit("server did not restart; see server.log")
    state["server_pid"] = server.pid
    STATE.write_text(json.dumps(state, indent=2))
    print(json.dumps({"restarted": True, "server_pid": server.pid}))


def restart_review_loop() -> None:
    """Restart only the review loop (picks up code changes) with the stored reviewer token."""
    state = json.loads(STATE.read_text())
    try:
        os.killpg(state["review_loop_pid"], signal.SIGTERM)
    except ProcessLookupError:
        pass
    wait_for(lambda: not Path(f"/proc/{state['review_loop_pid']}").exists(), 20, 0.5)
    loop = start_review_loop(state["project_id"], "a")
    state["review_loop_pid"] = loop.pid
    STATE.write_text(json.dumps(state, indent=2))
    print(json.dumps({"restarted": True, "review_loop_pid": loop.pid}))


if __name__ == "__main__":
    if "--teardown" in sys.argv:
        teardown()
    elif "--restart-server" in sys.argv:
        restart_server()
    elif "--restart-review-loop" in sys.argv:
        restart_review_loop()
    else:
        setup()
