"""CLI and in-process tests for the spec-reviewer and
plan-reviewer round cap.

Each test writes a session transcript as JSONL under tmp_path,
in the record shapes Claude Code writes to
~/.claude/projects/<project>/<session>.jsonl, then pipes a
PreToolUse payload pointing at it into the hook. Empty stdout
is the hook's allow signal, otherwise
hookSpecificOutput.permissionDecision is.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).parent.parent / "check-review-round-cap.py"
sys.path.insert(0, str(SCRIPT.parent.parent / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SPEC_REVIEWER = "spec-reviewer"
PLAN_REVIEWER = "plan-reviewer"
SPEC_PATH = "/Users/dev/projects/billing-api/spec_invoice-retry.md"
SPEC_NAME = "spec_invoice-retry.md"
OTHER_SPEC_PATH = "/Users/dev/projects/billing-api/spec_refund-flow.md"
PLAN_PATH = "/Users/dev/projects/billing-api/plan_invoice-retry.md"
PLAN_NAME = "plan_invoice-retry.md"
OTHER_PLAN_PATH = "/Users/dev/projects/billing-api/plan_refund-flow.md"
ROUND_CAP = 2


def _spec_review_prompt(spec_path):
    return f"Review the spec at {spec_path} for completeness, consistency and failure-mode coverage."


def _plan_review_prompt(plan_path, spec_path=SPEC_PATH):
    return f"Review the plan `{plan_path}` against its spec `{spec_path}` for criterion-to-test match."


class TranscriptBuilder:
    """Appends records shaped like a real Claude Code session
    transcript, numbering ids so every record is distinct."""

    def __init__(self):
        self.records = []

    def _next_id(self):
        return f"{len(self.records):04d}"

    def _timestamp(self):
        return f"2026-12-17T10:{len(self.records) // 60:02d}:{len(self.records) % 60:02d}.000Z"

    def user_record(self, content, **fields):
        self.records.append({
            "parentUuid": None,
            "isSidechain": False,
            "type": "user",
            "uuid": f"user-{self._next_id()}",
            "timestamp": self._timestamp(),
            "message": {"role": "user", "content": content},
            **fields,
        })
        return self

    def typed_user_message(self, text):
        return self.user_record(text, origin={"kind": "human"}, promptSource="typed")

    def queued_user_message(self, text):
        return self.user_record(text, origin={"kind": "human"}, promptSource="queued")

    def agent_dispatch(self, subagent_type, prompt, *, is_sidechain=False, block_type="tool_use"):
        tool_use_id = f"toolu_{self._next_id()}"
        self.records.append({
            "parentUuid": None,
            "isSidechain": is_sidechain,
            "type": "assistant",
            "uuid": f"assistant-{self._next_id()}",
            "timestamp": self._timestamp(),
            "message": {
                "model": "claude-opus-5-5",
                "type": "message",
                "role": "assistant",
                "content": [{
                    "type": block_type,
                    "id": tool_use_id,
                    "name": "Agent",
                    "input": {
                        "description": f"Run {subagent_type}",
                        "subagent_type": subagent_type,
                        "prompt": prompt,
                    },
                }],
            },
        })
        return self.tool_result(
            tool_use_id, "Findings: 3 open questions remain in the failure-modes section.", isSidechain=is_sidechain,
        )

    def tool_result(self, tool_use_id, text, **fields):
        return self.user_record(
            [{"tool_use_id": tool_use_id, "type": "tool_result", "content": text, "is_error": False}], **fields,
        )

    def write(self, path):
        path.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in self.records), encoding="utf-8")
        return path


def _claude_payload(transcript_path, tool_input, tool_name="Agent"):
    return {
        "session_id": "97dcab3e-d1e4-48f0-aa8c-d067f343b7b1",
        "transcript_path": str(transcript_path),
        "cwd": "/Users/dev/projects/billing-api",
        "permission_mode": "default",
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
    }


def _agent_input(subagent_type, prompt):
    return {"description": f"Run {subagent_type}", "subagent_type": subagent_type, "prompt": prompt}


def _run_hook(stdin_text):
    return run_python_cli(SCRIPT, stdin=stdin_text)


def _launch_hook(stdin_text):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=stdin_text,
        capture_output=True,
        text=True,
    )


def _run_dispatch(tmp_path, transcript, tool_input, tool_name="Agent", run_hook=_run_hook):
    transcript_path = transcript.write(tmp_path / "session.jsonl")
    return run_hook(json.dumps(_claude_payload(transcript_path, tool_input, tool_name)))


def _decision(result):
    if not result.stdout.strip():
        return "allow"
    output = json.loads(result.stdout)
    return output.get("hookSpecificOutput", {}).get("permissionDecision", "allow")


def _deny_reason(result):
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]


def _assert_silent_allow(result):
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


REVIEWERS = [
    pytest.param(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH), SPEC_NAME, id="spec-reviewer"),
    pytest.param(PLAN_REVIEWER, _plan_review_prompt(PLAN_PATH), PLAN_NAME, id="plan-reviewer"),
]


def _transcript_with_rounds(subagent_type, prompt, rounds):
    transcript = TranscriptBuilder().typed_user_message("Write the spec for invoice retries and get it reviewed.")
    for _ in range(rounds):
        transcript.agent_dispatch(subagent_type, prompt)
    return transcript


@pytest.fixture
def hook_module(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("hooks.check-review-round-cap", SCRIPT)
    assert spec is not None and spec.loader is not None
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    return hook


@pytest.fixture
def in_process_hook(monkeypatch, capsys, hook_module):
    def run_hook(stdin_text):
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_text))
        hook_module.main()
        output = capsys.readouterr()
        return subprocess.CompletedProcess([str(SCRIPT)], 0, output.out, output.err)

    return run_hook


@pytest.fixture(params=["cli", "in-process"])
def hook_entrypoint(request):
    if request.param == "cli":
        return _launch_hook
    return request.getfixturevalue("in_process_hook")


@pytest.mark.parametrize("reviewer, unrelated_prompt", [
    pytest.param(["spec-editor"], "Apply the open findings.", id="malformed-reviewer"),
    pytest.param("reviewer", _spec_review_prompt(SPEC_PATH), id="general-reviewer"),
    pytest.param(SPEC_REVIEWER, "Review the spec pasted below for completeness.", id="no-document-name"),
])
def test_keeps_the_review_cap_after_an_unrelated_dispatch(tmp_path, in_process_hook, reviewer, unrelated_prompt):
    prompt = _spec_review_prompt(SPEC_PATH)
    transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP)
    transcript.agent_dispatch(reviewer, unrelated_prompt)

    result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=in_process_hook)

    assert _decision(result) == "deny"
    assert SPEC_NAME in _deny_reason(result)


def test_uses_the_total_round_count_and_points_to_the_review_loop_rule_when_denying(tmp_path, in_process_hook):
    prompt = _spec_review_prompt(SPEC_PATH)
    transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP + 1)

    result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=in_process_hook)

    assert _decision(result) == "deny"
    reason = _deny_reason(result)
    assert f"already reviewed {SPEC_NAME} 3 times" in reason
    assert "report the open findings to the user and let them decide whether another review round is worth it." in reason
    assert reason.rsplit(". ", 1)[-1] == "Rule: dispatch-and-verify-agent skill, section Review loops."


@pytest.mark.parametrize("prefix", ["{", '{"type":"assistant","message":"incomplete assistant message"}'])
def test_keeps_counting_later_reviews_after_a_malformed_transcript_entry(tmp_path, in_process_hook, prefix):
    prompt = _spec_review_prompt(SPEC_PATH)
    transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP).write(tmp_path / "session.jsonl")
    transcript.write_text(prefix + "\n" + transcript.read_text(encoding="utf-8"), encoding="utf-8")

    result = in_process_hook(json.dumps(_claude_payload(transcript, _agent_input(SPEC_REVIEWER, prompt))))

    assert _decision(result) == "deny"


def test_reads_utf8_transcripts_with_an_ascii_default(tmp_path, in_process_hook, hook_module, monkeypatch):
    prompt = _spec_review_prompt(SPEC_PATH)
    transcript = TranscriptBuilder().typed_user_message("Review the résumé of the invoice retries.")
    for _ in range(ROUND_CAP):
        transcript.agent_dispatch(SPEC_REVIEWER, prompt)

    def open_with_ascii_default(path, *, encoding=None):
        return open(path, encoding=encoding or "ascii")

    monkeypatch.setattr(hook_module, "open", open_with_ascii_default, raising=False)

    result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=in_process_hook)

    assert _decision(result) == "deny"


class TestRoundCap:
    @pytest.mark.parametrize("subagent_type, prompt, document", REVIEWERS)
    def test_should_deny_a_third_review_of_the_same_document_by_the_same_reviewer_since_the_last_user_message(
        self, tmp_path, subagent_type, prompt, document,
    ):
        transcript = _transcript_with_rounds(subagent_type, prompt, ROUND_CAP)

        result = _run_dispatch(tmp_path, transcript, _agent_input(subagent_type, prompt), run_hook=_launch_hook)

        assert result.returncode == 0, result.stderr
        assert _decision(result) == "deny"

    @pytest.mark.parametrize("subagent_type, prompt, document", REVIEWERS)
    def test_should_name_the_reviewer_the_document_and_the_round_count_and_point_the_caller_to_the_user_when_denying(
        self, tmp_path, subagent_type, prompt, document,
    ):
        transcript = _transcript_with_rounds(subagent_type, prompt, ROUND_CAP)

        result = _run_dispatch(tmp_path, transcript, _agent_input(subagent_type, prompt))

        assert _decision(result) == "deny"
        reason = _deny_reason(result)
        assert subagent_type in reason
        assert document in reason
        assert str(ROUND_CAP) in reason
        assert "report" in reason.lower()
        assert "user" in reason.lower()

    def test_should_count_rounds_by_document_file_name_when_earlier_rounds_named_it_by_absolute_path_and_this_one_by_bare_name(
        self, tmp_path,
    ):
        transcript = _transcript_with_rounds(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH), ROUND_CAP)

        result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_NAME)))

        assert _decision(result) == "deny"

    def test_should_deny_a_third_round_after_a_user_message_when_two_rounds_already_ran_since_that_message(self, tmp_path):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP)
        transcript.typed_user_message("Run one more review round on the spec.")
        transcript.agent_dispatch(SPEC_REVIEWER, prompt)
        transcript.agent_dispatch(SPEC_REVIEWER, prompt)

        result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt))

        assert _decision(result) == "deny"


class TestUserMessageReset:
    @pytest.mark.parametrize("flag", ["isMeta", "isCompactSummary", "isSidechain"])
    def test_keeps_the_cap_when_a_flagged_record_claims_human_origin(self, tmp_path, in_process_hook, flag):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP)
        transcript.user_record("Review the spec again.", origin={"kind": "human"}, **{flag: True})

        result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=in_process_hook)

        assert _decision(result) == "deny"

    @pytest.mark.parametrize("add_user_message", [
        pytest.param(lambda transcript: transcript.typed_user_message("Run one more review round on the spec."), id="typed"),
        pytest.param(lambda transcript: transcript.queued_user_message("Review it again please."), id="queued-while-working"),
    ])
    def test_should_allow_another_round_once_the_user_sends_a_message_after_the_capped_rounds(
        self, tmp_path, add_user_message, hook_entrypoint,
    ):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP)
        add_user_message(transcript)

        result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=hook_entrypoint)

        _assert_silent_allow(result)

    # Each of these lands in the transcript as a "user" record
    # without the user typing anything, so none may reopen the
    # cap: a background reviewer's completion notice alone
    # would otherwise reset it every round.
    @pytest.mark.parametrize("add_nonuser_record", [
        pytest.param(
            lambda transcript: transcript.tool_result("toolu_9999", "(Bash completed with no output)"),
            id="tool-result",
        ),
        pytest.param(
            lambda transcript: transcript.user_record(
                "<task-notification> <task-id>a62bbf924d5747632</task-id> <status>completed</status> "
                "<summary>spec-reviewer finished</summary> </task-notification>",
                origin={"kind": "task-notification", "producer": "session-task"}, promptSource="system",
            ),
            id="background-task-notification",
        ),
        pytest.param(
            lambda transcript: transcript.user_record(
                [{"type": "text", "text": "Base directory for this skill: /Users/dev/.claude/skills/to-spec\n\n# To Spec"}],
                isMeta=True,
            ),
            id="skill-load-text",
        ),
        pytest.param(
            lambda transcript: transcript.user_record(
                "This session is being continued from a previous conversation that ran out of context.",
                isCompactSummary=True,
            ),
            id="compaction-summary",
        ),
    ])
    def test_should_keep_the_cap_when_only_records_the_user_did_not_type_follow_the_capped_rounds(
        self, tmp_path, add_nonuser_record, hook_entrypoint,
    ):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP)
        add_nonuser_record(transcript)

        result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=hook_entrypoint)

        assert _decision(result) == "deny"


class TestAllowedDispatches:
    def test_ignores_text_that_looks_like_a_review_dispatch(self, tmp_path, in_process_hook):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP - 1)
        transcript.agent_dispatch(SPEC_REVIEWER, prompt, block_type="text")

        result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=in_process_hook)

        _assert_silent_allow(result)

    def test_ignores_a_review_of_the_same_document_in_a_background_transcript(self, tmp_path, in_process_hook):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP - 1)
        transcript.agent_dispatch(SPEC_REVIEWER, prompt, is_sidechain=True)

        result = _run_dispatch(tmp_path, transcript, _agent_input(SPEC_REVIEWER, prompt), run_hook=in_process_hook)

        _assert_silent_allow(result)

    @pytest.mark.parametrize("prior_dispatches, tool_input", [
        pytest.param([], _agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)), id="first-round"),
        pytest.param(
            [(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH))],
            _agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)),
            id="second-round",
        ),
        pytest.param(
            [(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH))] * ROUND_CAP,
            _agent_input(SPEC_REVIEWER, _spec_review_prompt(OTHER_SPEC_PATH)),
            id="different-spec",
        ),
        pytest.param(
            [(PLAN_REVIEWER, _plan_review_prompt(PLAN_PATH))] * ROUND_CAP,
            _agent_input(PLAN_REVIEWER, _plan_review_prompt(OTHER_PLAN_PATH)),
            id="different-plan-citing-the-same-spec",
        ),
        pytest.param(
            [(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)), (PLAN_REVIEWER, _spec_review_prompt(SPEC_PATH))],
            _agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)),
            id="earlier-rounds-split-across-both-reviewers",
        ),
        pytest.param(
            [(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH))] * ROUND_CAP,
            _agent_input("reviewer", _spec_review_prompt(SPEC_PATH)),
            id="general-reviewer-agent",
        ),
        pytest.param(
            [(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH))] * ROUND_CAP,
            _agent_input("spec-editor", f"Apply these review findings to {SPEC_PATH}: tighten the retry limits."),
            id="spec-editor-agent",
        ),
        pytest.param(
            [(SPEC_REVIEWER, "Review the spec pasted below for completeness.")] * ROUND_CAP,
            _agent_input(SPEC_REVIEWER, "Review the spec pasted below for completeness."),
            id="reviewer-prompt-naming-no-spec-or-plan-file",
        ),
    ])
    def test_should_allow_silently_a_dispatch_the_round_cap_does_not_cover(self, tmp_path, prior_dispatches, tool_input):
        transcript = TranscriptBuilder().typed_user_message("Write the spec for invoice retries and get it reviewed.")
        for subagent_type, prompt in prior_dispatches:
            transcript.agent_dispatch(subagent_type, prompt)

        result = _run_dispatch(tmp_path, transcript, tool_input)

        _assert_silent_allow(result)

    @pytest.mark.parametrize("tool_input", [
        pytest.param({"command": f"cat {SPEC_PATH}"}, id="shell-command"),
        pytest.param(_agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)), id="review-shaped-input"),
    ])
    def test_should_allow_silently_a_tool_call_other_than_agent_dispatch(self, tmp_path, hook_entrypoint, tool_input):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP)

        result = _run_dispatch(tmp_path, transcript, tool_input, tool_name="Bash", run_hook=hook_entrypoint)

        _assert_silent_allow(result)

    def test_leaves_the_transcript_unopened_for_an_uncapped_agent(
        self, tmp_path, in_process_hook, hook_module, monkeypatch,
    ):
        transcript = _transcript_with_rounds(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH), ROUND_CAP)
        transcript_open = Mock(wraps=open)
        monkeypatch.setattr(hook_module, "open", transcript_open, raising=False)

        result = _run_dispatch(
            tmp_path, transcript, _agent_input("spec-editor", "Apply the open findings."), run_hook=in_process_hook,
        )

        _assert_silent_allow(result)
        transcript_open.assert_not_called()


class TestFailOpen:
    def test_should_allow_silently_when_stdin_is_not_json(self):
        result = _run_hook("not json{")

        _assert_silent_allow(result)

    def test_should_allow_silently_when_the_payload_carries_no_transcript_path(self):
        payload = _claude_payload("unused", _agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)))
        del payload["transcript_path"]

        result = _run_hook(json.dumps(payload))

        _assert_silent_allow(result)

    def test_should_allow_silently_when_the_transcript_file_does_not_exist(self, tmp_path):
        payload = _claude_payload(tmp_path / "missing.jsonl", _agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)))

        result = _run_hook(json.dumps(payload))

        _assert_silent_allow(result)

    def test_should_allow_silently_when_the_transcript_path_is_a_directory_it_cannot_read(self, tmp_path):
        payload = _claude_payload(tmp_path, _agent_input(SPEC_REVIEWER, _spec_review_prompt(SPEC_PATH)))

        result = _run_hook(json.dumps(payload))

        _assert_silent_allow(result)


# The adapter omits Codex spawns and typed turns. A Claude
# transcript that would block must pass on Codex.
class TestCodex:
    @pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
    def test_should_allow_silently_a_codex_spawn_of_a_capped_reviewer_since_codex_records_hold_no_countable_rounds(
        self, tmp_path, tool_name,
    ):
        prompt = _spec_review_prompt(SPEC_PATH)
        transcript_path = _transcript_with_rounds(SPEC_REVIEWER, prompt, ROUND_CAP).write(tmp_path / "rollout.jsonl")
        payload = {
            "session_id": "01a22cac-a022-7872-a417-a5f1d687878f",
            "turn_id": "019a7c3e-5b21-7d40-9f8e-2c6b1a4d8e90",
            "transcript_path": str(transcript_path),
            "cwd": "/Users/dev/projects/billing-api",
            "hook_event_name": "PreToolUse",
            "tool_name": tool_name,
            "tool_input": {"agent_type": SPEC_REVIEWER, "message": prompt, "fork_turns": "none"},
        }

        result = _run_hook(json.dumps(payload))

        _assert_silent_allow(result)
