import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "build-implement-invocation-marker.py"
SHIM = HOOKS_DIR / "build-implement-invocation-marker.sh"


@pytest.fixture
def session_id():
    sid = f"pymarker-{uuid.uuid4().hex[:8]}"
    yield sid
    for path in Path("/tmp").glob(f"implement_{sid}*"):
        if path.is_dir() and not path.is_symlink():
            path.rmdir()
        else:
            path.unlink()


@pytest.fixture
def hook(tmp_path):
    home = tmp_path / "home"
    home.mkdir()

    def run(stdin, argv=None):
        return subprocess.run(
            argv or [sys.executable, str(HOOK)],
            input=stdin, capture_output=True, text=True, timeout=30,
            cwd=str(tmp_path),
            env={"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"},
        )

    return run


def prompt_payload(session_id, prompt):
    payload = {"hook_event_name": "UserPromptSubmit", "cwd": "/tmp"}
    if session_id is not None:
        payload["session_id"] = session_id
    if prompt is not None:
        payload["prompt"] = prompt
    return json.dumps(payload)


def marker_path(session_id):
    return Path(f"/tmp/implement_{session_id}.expected")


def assert_inert(result):
    # stdout becomes conversation context and a non-zero
    # exit interferes with the human's prompt.
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


class TestArmingTheMarker:
    @pytest.mark.parametrize("prompt", ["/implement 5, 6", "/implement", "   /implement PR-1", "/implement\tPR-2"],
                             ids=["task ids", "bare", "leading spaces", "tab after the command"])
    def test_writes_the_marker_for_a_typed_implement_command(self, hook, session_id, prompt):
        result = hook(prompt_payload(session_id, prompt))

        assert_inert(result)
        assert marker_path(session_id).is_file()

    def test_names_the_state_file_the_skill_owes_without_echoing_the_prompt(self, hook, session_id):
        hook(prompt_payload(session_id, "/implement 5 secret-looking words"))

        assert marker_path(session_id).read_text(encoding="utf-8") == (
            f"/implement was invoked in session {session_id}; implement/SKILL.md §2.3 "
            f"must write /tmp/implement_{session_id}.json\n"
        )

    def test_rearms_the_marker_when_the_same_session_invokes_implement_twice(self, hook, session_id):
        hook(prompt_payload(session_id, "/implement 5"))
        marker_path(session_id).unlink()

        result = hook(prompt_payload(session_id, "/implement 6"))

        assert_inert(result)
        assert marker_path(session_id).is_file()


class TestPromptsThatDoNotArm:
    @pytest.mark.parametrize("prompt", [
        "please implement the parser, then implement the tests",
        "/implement-something 5",
        "later I will run /implement 5",
    ], ids=["prose mention", "different command sharing the prefix", "command not at the start"])
    def test_writes_no_marker_for_a_prompt_that_is_no_implement_command(self, hook, session_id, prompt):
        result = hook(prompt_payload(session_id, prompt))

        assert_inert(result)
        assert not marker_path(session_id).exists()

    def test_writes_no_marker_when_the_payload_carries_no_prompt(self, hook, session_id):
        result = hook(prompt_payload(session_id, None))

        assert_inert(result)
        assert not marker_path(session_id).exists()


class TestFailingOpen:
    def test_stays_inert_when_the_payload_carries_no_session_id(self, hook):
        assert_inert(hook(prompt_payload(None, "/implement 5")))

    @pytest.mark.parametrize("stdin", ["{not json at all", "", "[1, 2]"], ids=["malformed", "empty", "not an object"])
    def test_stays_inert_when_stdin_is_no_json_object(self, hook, stdin):
        assert_inert(hook(stdin))

    def test_stays_inert_when_a_directory_occupies_the_marker_path(self, hook, session_id):
        marker_path(session_id).mkdir()

        assert_inert(hook(prompt_payload(session_id, "/implement 5")))


class TestLegacyShellRegistration:
    def test_writes_the_marker_through_the_legacy_shell_name(self, hook, session_id):
        result = hook(prompt_payload(session_id, "/implement 5"), argv=["bash", str(SHIM)])

        assert_inert(result)
        assert marker_path(session_id).is_file()

    def test_keeps_the_prompt_flowing_when_the_python_hook_crashes(self, hook, tmp_path, session_id):
        shim = tmp_path / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / HOOK.name).write_text("raise RuntimeError('marker hook broke')\n", encoding="utf-8")

        result = hook(prompt_payload(session_id, "/implement 5"), argv=["bash", str(shim)])

        assert_inert(result)
        assert "marker hook broke" in result.stderr
