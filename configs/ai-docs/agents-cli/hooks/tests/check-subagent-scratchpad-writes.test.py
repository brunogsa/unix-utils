"""Prove check-subagent-scratchpad-writes keeps subagents off
the main session's notes file.

Each test drives the real
hooks/check-subagent-scratchpad-writes.py as a subprocess with a
PreToolUse JSON payload on stdin, the way Claude Code does. A
subagent call is one whose payload carries agent_id, the field
the hooks docs mark as present only inside a subagent
(https://code.claude.com/docs/en/hooks).
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crashing_adapter import (
    CRASH_MESSAGE,
    run_hook_with_crashing_adapter,
)

HOOK = Path(__file__).resolve().parent.parent / "check-subagent-scratchpad-writes.py"
SETTINGS = Path(__file__).resolve().parent.parent.parent / "settings.json"
GUARD_COMMAND = "python3 ~/.claude/hooks/check-subagent-scratchpad-writes.py"

# Every built-in tool that can create or modify a file by
# path: Write and Edit per the hooks reference, NotebookEdit
# per https://code.claude.com/docs/en/tools-reference;
#
# MultiEdit, as the sibling check-new-en-and-em-dashes matcher
# covers it.
WRITE_CAPABLE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")

MAIN_SESSION_NOTES = (
    "/private/tmp/claude-503/-Users-brunoagostini-workspace-code-integrator/"
    "81abc238-9589-4508-b367-c031afb21e3d/scratchpad/notes.md"
)
SUBAGENT_ID = "a3f9c2e17b04d5e6"
SUBAGENT_TYPE = "reviewer"


def run_hook(payload=None, raw=None):
    stdin_text = raw if raw is not None else json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=30,
    )


def write_call(file_path, agent_id=None, agent_type=None):
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": file_path, "content": "# Findings\n"},
    }
    if agent_id is not None:
        payload["agent_id"] = agent_id
    if agent_type is not None:
        payload["agent_type"] = agent_type
    return payload


def edit_call(file_path, agent_id=None, agent_type=None):
    payload = write_call(file_path, agent_id, agent_type)
    payload["tool_name"] = "Edit"
    payload["tool_input"] = {
        "file_path": file_path,
        "old_string": "## Findings",
        "new_string": "## Findings\n- verdict persisted",
    }
    return payload


class SubagentNotesGuardTestCase(unittest.TestCase):
    def assert_left_to_normal_flow(self, payload=None, raw=None):
        result = run_hook(payload, raw)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def assert_denied(self, payload):
        result = run_hook(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        assert result.stdout.strip(), "expected a deny decision"
        decision = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        return decision["permissionDecisionReason"]


class SubagentWriteToMainSessionNotesTest(SubagentNotesGuardTestCase):
    def test_should_deny_a_subagent_writing_the_main_session_notes_file(self):
        self.assert_denied(
            write_call(MAIN_SESSION_NOTES, SUBAGENT_ID, SUBAGENT_TYPE)
        )

    def test_should_point_the_denied_subagent_at_a_notes_file_named_after_its_type(self):
        reason = self.assert_denied(
            write_call(MAIN_SESSION_NOTES, SUBAGENT_ID, SUBAGENT_TYPE)
        )
        self.assertIn("reviewer-notes.md", reason)
        self.assertIn("own work dir", reason)

    def test_should_deny_a_subagent_reaching_the_notes_file_through_a_parent_dir_segment(self):
        sneaky_path = MAIN_SESSION_NOTES.replace(
            "scratchpad/notes.md", "scratchpad/wave1/../notes.md"
        )
        self.assert_denied(write_call(sneaky_path, SUBAGENT_ID, SUBAGENT_TYPE))


class SubagentEditToMainSessionNotesTest(SubagentNotesGuardTestCase):
    def test_should_deny_a_subagent_editing_the_main_session_notes_file(self):
        reason = self.assert_denied(
            edit_call(MAIN_SESSION_NOTES, SUBAGENT_ID, SUBAGENT_TYPE)
        )
        self.assertIn("reviewer-notes.md", reason)


class WritesLeftToNormalPermissionFlowTest(SubagentNotesGuardTestCase):
    def test_should_leave_the_main_session_writing_its_own_notes_file_alone(self):
        self.assert_left_to_normal_flow(write_call(MAIN_SESSION_NOTES))

    def test_should_leave_the_main_session_editing_its_own_notes_file_alone(self):
        self.assert_left_to_normal_flow(edit_call(MAIN_SESSION_NOTES))

    def test_should_leave_a_main_session_started_with_an_agent_flag_writing_its_notes_alone(self):
        # An --agent session carries agent_type without
        # agent_id; it is still the main thread, the notes
        # file's owner.
        self.assert_left_to_normal_flow(
            write_call(MAIN_SESSION_NOTES, agent_type="tdd-green-coder")
        )

    def test_should_leave_a_subagent_writing_a_review_wave_file_under_tmp_alone(self):
        self.assert_left_to_normal_flow(
            write_call("/tmp/auto-review.Xk3p9Q/wave1.md", SUBAGENT_ID, SUBAGENT_TYPE)
        )

    def test_should_leave_a_subagent_writing_its_own_typed_notes_file_in_the_scratchpad_alone(self):
        own_notes = MAIN_SESSION_NOTES.replace("notes.md", "reviewer-notes.md")
        self.assert_left_to_normal_flow(
            write_call(own_notes, SUBAGENT_ID, SUBAGENT_TYPE)
        )

    def test_should_leave_a_subagent_writing_a_notes_file_outside_any_scratchpad_alone(self):
        self.assert_left_to_normal_flow(
            write_call(
                "/Users/brunoagostini/workspace/code/integrator/notes.md",
                SUBAGENT_ID,
                SUBAGENT_TYPE,
            )
        )

    def test_should_fail_open_on_unparseable_input(self):
        self.assert_left_to_normal_flow(raw="{not json")


class EveryWriteCapableToolTest(SubagentNotesGuardTestCase):
    def test_should_run_the_guard_for_every_write_capable_tool(self):
        pre_tool_use = json.loads(SETTINGS.read_text())["hooks"]["PreToolUse"]
        for tool in WRITE_CAPABLE_TOOLS:
            with self.subTest(tool=tool):
                guarding_entries = [
                    entry
                    for entry in pre_tool_use
                    if re.fullmatch(entry.get("matcher", ""), tool)
                    and any(h.get("command") == GUARD_COMMAND for h in entry["hooks"])
                ]
                self.assertTrue(guarding_entries, f"{tool} never reaches the guard")

    def test_should_deny_a_subagent_editing_the_notes_file_as_a_notebook(self):
        self.assert_denied(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "NotebookEdit",
                "tool_input": {
                    "notebook_path": MAIN_SESSION_NOTES,
                    "new_source": "# Findings",
                },
                "agent_id": SUBAGENT_ID,
                "agent_type": SUBAGENT_TYPE,
            }
        )

    def test_should_deny_a_subagent_multi_editing_the_main_session_notes_file(self):
        payload = edit_call(MAIN_SESSION_NOTES, SUBAGENT_ID, SUBAGENT_TYPE)
        payload["tool_name"] = "MultiEdit"
        payload["tool_input"] = {
            "file_path": MAIN_SESSION_NOTES,
            "edits": [{"old_string": "## Findings", "new_string": "## Done"}],
        }
        self.assert_denied(payload)


class DisguisedPathToMainSessionNotesTest(SubagentNotesGuardTestCase):
    def test_should_deny_a_subagent_writing_the_notes_file_in_another_letter_case(self):
        # macOS APFS is case-insensitive by default, so each
        # variant opens the very same notes file.
        for variant in ("Scratchpad/NOTES.md", "scratchpad/Notes.md"):
            with self.subTest(variant=variant):
                disguised = MAIN_SESSION_NOTES.replace("scratchpad/notes.md", variant)
                self.assert_denied(write_call(disguised, SUBAGENT_ID, SUBAGENT_TYPE))

    def test_should_deny_a_subagent_writing_the_notes_file_through_a_symlinked_dir(self):
        with tempfile.TemporaryDirectory() as session_dir:
            scratchpad = Path(session_dir) / "scratchpad"
            scratchpad.mkdir()
            (scratchpad / "notes.md").write_text("## Findings\n")
            alias = Path(session_dir) / "review-scratch"
            os.symlink(scratchpad, alias)
            self.assert_denied(
                write_call(str(alias / "notes.md"), SUBAGENT_ID, SUBAGENT_TYPE)
            )


def write_call_naming_scratchpad(file_path, scratchpad_dir, cwd=None):
    payload = write_call(file_path, SUBAGENT_ID, SUBAGENT_TYPE)
    payload["scratchpad_dir"] = scratchpad_dir
    if cwd is not None:
        payload["cwd"] = cwd
    return payload


class PayloadNamesTheSessionScratchpadTest(SubagentNotesGuardTestCase):
    # Claude Code sends the session's scratchpad as
    # scratchpad_dir:
    # https://code.claude.com/docs/en/hooks#common-input-fields
    def test_should_leave_a_subagent_writing_notes_in_a_made_up_session_scratchpad_alone(self):
        fixture_notes = "/tmp/agent-cli/codex/019b3c52-0000-7000-8000-000000000000/scratchpad/notes.md"
        self.assert_left_to_normal_flow(
            write_call_naming_scratchpad(fixture_notes, os.path.dirname(MAIN_SESSION_NOTES))
        )

    def test_should_deny_a_subagent_writing_the_session_notes_whatever_the_scratchpad_dir_is_named(self):
        session_scratchpad = "/private/tmp/claude-503/s/419233900758/session-scratch"
        self.assert_denied(
            write_call_naming_scratchpad(f"{session_scratchpad}/notes.md", session_scratchpad)
        )

    def test_should_deny_a_subagent_writing_the_session_notes_through_a_symlinked_dir(self):
        with tempfile.TemporaryDirectory() as session_dir:
            scratchpad = Path(session_dir) / "scratchpad"
            scratchpad.mkdir()
            alias = Path(session_dir) / "review-scratch"
            os.symlink(scratchpad, alias)
            self.assert_denied(
                write_call_naming_scratchpad(str(alias / "notes.md"), str(scratchpad))
            )

    def test_should_deny_a_subagent_writing_the_session_notes_in_another_letter_case(self):
        session_scratchpad = "/private/tmp/claude-503/s/419233900758/session-scratch"
        self.assert_denied(
            write_call_naming_scratchpad(f"{session_scratchpad.upper()}/NOTES.md", session_scratchpad)
        )

    def test_should_deny_any_scratchpad_notes_when_the_payload_scratchpad_is_not_an_absolute_path(self):
        self.assert_denied(write_call_naming_scratchpad(MAIN_SESSION_NOTES, "scratchpad"))


class OtherSpellingOfTheSessionNotesTest(SubagentNotesGuardTestCase):
    def test_should_deny_a_relative_path_that_the_payload_cwd_resolves_to_the_session_notes(self):
        session_dir = "/private/tmp/claude-503/s/419233900758"
        self.assert_denied(
            write_call_naming_scratchpad(
                "session-scratch/notes.md", f"{session_dir}/session-scratch", cwd=session_dir
            )
        )

    def test_should_deny_a_path_that_climbs_out_and_back_into_the_session_scratchpad(self):
        session_scratchpad = "/private/tmp/claude-503/s/419233900758/session-scratch"
        self.assert_denied(
            write_call_naming_scratchpad(
                f"{session_scratchpad}/../session-scratch/./notes.md", session_scratchpad
            )
        )

    def test_should_deny_the_session_notes_spelled_in_decomposed_unicode(self):
        # APFS treats the composed and decomposed forms of a
        # name as the same file name.
        composed_scratchpad = "/private/tmp/claude-503/s/419233900758/révision"
        decomposed_scratchpad = "/private/tmp/claude-503/s/419233900758/révision"
        self.assert_denied(
            write_call_naming_scratchpad(f"{decomposed_scratchpad}/notes.md", composed_scratchpad)
        )

    def test_should_deny_another_name_hard_linked_to_the_session_notes(self):
        with tempfile.TemporaryDirectory() as session_dir:
            scratchpad = Path(session_dir) / "session-scratch"
            scratchpad.mkdir()
            (scratchpad / "notes.md").write_text("## Findings\n")
            alias = Path(session_dir) / "findings.md"
            os.link(scratchpad / "notes.md", alias)
            self.assert_denied(write_call_naming_scratchpad(str(alias), str(scratchpad)))


class NoFailOpenOnTheNotesFileTest(SubagentNotesGuardTestCase):
    def test_should_still_deny_the_notes_file_when_its_path_cannot_be_resolved_on_disk(self):
        # A NUL byte in a parent dir makes path resolution
        # raise; the guard must not crash into an allow.
        unresolvable = MAIN_SESSION_NOTES.replace("/scratchpad/", "\x00/scratchpad/")
        self.assert_denied(write_call(unresolvable, SUBAGENT_ID, SUBAGENT_TYPE))

    def test_should_check_the_notebook_path_even_when_another_path_field_is_present(self):
        for other_file_path in ("/tmp/auto-review.Xk3p9Q/wave1.md", 7):
            with self.subTest(file_path=other_file_path):
                self.assert_denied(
                    {
                        "hook_event_name": "PreToolUse",
                        "tool_name": "NotebookEdit",
                        "tool_input": {
                            "file_path": other_file_path,
                            "notebook_path": MAIN_SESSION_NOTES,
                        },
                        "agent_id": SUBAGENT_ID,
                        "agent_type": SUBAGENT_TYPE,
                    }
                )


def codex_patch_call(patch_body, agent_id=None):
    """A Codex apply_patch PreToolUse payload.

    The patch text sits in tool_input.command, per
    https://learn.chatgpt.com/docs/hooks
    """
    payload = {
        "hook_event_name": "PreToolUse",
        "turn_id": "turn-7",
        "tool_name": "apply_patch",
        "tool_input": {"command": f"*** Begin Patch\n{patch_body}\n*** End Patch"},
    }
    if agent_id is not None:
        payload["agent_id"] = agent_id
        payload["agent_type"] = SUBAGENT_TYPE
    return payload


class CodexApplyPatchTest(SubagentNotesGuardTestCase):
    def test_should_deny_a_subagent_patching_the_main_session_notes_file(self):
        self.assert_denied(codex_patch_call(
            f"*** Update File: {MAIN_SESSION_NOTES}\n@@\n-old\n+new", SUBAGENT_ID
        ))

    def test_should_deny_a_subagent_adding_the_main_session_notes_file(self):
        self.assert_denied(codex_patch_call(
            f"*** Add File: {MAIN_SESSION_NOTES}\n+# Findings", SUBAGENT_ID
        ))

    def test_should_deny_a_subagent_moving_a_file_onto_the_main_session_notes_file(self):
        self.assert_denied(codex_patch_call(
            f"*** Update File: /tmp/other.md\n*** Move to: {MAIN_SESSION_NOTES}\n@@\n-old\n+new",
            SUBAGENT_ID,
        ))

    def test_should_deny_a_subagent_deleting_the_main_session_notes_file(self):
        self.assert_denied(codex_patch_call(
            f"*** Delete File: {MAIN_SESSION_NOTES}", SUBAGENT_ID
        ))

    def test_should_deny_a_subagent_moving_the_main_session_notes_file_away(self):
        self.assert_denied(codex_patch_call(
            f"*** Update File: {MAIN_SESSION_NOTES}\n*** Move to: /tmp/elsewhere.md\n@@\n-old\n+new",
            SUBAGENT_ID,
        ))

    def test_should_deny_a_subagent_patch_whose_header_has_leading_whitespace(self):
        self.assert_denied(codex_patch_call(
            f"  *** Add File: {MAIN_SESSION_NOTES}\n+# Findings", SUBAGENT_ID
        ))

    def test_should_deny_a_subagent_patch_whose_header_ends_in_a_carriage_return(self):
        self.assert_denied(codex_patch_call(
            f"*** Delete File: {MAIN_SESSION_NOTES}\r", SUBAGENT_ID
        ))

    def test_should_deny_a_subagent_patch_with_an_unknown_marker_naming_it(self):
        reason = self.assert_denied(codex_patch_call(
            "*** Rename File: /tmp/a.md\n*** Add File: /tmp/b.md\n+x", SUBAGENT_ID
        ))
        self.assertIn("Rename File", reason)

    def test_should_leave_a_subagent_patch_of_another_file_alone(self):
        self.assert_left_to_normal_flow(codex_patch_call(
            "*** Update File: /tmp/work/reviewer-notes.md\n@@\n-old\n+new", SUBAGENT_ID
        ))

    def test_should_leave_the_main_session_patching_its_own_notes_alone(self):
        self.assert_left_to_normal_flow(codex_patch_call(
            f"*** Update File: {MAIN_SESSION_NOTES}\n@@\n-old\n+new"
        ))


class CrashFailClosedTest(SubagentNotesGuardTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_should_deny_a_subagent_codex_apply_patch_when_reading_it_crashes_naming_the_error(self):
        result = run_hook_with_crashing_adapter(
            hook=HOOK,
            payload=codex_patch_call("*** Update File: /tmp/other.md\n@@\n-old\n+new", SUBAGENT_ID),
            workdir=self._tmp.name,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        assert result.stdout.strip(), "expected a deny decision"
        decision = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn(CRASH_MESSAGE, decision["permissionDecisionReason"])
        self.assertIn("report", decision["permissionDecisionReason"])
        self.assertNotIn("Use only", decision["permissionDecisionReason"])

    def test_should_let_a_subagent_claude_write_through_when_reading_it_crashes(self):
        result = run_hook_with_crashing_adapter(
            hook=HOOK,
            payload=write_call("/tmp/other.md", SUBAGENT_ID, SUBAGENT_TYPE),
            workdir=self._tmp.name,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
