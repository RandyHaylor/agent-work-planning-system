"""Fake `planning` CLI for the task-framing experiment: logs every call to calls.jsonl in the cwd and answers with
plausible JSON so the agent can carry on. No server, no network."""
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log = Path(os.getcwd()) / "calls.jsonl"
with log.open("a") as out:
    out.write(json.dumps(args) + "\n")

counter_file = Path(os.getcwd()) / ".fake_ids"
next_id = int(counter_file.read_text()) if counter_file.exists() else 2
head = " ".join(args[:2])
USER_MESSAGE = os.environ.get("FAKE_USER_MESSAGE", "")

if head == "nodes create":
    counter_file.write_text(str(next_id + 1))
    print(json.dumps({"id": next_id, "title": args[args.index("--title") + 1] if "--title" in args else ""}))
elif head == "content add":
    print(json.dumps({"reference_id": f"ref-c{next_id}", "review": {"status": "pending"}}))
elif head in ("client exchanges", "exchanges"):
    print(json.dumps([{"local_id": "x1", "user_message": USER_MESSAGE, "pre_text": ""}]))
elif args[:1] == ["cite-exchange"]:
    print(json.dumps({"reference_id": "ref-u1", "citation": "[ref-u1:1-1]"}))
elif args[:1] == ["open-items"]:
    print(json.dumps([]))
elif args[:1] == ["guidance"]:
    guidance_file = Path(os.getcwd()) / "guidance.md"
    print(json.dumps({"text": guidance_file.read_text() if guidance_file.exists() else "(rules for this role)"}))
elif args[:1] in (["brief"], ["show"], ["get"], ["node"], ["task"]) or head in (
        "nodes get", "content show", "content list", "content get"):
    brief_file = Path(os.getcwd()) / "brief.md"         # reads of the task return the brief the worker was given
    print(json.dumps({"text": brief_file.read_text() if brief_file.exists() else "(no brief)"}))
elif head == "nodes children":
    print(json.dumps([]))
else:
    print(json.dumps({"ok": True}))
