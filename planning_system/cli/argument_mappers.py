"""argument_mappers: the few commands whose parsed arguments are reshaped before their one call.
Named in command_table by CommandSpec.mapper. Pure reshaping; no business logic."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from planning_system.api_client import PlanningApiClientInterface
from planning_system.local_client import TASK_ROLES, TaskStartRequest

from .argument_parser import UsageError
from .secret_file import read_secret_file

DEFAULT_ROLE = TASK_ROLES[0]

Mapper = Callable[[dict, PlanningApiClientInterface], dict]


def drop_unset(arguments: dict, api) -> dict:
    return {key: value for key, value in arguments.items() if value is not None}


def text_or_file(arguments: dict, api) -> dict:
    file_name = arguments.pop("file")
    text = arguments.pop("text")
    return {**drop_unset(arguments, api), "text": text if text is not None else Path(file_name).read_text()}


def own_task(arguments: dict, api) -> dict:
    """supplementary create targets the caller's own task: its credential's scope node (GET /me)."""
    return {"node_id": api.me()["scope_node_id"], **arguments}


def without_token_file(arguments: dict, api) -> dict:
    """task assign: --token-file is the cli's own (the after step writes the token there), not the server's."""
    return {key: value for key, value in arguments.items() if key != "token_file"}


def worker_token(arguments: dict) -> str:
    """--token, or the token read from --token-file (build log #148: tokens stay in files, never printed)."""
    if arguments.get("token_file"):
        return read_secret_file(Path(arguments["token_file"]))
    if arguments.get("token"):
        return arguments["token"]
    raise UsageError("give the worker token with --token-file FILE (or --token)")


def task_start_request(arguments: dict, api) -> dict:
    return {"request": TaskStartRequest(arguments["node_id"], arguments["agent_id"],
                                        arguments["role"] or DEFAULT_ROLE, worker_token(arguments),
                                        Path(arguments["working_directory"]),
                                        allowed_tools=tuple(arguments.get("allowed_tools") or ()),
                                        model=arguments.get("model"),
                                        **_given(arguments, "gap_check_wait_seconds", "resume_max_age_hours"))}


def _given(arguments: dict, *names: str) -> dict:
    """Only the options set (0 included); the rest keep TaskStartRequest's defaults."""
    return {name: arguments[name] for name in names if arguments.get(name) is not None}


def load_source(arguments: dict, api) -> dict:
    """load URL|FILE: a http(s) source is a URL, anything else a local file path."""
    source = (arguments.pop("source") or [None])[0]
    location = {} if source is None else (
        {"url": source} if source.startswith(("http://", "https://")) else {"file_path": Path(source)})
    return {**drop_unset(arguments, api), **location}


def command_argv(arguments: dict, api) -> dict:
    """evidence run: the command after `--` (build log #153)."""
    argv = list(arguments.get("argv") or ())
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        raise UsageError("give the command after --, e.g. planning evidence run -- npm test")
    return {**arguments, "argv": argv}


MAPPERS: dict[str, Mapper] = {
    "drop_unset": drop_unset, "text_or_file": text_or_file, "own_task": own_task,
    "task_start_request": task_start_request, "load_source": load_source, "without_token_file": without_token_file,
    "command_argv": command_argv,
}
