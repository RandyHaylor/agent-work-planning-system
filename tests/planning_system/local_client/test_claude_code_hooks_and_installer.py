"""Claude Code capture hooks (to the local cache) and the hook installer (temp settings.json only)."""
from __future__ import annotations

import io
import json

from planning_system.local_client.harness_adapters.claude_code import (
    post_tool_use_capture_askuserquestion_answers as ask_hook)
from planning_system.local_client.harness_adapters.claude_code import user_prompt_submit_hook
from planning_system.local_client.harness_adapters.claude_code.install import (
    ASKUSERQUESTION_MODULE, USER_PROMPT_SUBMIT_MODULE, ClaudeCodeHookInstaller)
from planning_system.local_client.quote_capture.jsonl_exchange_cache import JsonlExchangeCache


def _transcript(tmp_path):
    events = [
        {"type": "user", "message": {"role": "user", "content": "first question"}},
        {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "Shall I use Postgres?"}]}},
    ]
    path = tmp_path / "session.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n")
    return path


def test_user_prompt_submit_writes_verbatim_prompt_and_pre_text_to_local_cache(tmp_path):
    cache = JsonlExchangeCache(tmp_path / "exchanges.jsonl")
    payload = {"session_id": "s1", "prompt": "  yes, Postgres\n", "transcript_path": str(_transcript(tmp_path))}
    output = user_prompt_submit_hook.handle_user_prompt_submit(payload, lambda: cache)
    [exchange] = cache.recent(5)
    assert (exchange.session_id, exchange.kind, exchange.user_message) == ("s1", "prompt", "  yes, Postgres\n")
    assert "Shall I use Postgres?" in exchange.pre_text
    assert exchange.local_id in output["hookSpecificOutput"]["additionalContext"]


def test_a_background_task_notification_is_not_captured_as_the_users_words(tmp_path):
    """Found in the cold-start run (/tmp/mazeu1 exchanges.jsonl): Claude Code delivers a finished background command
    as a prompt starting <task-notification>; it was saved as a user exchange (and announced in the context)."""
    cache = JsonlExchangeCache(tmp_path / "exchanges.jsonl")
    payload = {"session_id": "s1", "prompt": "<task-notification>\n<task-id>b1</task-id>\n</task-notification>",
               "transcript_path": str(_transcript(tmp_path))}
    assert user_prompt_submit_hook.handle_user_prompt_submit(payload, lambda: cache) == {}
    assert cache.recent(5) == []


def test_askuserquestion_context_names_the_exchanges_without_repeating_the_question(tmp_path):
    """Roadmap step 10 (planner context): the question is already in the session; the hook adds only the ids."""
    cache = JsonlExchangeCache(tmp_path / "exchanges.jsonl")
    question = "PROPOSAL: " + "detail; " * 100 + "Do you approve?"
    payload = {"tool_name": "AskUserQuestion", "session_id": "s1",
               "tool_input": {"questions": [{"question": question, "header": "Plan"}], "answers": {question: "Yes"}}}
    context = ask_hook.handle_post_tool_use(payload, cache)["hookSpecificOutput"]["additionalContext"]
    [exchange] = cache.recent(5)
    assert exchange.local_id in context and "Plan" in context and question not in context and len(context) < 400


def test_user_prompt_submit_never_fails_the_session(tmp_path):
    out = io.StringIO()
    def broken_cache():
        raise RuntimeError("disk gone")
    assert user_prompt_submit_hook.main(io.StringIO('{"prompt": "x"}'), out, broken_cache) == 0
    assert json.loads(out.getvalue()) == {}


def test_askuserquestion_answers_become_local_exchanges(tmp_path):
    cache = JsonlExchangeCache(tmp_path / "exchanges.jsonl")
    payload = {"tool_name": "AskUserQuestion", "session_id": "s1",
               "tool_input": {"questions": [{"question": "Which database?"}, {"question": "Which host?"}],
                              "answers": {"Which host?": "Local", "Which database?": "Postgres"}}}
    ask_hook.handle_post_tool_use(payload, cache)
    assert [(e.kind, e.pre_text, e.user_message) for e in cache.recent(5)] == [
        ("question_answer", "Which database?", "Postgres"), ("question_answer", "Which host?", "Local")]


def test_askuserquestion_keeps_option_descriptions_and_the_full_question(tmp_path):
    """Roadmap step 10: "Only the option label is stored, not its description, and long questions get cut short."
    Payload shape as recorded in the cold-start run's transcript (/tmp/mazeu1, Claude Code 2.1.333): options are
    {label, description}; answers map the question to the chosen label, multi-select labels joined with ", "."""
    cache = JsonlExchangeCache(tmp_path / "exchanges.jsonl")
    long_question = "PROPOSAL: " + "a detail of the plan; " * 150 + "Do you approve?"
    questions = [
        {"question": long_question, "header": "Plan", "multiSelect": False, "options": [
            {"label": "Yes, approve (Recommended)", "description": "Build it as described"},
            {"label": "No", "description": "Change it first"}]},
        {"question": "Which browsers?", "header": "Browsers", "multiSelect": True, "options": [
            {"label": "Chrome", "description": "Current Chrome"}, {"label": "Firefox", "description": "Current Firefox"},
            {"label": "Safari", "description": "Current Safari"}]},
        {"question": "Anything else?", "header": "Else", "multiSelect": False, "options": [
            {"label": "No", "description": "Nothing"}]},
    ]
    payload = {"tool_name": "AskUserQuestion", "session_id": "s1", "tool_input": {"questions": questions},
               "tool_response": {"questions": questions, "annotations": {}, "answers": {
                   long_question: "Yes, approve (Recommended)", "Which browsers?": "Chrome, Firefox",
                   "Anything else?": "Use a dark theme"}}}
    ask_hook.handle_post_tool_use(payload, cache)
    first, second, third = cache.recent(5)
    assert first.pre_text == long_question
    assert first.user_message == "Yes, approve (Recommended): Build it as described"
    assert second.user_message == "Chrome: Current Chrome\nFirefox: Current Firefox"
    assert third.user_message == "Use a dark theme"                 # "Other": the user's own text, verbatim


def test_askuserquestion_ignores_other_tools_and_dismissed_dialogs(tmp_path):
    cache = JsonlExchangeCache(tmp_path / "exchanges.jsonl")
    assert ask_hook.handle_post_tool_use({"tool_name": "Bash", "session_id": "s1"}, cache) == {}
    assert ask_hook.handle_post_tool_use({"tool_name": "AskUserQuestion", "session_id": "s1",
                                          "tool_input": {"answers": {}}}, cache) == {}
    assert cache.recent(5) == []


def test_installer_registers_both_hooks_once_and_keeps_existing_entries(tmp_path):
    settings_path = tmp_path / "settings.json"
    other = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo mine"}]}
    settings_path.write_text(json.dumps({"model": "opus", "hooks": {"PostToolUse": [other]}}))
    installer = ClaudeCodeHookInstaller(settings_path, python_executable="/usr/bin/python3")
    assert installer.ensure_hook_entries() is True
    assert installer.ensure_hook_entries() is False          # idempotent
    data = json.loads(settings_path.read_text())
    assert data["model"] == "opus" and other in data["hooks"]["PostToolUse"]
    commands = [h["command"] for entries in data["hooks"].values() for e in entries for h in e["hooks"]]
    assert commands.count(installer.command_for(USER_PROMPT_SUBMIT_MODULE)) == 1
    assert commands.count(installer.command_for(ASKUSERQUESTION_MODULE)) == 1
    assert list(tmp_path.glob("settings.json.bak.*"))


def test_installer_writes_to_a_given_project_settings_file(tmp_path):
    """Roadmap step 10: install-hooks targets a project's own .claude/settings.json; the default file is untouched."""
    default = tmp_path / "home" / "settings.json"
    project = tmp_path / "proj" / ".claude" / "settings.json"
    result = ClaudeCodeHookInstaller(default, python_executable="/usr/bin/python3").install(project)
    assert result == {"settings": str(project), "changed": True}
    assert ASKUSERQUESTION_MODULE in project.read_text() and not default.exists()


def test_installer_replaces_entries_from_another_interpreter(tmp_path):
    settings_path = tmp_path / "settings.json"
    ClaudeCodeHookInstaller(settings_path, python_executable="/old/python").install()
    ClaudeCodeHookInstaller(settings_path, python_executable="/new/python").install()
    text = settings_path.read_text()
    assert "/old/python" not in text and text.count("/new/python") == 2
