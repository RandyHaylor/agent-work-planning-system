"""Fakes for local_client: a working facade, quote_capture port fakes, and a recording client for cli tests."""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from planning_system.api_client import PlanningApiClientInterface

from .client_credentials import ClientCredentialsInterface
from .evidence_capture import EvidenceCaptureInterface
from .interface import (ExchangeReaderPort, HookInstallerPort, LocalClientInterface, ReferenceId,
                        ReferenceSyncPort, ReviewModeFactory)
from .review_mode import ReviewerChoice
from .review_mode.serve_until_signalled import run_review_mode
from .review_worker import ReviewWorkerInterface
from .task_runner import RunningSession, TaskRunnerInterface, TaskStartRequest


class FakeExchangeCache(ExchangeReaderPort):
    """Stands in for quote_capture's local cache."""

    def __init__(self, exchanges: Optional[dict[str, dict]] = None):
        self.exchanges = dict(exchanges or {})

    def recent_exchanges(self, last: int) -> list[dict]:
        return [{"local_id": key, **value} for key, value in list(self.exchanges.items())[-last:]]


class FakeReferenceSync(ReferenceSyncPort):
    """Reads one exchange from the cache and stores it with the quote key (the only reader of the key)."""

    def __init__(self, api: PlanningApiClientInterface, cache: FakeExchangeCache,
                 credentials: ClientCredentialsInterface):
        self._api = api
        self._cache = cache
        self._credentials = credentials

    def sync(self, local_exchange_id: str) -> ReferenceId:
        exchange = self._cache.exchanges[local_exchange_id]
        quote_client = self._api.with_token(self._credentials.read_quote_key())
        return quote_client.store_user_exchange(exchange["session_id"], exchange["user_message"],
                                                exchange["pre_text"], exchange["captured_at"])["citation"]


class FakeHookInstaller(HookInstallerPort):

    def __init__(self):
        self.installs = 0
        self.targets: list = []

    def install(self, settings_path=None) -> dict:
        self.installs += 1
        self.targets.append(settings_path)
        return {"settings": str(settings_path), "changed": True}


class FakeLocalClient(LocalClientInterface):

    def __init__(self, task_runner: TaskRunnerInterface, review_worker: ReviewWorkerInterface,
                 reference_sync: ReferenceSyncPort, exchange_reader: ExchangeReaderPort,
                 hook_installer: HookInstallerPort, review_mode_factory: Optional[ReviewModeFactory] = None,
                 evidence_capture: Optional[EvidenceCaptureInterface] = None):
        self._task_runner = task_runner
        self._review_worker = review_worker
        self._reference_sync = reference_sync
        self._exchange_reader = exchange_reader
        self._hook_installer = hook_installer
        self._review_mode_factory = review_mode_factory
        self._evidence_capture = evidence_capture

    def evidence_commit(self, rev="HEAD", repo="."):
        return self._evidence_capture.commit(rev, repo)

    def evidence_file(self, path, rev="HEAD", lines=None, repo="."):
        return self._evidence_capture.repo_file(path, rev, lines, repo)

    def evidence_run(self, argv, cwd="."):
        return self._evidence_capture.command_run(argv, cwd)

    def evidence_messages(self, agent_id, last=5):
        return self._evidence_capture.agent_messages(agent_id, last)

    def evidence_agent_text(self, agent_id, number):
        return self._evidence_capture.agent_text(agent_id, number)

    def install_hooks(self, settings_path=None) -> dict:
        return self._hook_installer.install(Path(settings_path) if settings_path else None)

    def list_exchanges(self, last: int) -> list[dict]:
        return self._exchange_reader.recent_exchanges(last)

    def cite_exchange(self, local_exchange_id: str) -> ReferenceId:
        return self._reference_sync.sync(local_exchange_id)

    def start_task(self, request: TaskStartRequest) -> str:
        return self._task_runner.start_task(request)

    def stop_task(self, agent_id: str) -> None:
        self._task_runner.stop_task(agent_id)

    def running_tasks(self) -> list[RunningSession]:
        return self._task_runner.running_tasks()

    def ask_reviewer(self, question: str, context_paths: Sequence[Path] = ()) -> str:
        return self._review_worker.ask(question, context_paths)

    def serve_reviews(self, project_id, backend=None, model=None, poll_seconds=5.0, once=False, profile=None,
                      granularity=None):
        choice = ReviewerChoice(profile, backend, model, granularity)
        return run_review_mode(self._review_mode_factory(project_id, choice, poll_seconds), once, project_id)

    def halt(self):
        """In memory: stops every running task (no processes, no marker)."""
        killed = [{"agent_id": s.agent_id, "kind": s.kind, "pid": s.pid, "outcome": "terminated"}
                  for s in self._task_runner.running_tasks() if s.alive]
        for row in killed:
            self._task_runner.stop_task(row["agent_id"])
        return {"halted": True, "killed": killed}

    def resume(self):
        return {"resumed": True, "was_halted": True}

    def review_log(self, review_id=None, last=20):
        return []

    def wait_node(self, project_id, node_id, timeout_seconds=540):
        """In memory: reports right away (no waiting)."""
        running = [s.agent_id for s in self._task_runner.running_tasks() if s.node_id == node_id and s.alive]
        return {"node_id": node_id, "workers_running": running, "open_reviews": 0, "failed_reviews": [],
                "settled": not running, "timed_out": bool(running)}


class RecordingLocalClient(LocalClientInterface):
    """Records (method, arguments); for cli tests."""

    def __init__(self):
        self.calls: list = []

    def _record(self, name: str, **arguments):
        self.calls.append((name, arguments))
        return {"called": name}

    def install_hooks(self, settings_path=None):
        return self._record("install_hooks", settings_path=settings_path)

    def list_exchanges(self, last):
        return self._record("list_exchanges", last=last)

    def cite_exchange(self, local_exchange_id):
        return self._record("cite_exchange", local_exchange_id=local_exchange_id)

    def evidence_commit(self, rev="HEAD", repo="."):
        return self._record("evidence_commit", rev=rev, repo=repo)

    def evidence_file(self, path, rev="HEAD", lines=None, repo="."):
        return self._record("evidence_file", path=path, rev=rev, lines=lines, repo=repo)

    def evidence_run(self, argv, cwd="."):
        return self._record("evidence_run", argv=list(argv), cwd=cwd)

    def evidence_messages(self, agent_id, last=5):
        return self._record("evidence_messages", agent_id=agent_id, last=last)

    def evidence_agent_text(self, agent_id, number):
        return self._record("evidence_agent_text", agent_id=agent_id, number=number)

    def start_task(self, request):
        return self._record("start_task", request=request)

    def stop_task(self, agent_id):
        return self._record("stop_task", agent_id=agent_id)

    def running_tasks(self):
        return self._record("running_tasks")

    def ask_reviewer(self, question, context_paths=()):
        return self._record("ask_reviewer", question=question, context_paths=tuple(context_paths))

    def serve_reviews(self, project_id, backend=None, model=None, poll_seconds=5.0, once=False, profile=None,
                      granularity=None):
        return self._record("serve_reviews", project_id=project_id, backend=backend, model=model,
                            poll_seconds=poll_seconds, once=once, profile=profile, granularity=granularity)

    def halt(self):
        return self._record("halt")

    def resume(self):
        return self._record("resume")

    def review_log(self, review_id=None, last=20):
        return self._record("review_log", review_id=review_id, last=last)

    def wait_node(self, project_id, node_id, timeout_seconds=540):
        return self._record("wait_node", project_id=project_id, node_id=node_id, timeout_seconds=timeout_seconds)
