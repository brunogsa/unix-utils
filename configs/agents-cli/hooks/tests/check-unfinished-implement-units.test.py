import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GATE = HOOKS_DIR / "check-unfinished-implement-units.py"
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts/tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
ALLOWED = 0
MID_FLIGHT = 0
NOT_MID_FLIGHT = 1
USAGE_ERROR = 2
BLOCKED = 2


@pytest.fixture
def gate(tmp_path):
    home = tmp_path / "home"
    home.mkdir()

    def run(stdin, args=(), argv=None, *, real_process=False):
        env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"})
        if argv is None and not real_process:
            return run_python_cli(GATE, *args, stdin=stdin, cwd=tmp_path, env=env)
        return subprocess.run(
            [*(argv or [sys.executable, str(GATE)]), *args],
            input=stdin, capture_output=True, text=True, timeout=30,
            cwd=str(tmp_path),
            env=env,
        )

    return run


def stop_payload(session_id, stop_hook_active=False, **fields):
    payload = {"hook_event_name": "Stop", "stop_hook_active": stop_hook_active, **fields}
    if session_id is not None:
        payload["session_id"] = session_id
    return json.dumps(payload)


def write_state(session_id, body, pr_suffix=None):
    name = f"implement_{session_id}_{pr_suffix}.json" if pr_suffix else f"implement_{session_id}.json"
    path = Path("/tmp") / name
    path.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
    return path


def marker_path(session_id):
    return Path(f"/tmp/implement_{session_id}.expected")


def arm(session_id):
    marker_path(session_id).write_text("", encoding="utf-8")


def hold_of(result):
    reply = json.loads(result.stdout)
    assert set(reply) == {"systemMessage"}
    return reply["systemMessage"]


def assert_silent(result):
    assert (result.returncode, result.stdout) == (ALLOWED, ""), result.stderr


class TestMidFlightHold:
    @pytest.mark.parametrize("phase", ["tasks", "gates", "tails"])
    def test_withholds_continuation_when_only_the_working_phase_is_known(self, gate, session_id, phase):
        write_state(session_id, {"phase": phase})

        message = hold_of(gate(stop_payload(session_id)))

        assert session_id in message
        assert "plain run" in message
        assert f"phase '{phase}'" in message
        assert "verif" in message.lower()
        assert "Keep working" not in message

    def test_prints_the_hold_as_indented_json_on_one_trailing_newline(self, gate, session_id):
        write_state(session_id, {"phase": "tasks"})

        result = gate(stop_payload(session_id), real_process=True)

        assert result.returncode == ALLOWED
        assert result.stdout.startswith('{\n  "systemMessage": "Implement run')
        assert result.stdout.endswith('"\n}\n')

    def test_reports_the_first_mid_flight_pr_and_how_many_more_remain(self, gate, session_id):
        write_state(session_id, {"phase": "tasks", "pr_label": "PR-1"}, "pr1")
        write_state(session_id, {"phase": "gates", "pr_label": "PR-2"}, "pr2")
        write_state(session_id, {"phase": "tails", "pr_label": "PR-3"}, "pr3")

        reason = hold_of(gate(stop_payload(session_id)))

        assert "PR 'PR-1' is still in phase 'tasks' (2 more unit(s) still mid-flight)" in reason

    def test_reports_the_second_pr_when_only_it_is_mid_flight(self, gate, session_id):
        write_state(session_id, {"phase": "presented", "pr_label": "PR-1"}, "pr1")
        write_state(session_id, {"phase": "gates", "pr_label": "PR-2"}, "pr2")

        reason = hold_of(gate(stop_payload(session_id)))

        assert "PR 'PR-2' is still in phase 'gates'" in reason
        assert "PR-1" not in reason

    def test_skips_a_corrupt_unit_and_still_reports_a_valid_mid_flight_unit(self, gate, session_id):
        write_state(session_id, "{not valid json", "pr1")
        write_state(session_id, {"phase": "tasks", "pr_label": "PR-2"}, "pr2")

        assert "PR 'PR-2'" in hold_of(gate(stop_payload(session_id)))

    @pytest.mark.parametrize("background_tasks", [[], [{"type": "shell", "id": "bg_01JQZ5"}]],
                             ids=["empty list", "only a shell task"])
    def test_reports_a_mid_flight_unit_when_no_background_agent_will_wake_the_session(
            self, gate, session_id, background_tasks):
        write_state(session_id, {"phase": "tails"})

        assert "phase 'tails'" in hold_of(gate(stop_payload(session_id, background_tasks=background_tasks)))


class TestStopsThatAreAllowed:
    def test_stays_silent_when_the_session_has_no_state_file_and_no_marker(self, gate, session_id):
        assert_silent(gate(stop_payload(session_id)))

    @pytest.mark.parametrize("phase", ["presented", "halted", "blocked"])
    def test_allows_the_stop_once_the_only_unit_left_the_working_phases(self, gate, session_id, phase):
        write_state(session_id, {"phase": phase})

        assert_silent(gate(stop_payload(session_id)))

    def test_allows_the_stop_when_every_pr_unit_halted_or_blocked(self, gate, session_id):
        write_state(session_id, {"phase": "halted", "pr_label": "PR-1"}, "pr1")
        write_state(session_id, {"phase": "blocked", "pr_label": "PR-2"}, "pr2")

        assert_silent(gate(stop_payload(session_id)))

    @pytest.mark.parametrize("body", ["{not valid json", "[1, 2]", ""], ids=["corrupt", "not an object", "empty"])
    def test_skips_a_state_file_that_holds_no_readable_phase(self, gate, session_id, body):
        write_state(session_id, body)

        assert_silent(gate(stop_payload(session_id)))

    def test_stays_silent_on_a_stop_its_own_block_caused(self, gate, session_id):
        write_state(session_id, {"phase": "tasks"})

        assert_silent(gate(stop_payload(session_id, stop_hook_active=True)))

    @pytest.mark.parametrize("task_type", ["subagent", "workflow"])
    def test_allows_a_mid_flight_stop_while_a_background_agent_will_wake_the_session(
            self, gate, session_id, task_type):
        write_state(session_id, {"phase": "tails"})

        result = gate(stop_payload(session_id, background_tasks=[{"type": task_type, "id": "bg_01JQZ4"}]))

        assert_silent(result)

    def test_stays_silent_when_the_payload_names_no_session(self, gate, session_id):
        arm(session_id)

        assert_silent(gate(stop_payload(None)))

    @pytest.mark.parametrize("stdin", ["{not json at all", ""], ids=["malformed", "empty"])
    def test_stays_silent_when_stdin_is_no_json_object(self, gate, stdin):
        assert_silent(gate(stdin))


class TestSkippedStateFileGuard:
    def test_reports_the_missing_state_file_without_requesting_another_turn(self, gate, session_id):
        arm(session_id)

        reason = hold_of(gate(stop_payload(session_id)))

        assert "no state file exists" in reason
        assert f"/tmp/implement_{session_id}.json" in reason
        assert f"/tmp/implement_{session_id}_pr<N>.json" in reason
        assert str(marker_path(session_id)) in reason
        assert "Write the" not in reason

    def test_leaves_the_marker_armed_after_reporting_the_missing_state(self, gate, session_id):
        arm(session_id)

        gate(stop_payload(session_id))

        assert marker_path(session_id).is_file()

    def test_still_reports_missing_state_when_only_a_tmp_notes_file_exists_since_notes_are_no_witness(self, gate, session_id):
        arm(session_id)
        Path(f"/tmp/implement_{session_id}.md").write_text("# notes\n", encoding="utf-8")

        assert "no state file exists" in hold_of(gate(stop_payload(session_id)))

    def test_disarms_the_marker_once_a_real_state_file_exists(self, gate, session_id):
        arm(session_id)
        write_state(session_id, {"phase": "tasks"})

        assert "phase 'tasks'" in hold_of(gate(stop_payload(session_id)))
        assert not marker_path(session_id).exists()

    def test_allows_the_stop_with_the_marker_armed_once_the_state_file_says_presented(self, gate, session_id):
        arm(session_id)
        write_state(session_id, {"phase": "presented"})

        assert_silent(gate(stop_payload(session_id)))

    def test_keeps_the_marker_but_stays_silent_on_a_stop_its_own_block_caused(self, gate, session_id):
        arm(session_id)

        assert_silent(gate(stop_payload(session_id, stop_hook_active=True)))
        assert marker_path(session_id).is_file()

    def test_ignores_a_directory_sitting_on_the_marker_path(self, gate, session_id):
        marker_path(session_id).mkdir()

        assert_silent(gate(stop_payload(session_id)))


class TestCheckQuery:
    @pytest.mark.parametrize("phase", ["tasks", "gates", "tails"])
    def test_answers_mid_flight_with_no_output_for_a_working_phase(self, gate, session_id, phase):
        write_state(session_id, {"phase": phase})

        result = gate(stop_payload(session_id), args=["--check"])

        assert (result.returncode, result.stdout) == (MID_FLIGHT, "")

    @pytest.mark.parametrize("phase", ["presented", "halted", "blocked"])
    def test_answers_not_mid_flight_once_the_unit_left_the_working_phases(self, gate, session_id, phase):
        write_state(session_id, {"phase": phase})

        assert gate(stop_payload(session_id), args=["--check"]).returncode == NOT_MID_FLIGHT

    def test_answers_mid_flight_even_on_a_stop_the_gates_own_block_caused(self, gate, session_id):
        write_state(session_id, {"phase": "tasks"})

        assert gate(stop_payload(session_id, stop_hook_active=True), args=["--check"]).returncode == MID_FLIGHT

    def test_answers_mid_flight_while_a_background_subagent_runs(self, gate, session_id):
        write_state(session_id, {"phase": "tails"})
        payload = stop_payload(session_id, background_tasks=[{"type": "subagent", "id": "bg_01JQZ6"}])

        assert gate(payload, args=["--check"]).returncode == MID_FLIGHT

    def test_answers_not_mid_flight_when_the_session_has_no_state_file(self, gate, session_id):
        assert gate(stop_payload(session_id), args=["--check"]).returncode == NOT_MID_FLIGHT

    def test_answers_not_mid_flight_without_blocking_when_only_the_marker_is_armed(self, gate, session_id):
        arm(session_id)

        result = gate(stop_payload(session_id), args=["--check"])

        assert (result.returncode, result.stdout) == (NOT_MID_FLIGHT, "")

    def test_leaves_the_marker_untouched(self, gate, session_id):
        arm(session_id)
        write_state(session_id, {"phase": "presented"})

        gate(stop_payload(session_id), args=["--check"])

        assert marker_path(session_id).is_file()

    def test_rejects_an_unknown_argument_with_a_usage_error_naming_it(self, gate, session_id):
        write_state(session_id, {"phase": "tasks"})

        result = gate(stop_payload(session_id), args=["--chek"], real_process=True)

        assert result.returncode == USAGE_ERROR
        assert result.stderr == (
            "check-unfinished-implement-units: unknown argument '--chek' (expected no argument, or --check)\n"
        )
