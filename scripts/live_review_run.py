"""Live review-mode run: real HTTPS server (throwaway db), real CLI, real reviewer backends.

- local_llm: the existing llama.cpp gemma4 server (127.0.0.1:8898; one shared slot, short calls).
- claude_code: headless `claude -p --model haiku` (short paid run).
The user's words arrive through the quote key. A worker's turn-in opens no review (build log #95); the planner writes
one claim the quote supports and one it contradicts; `planning review serve --once` reviews them. While a review is
failed no new node can be added (#99) but "done" is not blocked (#98); the planner fixes the failed item, it passes,
nodes can be added again. The planner then writes the node's GSN assurance case (#106): a Goal SupportedBy a Solution
citing the user, and a design decision wrongly presented as Context with no evidence; every element is reviewed (each
sentence, then its GSN type), the Context fails and gates new nodes until it is removed. Then a newer user quote that
contradicts the first is cited: the all-quotes check finds it, the old quote is superseded at once, the planner's items
citing it get supersede reviews and the case elements citing it are reviewed again (#100, #106).
Run: uv run python -I scripts/live_review_run.py [--skip-claude]
"""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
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

        _, project = run(admin, "projects", "create", "--title", "Cache service",
                         "--summary", "We are building a caching service.")
        pid = str(project["id"])
        parent = pid
        for title, level in (("Plan", "high-level plan"), ("Design", "design"), ("Modules", "module specs")):
            _, node = run(admin, "nodes", "create", "--parent", parent, "--title", title, "--level", level,
                          "--summary", f"{title} for the cache.")
            parent = str(node["id"])
        modules = parent
        _, task = run(admin, "nodes", "create", "--parent", modules, "--title", "cache lifetime",
                      "--level", "build", "--summary", "How long entries live.")
        _, planner_cred = run(admin, "credentials", "mint", "--role", "planner", "--project", pid,
                              "--agent", "planner-1")
        planner = {**common, "PLANNING_TOKEN": planner_cred["token"]}
        _, assigned = run(planner, "task", "assign", str(task["id"]), "--agent", "worker-1", "--branch", "feat/ttl")
        worker = {**common, "PLANNING_TOKEN": assigned["worker_token"]}

        # the user's words, via the quote key (what the Claude Code hook + cite-exchange do)
        _, quote_cred = run(admin, "credentials", "quote-key", "--label", "live-review")
        stored = httpx.post(f"{url}/references/user-exchange", verify=str(CERT),
                            headers={"Authorization": f"Bearer {quote_cred['token']}"},
                            json={"session_id": "s-1", "user_message": "Use 72 hours.",
                                  "pre_text": "How long should cache entries live?"}).json()
        user_ref = stored["reference_id"]
        print("user quote stored as", user_ref)

        # the standing review task and the nodes the run needs, before any review exists (the gate, build log #99)
        _, review_task = run(planner, "nodes", "create", "--parent", modules, "--title", "citation review",
                             "--level", "build", "--summary", "Review cited claims.", "--labels", "review")
        _, reviewer_assign = run(planner, "task", "assign", str(review_task["id"]), "--agent", "reviewer-1",
                                 "--branch", "main")
        run(planner, "nodes", "state", str(review_task["id"]), "in_progress")
        reviewer = {**common, "PLANNING_TOKEN": reviewer_assign["worker_token"]}
        _, expiry = run(planner, "nodes", "create", "--parent", modules, "--title", "entry expiry", "--level",
                        "build", "--summary", "When entries expire.")

        def serve(backend="local_llm", model=None):
            args = ["review", "serve", "--project", pid, "--backend", backend, "--once"]
            if model:
                args += ["--model", model]
            started = time.monotonic()
            run(reviewer, *args)
            print(f"  {backend} review took {time.monotonic() - started:.1f}s")

        def serve_all(limit=14):
            for _ in range(limit):
                _, pending = run(planner, "review", "list", "--project", pid, "--status", "pending")
                if not pending:
                    return
                print("  next:", pending[0].get("target_kind"))
                serve()

        code, _ = run(planner, "content", "add", str(task["id"]),
                      "--text", f"Cache entries live 72 hours [{user_ref}:2-9]", ok=False)
        print("  out-of-range citation rejected:", code != 0)
        _, turn_in = run(worker, "content", "add", str(task["id"]),
                         "--text", f"Report: entry lifetime set to 72 hours [{user_ref}:2-2]")
        turn_in_ok = turn_in.get("review") is None
        print("  worker turn-in opened no review:", turn_in_ok)
        _, supported = run(planner, "content", "add", str(task["id"]),
                           "--text", f"Cache entries live 72 hours [{user_ref}:2-2]")
        _, wrong = run(planner, "content", "add", str(task["id"]),
                       "--text", f"Cache entries never expire [{user_ref}:2-2]")
        serve()
        serve()
        if not skip_claude:
            run(planner, "content", "add", str(task["id"]),
                "--text", f"Entries expire after three days [{user_ref}:2-2]")
            serve("claude_code", "haiku")

        _, listed = run(planner, "review", "list", "--project", pid)
        for r in listed:
            print(f"  review {r.get('target_kind')} {r.get('id')}: {r.get('status')}  "
                  f"reason={str(r.get('reason'))[:120]!r}")
        statuses = {r["content_reference_id"]: r.get("status") for r in listed if r.get("target_kind") == "content"}
        reviews_ok = (statuses.get(supported["reference_id"]) == "passed"
                      and statuses.get(wrong["reference_id"]) == "failed"
                      and list(statuses.values()).count("passed") >= 1 + (0 if skip_claude else 1))
        print("  supported claim passed, contradicting claim failed:", reviews_ok)

        gate_code, out = run(planner, "nodes", "create", "--parent", modules, "--title", "cache sizing",
                             "--level", "build", "--summary", "How big.", ok=False)
        print("  new node while a review failed ->", "refused" if gate_code != 0 else "ALLOWED", str(out)[:200])
        done_code, _ = run(planner, "nodes", "state", str(task["id"]), "done", ok=False)
        print("  task 'done' while a review failed ->", "allowed" if done_code == 0 else "REFUSED")
        run(planner, "content", "replace", str(task["id"]), wrong["reference_id"],
            "--text", f"Cache entries should live 72 hours [{user_ref}:2-2]")
        serve()
        _, after_fix = run(planner, "review", "list", "--project", pid)
        for r in after_fix:
            print(f"  after the fix: {r.get('target_kind')} {r.get('status')} {r.get('content_reference_id')} "
                  f"reason={str(r.get('reason'))[:120]!r}")
        open_code, out = run(planner, "nodes", "create", "--parent", modules, "--title", "cache sizing",
                             "--level", "build", "--summary", "How big.", ok=False)
        print("  new node once the fix passed ->", "allowed" if open_code == 0 else f"STILL REFUSED {str(out)[:700]}")
        gate_ok = gate_code != 0 and done_code == 0 and open_code == 0

        # the node's assurance case, modelled on GSN (build log #106)
        tid = str(task["id"])
        run(planner, "case", "add", tid, "--type", "Goal", "--statement", "Cache entries live 72 hours.")
        run(planner, "case", "add", tid, "--type", "Solution", "--statement", "The user said to use 72 hours.",
            "--refs", f"[{user_ref}:2-2]", "--supports", "G1")
        run(planner, "case", "add", tid, "--type", "Context", "--in-context-of", "G1",
            "--statement", "We decided to store cache entries in Redis.")
        serve_all()
        _, case = run(planner, "case", "show", tid)
        elements = {e["id"]: e["review"] for e in case["elements"]}
        sn1_quotes = next(e["references"] for e in case["elements"] if e["id"] == "Sn1")
        quotes_loaded = ([(q["reference"]["source"], q["quote"], q["current"]) for q in sn1_quotes]
                         == [(f"urn:planning:reference:{user_ref}", "Use 72 hours.", True)])
        print("  Sn1's inline reference read back with its quote loaded (build log #116):", quotes_loaded, sn1_quotes)
        for element_id, review in elements.items():
            print(f"  case element {element_id}: {review['status']}  reason={review['reason'][:140]!r}")
        case_gate_code, _ = run(planner, "nodes", "create", "--parent", modules, "--title", "cache metrics",
                                "--level", "build", "--summary", "What we measure.", ok=False)
        print("  new node while a case element failed ->", "refused" if case_gate_code != 0 else "ALLOWED")
        run(planner, "case", "remove", tid, "C1")
        case_open_code, _ = run(planner, "nodes", "create", "--parent", modules, "--title", "cache metrics",
                                "--level", "build", "--summary", "What we measure.", ok=False)
        print("  new node once the failed element was removed ->",
              "allowed" if case_open_code == 0 else "STILL REFUSED")
        case_ok = (elements.get("G1", {}).get("status") == "passed" and elements.get("Sn1", {}).get("status") == "passed"
                   and elements.get("C1", {}).get("status") == "failed" and case_gate_code != 0
                   and case_open_code == 0 and quotes_loaded)
        print("  case: goal and solution passed, the unsupported Context failed and gated:", case_ok)

        # supersede, never replace (build log #100): a newer user quote that contradicts the cited one
        newer = httpx.post(f"{url}/references/user-exchange", verify=str(CERT),
                           headers={"Authorization": f"Bearer {quote_cred['token']}"},
                           json={"session_id": "s-1", "user_message": "Make it 24 hours.",
                                 "pre_text": "Is 72 hours still right for cache entries?"}).json()["reference_id"]
        run(planner, "content", "add", str(expiry["id"]),
            "--text", f"Cache entries expire after 24 hours [{newer}:2-2]")
        serve_all()
        _, old_ref = run(planner, "references", "get", user_ref)
        superseded = bool(old_ref.get("superseded_note")) if isinstance(old_ref, dict) else False
        print("  old quote superseded at once by the quote check:", superseded)
        _, listed = run(planner, "review", "list", "--project", pid)
        for r in listed:
            if r.get("target_kind") in ("quote_check", "supersede"):
                print(f"  {r.get('target_kind')} {r.get('status')}: {str(r.get('reason'))[:140]!r}")
        supersede_reviews = [r for r in listed if r.get("target_kind") == "supersede"]
        supersede_ok = (superseded and supersede_reviews
                        and all(r.get("status") in ("passed", "failed") for r in supersede_reviews)
                        and turn_in["reference_id"] not in {r["content_reference_id"] for r in supersede_reviews})
        print("  supersede reviews opened for the planner's items only and decided:", bool(supersede_ok))
        reopened = [r for r in listed if r.get("target_kind") == "case_element" and r.get("status") != "superseded"
                    and r.get("content_reference_id", "").split("#")[-1] in ("G1", "Sn1")]
        case_reverified = len(reopened) == 2 and all(r.get("status") in ("passed", "failed") for r in reopened)
        print("  case elements citing the old quote reviewed again and decided:", case_reverified)
        for r in reopened:
            print(f"    {r['content_reference_id']}: {r.get('status')}  reason={str(r.get('reason'))[:140]!r}")
        good = turn_in_ok and reviews_ok and gate_ok and case_ok and bool(supersede_ok) and case_reverified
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
