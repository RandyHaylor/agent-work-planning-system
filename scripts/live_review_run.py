"""Live review-mode run: real HTTPS server (throwaway db), real CLI, real reviewer backends.

- local_llm: the existing llama.cpp gemma4 server (127.0.0.1:8898; one shared slot, short calls).
- claude_code: headless `claude -p --model haiku` (one short paid review).
The node tree is the GSN argument (build log #124): every node is a Goal with a goal statement, a planner's items are
GSN elements, and a node's parts are drafts until `planning nodes submit`. The user's words arrive through the quote
key. The project node is submitted with a Solution citing the user and passes. On the task node a worker's proposal is
not claim-reviewed; the planner writes a Solution the quote supports, a Goal it contradicts and a design decision
wrongly presented as Context; while the node is a draft no new node can be added; submitting it reviews every part once
(each sentence, then the GSN type of each element); the contradicting Goal and the Context fail and gate new nodes,
"done" is not blocked; the planner rewrites them, submits again, they pass and nodes can be added. `argument show`
reads the elements' quotes back. Then a newer user quote that contradicts the first is cited on a new node: the
all-quotes check finds it, the old quote is superseded at once and every submitted element with it in its evidence
gets a supersede review (#100). Last (unless --skip-claude), one element is reviewed by Haiku.
Run: uv run python -I scripts/live_review_run.py [--skip-claude]
"""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import sqlalchemy

REPO = Path(__file__).resolve().parents[1]
DB = "planning_system_smoke"
PORT = 8788
CERT = REPO / "certs" / "server.crt"
CLI_CWD = Path("/tmp/planning-live-review-cwd")


def db_password() -> str:
    for line in (REPO / ".env").read_text().splitlines():
        if line.startswith("PLANNER_DB_PASSWORD="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("no PLANNER_DB_PASSWORD in .env")


def drop_db(pw: str) -> None:
    engine = sqlalchemy.create_engine(
        f"postgresql+psycopg://planner:{pw}@127.0.0.1:5433/postgres", isolation_level="AUTOCOMMIT")
    with engine.connect() as c:
        c.execute(sqlalchemy.text(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)'))
    engine.dispose()


def port_open() -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def stored_quote_key_client(env: dict):
    """An api client holding the quote key `credentials quote-key` stored for this client home (keyring or sealed
    file, build log #157)."""
    from planning_system.api_client import ClientSettings, PlanningApiClient
    from planning_system.local_client.client_credentials import client_credentials_for

    key = client_credentials_for(Path(env["PLANNING_CLIENT_HOME"]), env).read_quote_key()
    return PlanningApiClient(ClientSettings(env["PLANNING_URL"], env["PLANNING_CA_CERT"], key))


def run(env: dict, *args: str, ok=True):
    # the CLI runs outside the repo, so a reviewer `claude -p` it starts never runs in the repo cwd (its Stop hook
    # auto-resumes sessions there)
    CLI_CWD.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["uv", "run", "--project", str(REPO), "planning", *args], cwd=CLI_CWD, env=env,
                          capture_output=True, text=True)
    shown = " ".join(a if len(a) < 50 else a[:47] + "..." for a in args)
    print(f"$ planning {shown}  -> exit {proc.returncode}")
    if ok and proc.returncode != 0:
        print("  stderr:", proc.stderr.strip()[-600:])
        raise SystemExit(1)
    try:
        return proc.returncode, json.loads(proc.stdout)
    except ValueError:
        return proc.returncode, proc.stdout.strip() or proc.stderr.strip()[-300:]


def main() -> int:
    skip_claude = "--skip-claude" in sys.argv
    pw = db_password()
    admin_pw = secrets.token_urlsafe(24)
    base = {**os.environ, "PLANNING_DSN": f"postgresql+psycopg://planner:{pw}@127.0.0.1:5433/{DB}",
            "PLANNING_CLIENT_HOME": "/tmp/planning-live-review-client"}
    if port_open():
        raise SystemExit(f"port {PORT} already in use; stop the other server first")
    drop_db(pw)
    boot = subprocess.run(["uv", "run", "planning-server", "bootstrap"], cwd=REPO,
                          env={**base, "PLANNING_ADMIN_PASSWORD": admin_pw}, capture_output=True, text=True)
    if boot.returncode != 0:
        print("bootstrap failed:", boot.stderr[-800:])
        return 1
    server = subprocess.Popen(["uv", "run", "planning-server", "run"], cwd=REPO, env=base,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            if port_open():
                break
            time.sleep(0.5)
        url = f"https://127.0.0.1:{PORT}"
        admin_token = httpx.post(f"{url}/admin/sessions", json={"password": admin_pw},
                                 verify=str(CERT)).json()["token"]
        common = {**base, "PLANNING_URL": url, "PLANNING_CA_CERT": str(CERT)}
        admin = {**common, "PLANNING_TOKEN": admin_token}
        run(admin, "credentials", "quote-key", "--label", "live-review")
        quote_api = stored_quote_key_client(common)

        def user_says(message, before):
            """The user's words, via the stored quote key and the client's signed capture request (what the Claude
            Code hook + cite-exchange do; build log #157, #158)."""
            stored = quote_api.store_user_exchange("s-1", message, before,
                                                   datetime.now(timezone.utc).isoformat())
            return stored["citation"], stored["reference_id"]

        _, project = run(admin, "projects", "create", "--title", "Cache service",
                         "--summary", "We are building a caching service.")
        pid = str(project["id"])
        _, planner_cred = run(admin, "credentials", "mint", "--role", "planner", "--project", pid,
                              "--agent", "planner-1")
        planner = {**common, "PLANNING_TOKEN": planner_cred["token"]}

        # the standing review task (never gated, never a draft)
        _, review_task = run(planner, "nodes", "create", "--parent", pid, "--title", "citation review",
                             "--level", "build", "--summary", "Review cited claims.", "--labels", "review")
        _, reviewer_assign = run(planner, "task", "assign", str(review_task["id"]), "--agent", "reviewer-1",
                                 "--branch", "main")
        run(planner, "nodes", "state", str(review_task["id"]), "in_progress")
        reviewer = {**common, "PLANNING_TOKEN": reviewer_assign["worker_token"]}

        def serve(backend="local_llm", model=None):
            args = ["review", "serve", "--project", pid, "--backend", backend, "--once"]
            if model:
                args += ["--model", model]
            started = time.monotonic()
            run(reviewer, *args)
            print(f"  {backend} review took {time.monotonic() - started:.1f}s")

        def serve_all(limit=20):
            for _ in range(limit):
                _, pending = run(planner, "review", "list", "--project", pid, "--status", "pending")
                if not pending:
                    return
                print("  next:", pending[0].get("target_kind"), pending[0].get("content_reference_id"))
                serve()

        def statuses(node_id):
            _, items = run(planner, "content", "list", str(node_id))
            return {i["element_id"]: i["review"] for i in items if i["element_id"]}

        def show_reviews(label):
            _, listed = run(planner, "review", "list", "--project", pid)
            for r in listed:
                if r.get("status") != "superseded":
                    print(f"  {label}: {r.get('target_kind')} {r.get('content_reference_id')} {r.get('status')}  "
                          f"reason={str(r.get('reason'))[:140]!r}")
            return listed

        # level 1: the project's goal, backed by the user's words
        build_ask, _ = user_says("Build a caching service for our app.", "What should we build?")
        run(planner, "nodes", "update", pid, "--goal", "We are building a caching service for the app.")
        _, project_sn = run(planner, "content", "add", pid, "--type", "Solution",
                            "--text", "The user asked for a caching service", "--refs", build_ask)
        _, submitted = run(planner, "nodes", "submit", pid)
        serve_all()
        listed = show_reviews("project")
        project_ok = len(submitted["review_ids"]) == 2 and all(
            r["status"] == "passed" for r in listed if r["id"] in submitted["review_ids"])
        print("  project goal and its Solution passed:", project_ok)

        # the task node: drafts, then submit
        _, task = run(planner, "nodes", "create", "--parent", pid, "--title", "cache lifetime", "--level", "build",
                      "--summary", "How long entries live.", "--goal", "Cache entries live 72 hours.")
        tid = str(task["id"])
        _, assigned = run(planner, "task", "assign", tid, "--agent", "worker-1", "--branch", "feat/ttl")
        worker = {**common, "PLANNING_TOKEN": assigned["worker_token"]}
        lifetime, user_ref = user_says("Use 72 hours.", "How long should cache entries live?")
        code, _ = run(planner, "content", "add", tid, "--type", "Solution", "--text", "The user's answer",
                      "--refs", f"[{user_ref}:2-9]", ok=False)
        print("  out-of-range citation rejected:", code != 0)
        _, turn_in = run(worker, "content", "add", tid,
                         "--text", f"Report: entry lifetime set to 72 hours {lifetime}")
        turn_in_ok = turn_in.get("element_id") is None and "proposal" in turn_in.get("message", "")
        print("  worker turn-in is a proposal (not claim-reviewed):", turn_in_ok)
        _, solution = run(planner, "content", "add", tid, "--type", "Solution",
                          "--text", "The user's answer on how long cache entries live", "--refs", lifetime)
        _, wrong = run(planner, "content", "add", tid, "--type", "Goal", "--text", "Cache entries never expire.",
                       "--refs", lifetime)
        _, context = run(planner, "content", "add", tid, "--type", "Context",
                         "--text", "We decided to store cache entries in Redis.")
        draft_code, out = run(planner, "nodes", "create", "--parent", pid, "--title", "cache sizing", "--level",
                              "build", "--summary", "How big.", ok=False)
        print("  new node while the task is a draft ->", "refused" if draft_code != 0 else "ALLOWED", str(out)[:160])
        _, pending_before = run(planner, "review", "list", "--project", pid, "--status", "pending")
        run(planner, "nodes", "submit", tid)
        serve_all()
        show_reviews("task")
        first = statuses(tid)
        sn, g, c = solution["element_id"], wrong["element_id"], context["element_id"]
        # the worker's proposal cites a user quote new to the project: its all-quotes check opens at once (#100);
        # the planner's draft elements open none until the node is submitted
        drafts_quiet = [r["target_kind"] for r in pending_before] == ["quote_check"]
        reviews_ok = (drafts_quiet and first[sn]["status"] == "passed" and first[g]["status"] == "failed"
                      and first[c]["status"] == "failed")
        print(f"  drafts opened no review; {sn} passed, {g} (contradicts) and {c} (decision as Context) failed:",
              reviews_ok, {k: (v["status"], v["reason"][:100]) for k, v in first.items()})

        gate_code, out = run(planner, "nodes", "create", "--parent", pid, "--title", "cache sizing",
                             "--level", "build", "--summary", "How big.", ok=False)
        print("  new node while a review failed ->", "refused" if gate_code != 0 else "ALLOWED", str(out)[:200])
        done_code, _ = run(planner, "nodes", "state", tid, "done", ok=False)
        print("  task 'done' while a review failed ->", "allowed" if done_code == 0 else "REFUSED")
        # an item is named by its element id, never a shared reference id (build log #139)
        run(planner, "content", "replace", tid, wrong["element_id"], "--text", "Cache entries should live 72 hours.")
        run(planner, "content", "replace", tid, context["element_id"], "--type", "Goal",
            "--text", "Cache entries live 72 hours.", "--refs", lifetime)
        run(planner, "nodes", "submit", tid)
        serve_all()
        show_reviews("after the fix")
        fixed = statuses(tid)
        open_code, out = run(planner, "nodes", "create", "--parent", tid, "--title", "entry expiry", "--level",
                             "build", "--summary", "When entries expire.", "--goal",
                             "Cache entries expire after 24 hours.", ok=False)
        print("  new node once the fix passed ->", "allowed" if open_code == 0 else f"STILL REFUSED {str(out)[:700]}")
        gate_ok = (draft_code != 0 and gate_code != 0 and done_code == 0 and open_code == 0
                   and all(v["status"] == "passed" for v in fixed.values()))

        _, argument = run(planner, "argument", "show", "--project", pid)
        elements = {e["id"]: e for e in argument["elements"]}
        quotes = [(q["reference"]["source"], q["quote"], q["current"]) for q in elements[sn]["references"]]
        quotes_loaded = quotes == [(f"urn:planning:reference:{user_ref}", "Use 72 hours.", True)]
        tree_ok = (f"N{tid}" in elements[f"N{pid}"]["supported_by"] and sn in elements[f"N{tid}"]["supported_by"]
                   and not elements[f"N{tid}"]["undeveloped"])
        print("  argument: task Goal supports the project Goal, Solution under the task, quotes loaded:",
              tree_ok and quotes_loaded, quotes)

        # supersede, never replace (build log #100): a newer user quote that contradicts the cited one
        expiry = out
        newer, newer_ref = user_says("Make it 24 hours.", "Is 72 hours still right for cache entries?")
        run(planner, "content", "add", str(expiry["id"]), "--type", "Solution",
            "--text", "The user's newer answer on cache entry lifetime", "--refs", newer)
        run(planner, "nodes", "submit", str(expiry["id"]))
        serve_all()
        _, old_ref = run(planner, "references", "get", user_ref)
        superseded = bool(old_ref.get("superseded_note")) if isinstance(old_ref, dict) else False
        print("  old quote superseded at once by the quote check:", superseded)
        listed = show_reviews("supersede")
        supersede_reviews = [r for r in listed if r.get("target_kind") == "supersede"]
        supersede_ok = (superseded and supersede_reviews
                        and all(r.get("status") in ("passed", "failed") for r in supersede_reviews)
                        and all(r.get("replaces_reference_id") == user_ref for r in supersede_reviews)
                        and turn_in["reference_id"] not in {r["content_reference_id"] for r in supersede_reviews})
        print("  supersede reviews opened for submitted elements only and decided:", bool(supersede_ok),
              sorted(r["content_reference_id"] for r in supersede_reviews))
        # build log #135: the task Goal ("live 72 hours") is re-reviewed on the expiry node's submit and relies on
        # its Goal ("expire after 24 hours"): the contradiction fails
        relied = next((r for r in listed if r.get("content_reference_id") == f"{pid}#N{tid}"
                       and r.get("target_kind") == "element" and r.get("status") != "superseded"), {})
        contradiction_ok = relied.get("status") == "failed"
        print("  task Goal (72h) relying on the expiry Goal (24h) fails as a contradiction:", contradiction_ok,
              relied.get("status"), str(relied.get("reason", ""))[:160])

        # build log #153: system-captured evidence. The worker runs its tests through the local client (a copy of the
        # output is stored with the quote key, owned by the worker); the planner captures the commit and a file at it;
        # a Solution citing the run passes, and the reviewer was shown the run's provenance line.
        repo = CLI_CWD / "evidence-repo"
        subprocess.run(["rm", "-rf", str(repo)], check=True)
        repo.mkdir(parents=True)
        for args in (["init", "-q", "-b", "main"], ["config", "user.name", "worker-1"],
                     ["config", "user.email", "worker-1@agents"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True)
        (repo / "ttl.py").write_text("TTL_HOURS = 24\n")
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "Set the cache TTL to 24 hours"], check=True)
        _, test_run = run(worker, "evidence", "run", "--dir", str(repo), "--", sys.executable, "-c",
                          "print('ttl tests'); print('18 of 18 passing')")
        _, commit = run(planner, "evidence", "commit", "--repo", str(repo))
        _, file_copy = run(planner, "evidence", "file", "ttl.py", "--lines", "1-1", "--repo", str(repo))
        _, run_ref = run(planner, "references", "get", test_run["reference_id"])
        captured_ok = (test_run["exit_code"] == 0 and run_ref.get("origin") == "command_run"
                       and run_ref.get("owner") == "worker-1" and "18 of 18 passing" in run_ref.get("text", "")
                       and commit["citation"].startswith(f"[{commit['reference_id']}:1-")
                       and file_copy["citation"] == f"[{file_copy['reference_id']}:1-1]"
                       and "Output of the command" in test_run["provenance"])
        print("  evidence captured (run owned by the worker, commit, file):", captured_ok, test_run["provenance"][:160])
        _, run_sn = run(planner, "content", "add", str(expiry["id"]), "--type", "Solution",
                        "--text", "The worker's test run shows 18 of 18 passing.",
                        "--refs", f"[{test_run['reference_id']}:2-2]")
        run(planner, "nodes", "submit", str(expiry["id"]))
        serve_all()
        run_review = statuses(expiry["id"]).get(run_sn["element_id"], {})
        _, log = run(reviewer, "review", "log", "--last", "200")
        provenance_shown = "PROVENANCE: Output of the command" in json.dumps(log)
        evidence_ok = captured_ok and run_review.get("status") == "passed" and provenance_shown
        print("  Solution citing the captured run passed, provenance line shown to the reviewer:", evidence_ok,
              run_review.get("status"), str(run_review.get("reason", ""))[:120], provenance_shown)

        haiku_ok = True
        if not skip_claude:
            # one paid Haiku review: an element the quote contradicts, on the expiry node
            _, extra = run(planner, "content", "add", str(expiry["id"]), "--type", "Goal",
                           "--text", "Entries expire after three days.", "--refs", newer)
            run(planner, "nodes", "submit", str(expiry["id"]))
            serve("claude_code", "haiku")
            decided = statuses(expiry["id"]).get(extra["element_id"], {})
            haiku_ok = decided.get("status") in ("passed", "failed")
            print("  Haiku decided the element:", haiku_ok, decided)
        good = (project_ok and turn_in_ok and reviews_ok and gate_ok and tree_ok and quotes_loaded
                and bool(supersede_ok) and contradiction_ok and evidence_ok and haiku_ok)
        print("LIVE REVIEW RUN", "PASSED" if good else "CHECK RESULTS")
        return 0 if good else 1
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        drop_db(pw)


if __name__ == "__main__":
    sys.exit(main())
