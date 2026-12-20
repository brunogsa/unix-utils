import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "post-skill-reload-reminder.py"
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

IMPLEMENT_LOAD = '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Skill","input":{"skill":"implement"}}]}}'


def skill_load(name):
    return '{"type":"tool_use","name":"Skill","input":{"skill":"%s"}}' % name


@pytest.fixture
def sandbox(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    return tmp_path


@pytest.fixture
def hook(sandbox, child_process_env):
    def run(stdin, *, launch=False):
        env = child_process_env({"PATH": os.environ["PATH"], "HOME": str(sandbox / "home"), "LANG": "C.UTF-8"})
        if not launch:
            return run_python_cli(HOOK, stdin=stdin, cwd=sandbox, env=env)
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(sandbox),
            env=env,
        )

    return run


@pytest.fixture
def transcript(sandbox):
    def write(*lines):
        path = sandbox / "transcript.jsonl"
        path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        return path

    return write


def compact_payload(transcript_path, **fields):
    return json.dumps({"session_id": "5f0c2a9e-compact", "transcript_path": str(transcript_path), "source": "compact", **fields})


def emitted_directive(result):
    if not result.stdout.strip():
        return ""
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


class TestWhoIsReminded:
    def test_hands_a_compacting_subagent_identified_by_agent_id_no_skill_reload_directive(self, hook, transcript):
        result = hook(compact_payload(transcript(IMPLEMENT_LOAD), agent_id="agent-a3d57f1063a3d"))

        assert result.returncode == 0
        assert emitted_directive(result) == ""

    def test_reminds_a_main_session_started_with_the_agent_flag_to_reload_its_skills(self, hook, transcript):
        result = hook(compact_payload(transcript(IMPLEMENT_LOAD), agent_type="tdd-green-coder"))

        assert "Skills loaded this session (from the transcript): implement." in emitted_directive(result)

    def test_reminds_the_main_session_to_reload_its_skills_when_no_agent_field_is_present(self, hook, transcript):
        result = hook(compact_payload(transcript(IMPLEMENT_LOAD)))

        assert "Skills loaded this session (from the transcript): implement." in emitted_directive(result)

    def test_reminds_the_main_session_when_the_payload_carries_an_empty_agent_id(self, hook, transcript):
        result = hook(compact_payload(transcript(IMPLEMENT_LOAD), agent_id=""))

        assert "implement" in emitted_directive(result)


class TestDirective:
    def test_lists_each_loaded_skill_once_in_name_order(self, hook, transcript):
        path = transcript(skill_load("to-plan"), skill_load("brainstorm-why"), skill_load("to-plan"), skill_load("core:review-pr"))

        directive = emitted_directive(hook(compact_payload(path)))

        assert "(from the transcript): brainstorm-why, core:review-pr, to-plan." in directive

    def test_ignores_a_line_that_only_mentions_a_skill_name_outside_a_skill_tool_call(self, hook, transcript):
        grep_result = '{"type":"tool_result","content":"found \\"skill\\":\\"x\\" and {\\"skill\\":\\"ghost\\"}","name":"Bash","input":{"skill":"ghost"}}'
        path = transcript(IMPLEMENT_LOAD, grep_result)

        directive = emitted_directive(hook(compact_payload(path)))

        assert "ghost" not in directive

    def test_names_brainstorm_why_as_a_procedural_skill_to_reload(self, hook, transcript):
        directive = emitted_directive(hook(compact_payload(transcript(IMPLEMENT_LOAD))))

        assert "'brainstorm-why'" in directive

    def test_does_not_name_the_deleted_bare_brainstorm_skill_as_one_to_reload(self, hook, transcript):
        directive = emitted_directive(hook(compact_payload(transcript(IMPLEMENT_LOAD))))

        assert "'brainstorm'" not in directive

    def test_answers_in_the_session_start_additional_context_envelope(self, hook, transcript):
        result = hook(compact_payload(transcript(IMPLEMENT_LOAD)), launch=True)

        assert json.loads(result.stdout)["hookSpecificOutput"]["hookEventName"] == "SessionStart"


class TestStayingSilent:
    def test_emits_nothing_when_the_transcript_holds_no_skill_load(self, hook, transcript):
        result = hook(compact_payload(transcript('{"type":"user","message":"hello"}')))

        assert result.returncode == 0
        assert result.stdout == ""

    def test_emits_nothing_when_the_transcript_file_is_missing(self, hook, sandbox):
        result = hook(compact_payload(sandbox / "never-written.jsonl"))

        assert result.returncode == 0
        assert result.stdout == ""

    def test_emits_nothing_when_the_payload_names_no_transcript(self, hook):
        result = hook(json.dumps({"session_id": "5f0c2a9e-compact", "source": "compact"}))

        assert result.returncode == 0
        assert result.stdout == ""

    @pytest.mark.parametrize("stdin", ["{not-valid-json", "[1, 2]", ""], ids=["malformed", "not an object", "empty"])
    def test_emits_nothing_when_stdin_is_no_json_object(self, hook, stdin):
        result = hook(stdin)

        assert result.returncode == 0
        assert result.stdout == ""
