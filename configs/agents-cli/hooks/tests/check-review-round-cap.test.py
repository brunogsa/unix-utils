import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "hooks" / "check-review-round-cap.py"
STATE = ROOT / "scripts" / "review-state.py"
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
sys.path.insert(0, str(ROOT / "lib"))
from python_cli import run_python_cli
from review.tests.test_history import assignment, first_round

SPEC = "spec-reviewer"
PLAN = "plan-reviewer"
FINDING = "missing-retry-limit"
ALIAS = "unbounded-invoice-retry"
REVIEW_ID = "invoice-retry"
CONTEXT = "Review context: "


def document_round(expected, index):
    current = first_round()
    revision = expected["revision"]
    current.update(
        review_id=REVIEW_ID, index=index, revision=revision, scope=expected["scope"], criteria=expected["criteria"],
        remaining=[FINDING], candidates=[],
    )
    if index == 1:
        current["candidates"] = [{
            "id": FINDING, "aliases": [ALIAS], "category": "requirement", "evidence": "No limit in the retry policy",
            "ruling": "confirmed", "reason": "An unpaid invoice could retry forever",
            "ruling_id": FINDING, "ruling_round": index, "ruling_revision": revision,
        }]
    else:
        current.update(prior_revision=revision, previous_verdict="fail", comparison="delta", remaining=[ALIAS])
    current["specialists"][0].update(
        name=expected["reviewers"][0], round=index, revision=revision, evidence="Missing retry limit",
    )
    current["checks"][0].update(round=index, revision=revision)
    return current


def save_review(directory, reviewer, index, *, mode="automatic"):
    name = "plan_invoice-retry.md" if reviewer == PLAN else "spec_invoice-retry.md"
    document = directory / name
    document.write_text("Retry the invoice on failure.\n", encoding="utf-8")
    revision = hashlib.sha256(document.read_bytes()).hexdigest()
    expected = dict(
        assignment(revision), review_id=REVIEW_ID, scope=str(document), reviewers=[reviewer],
        criteria=["Bound the number of retries"], mode=mode,
    )
    rounds = [document_round(expected, number) for number in range(1, index + 1)]
    rounds[-1].update(verdict="pending", specialists=[], candidates=[])
    if index == 1:
        rounds[-1]["remaining"] = []
    saved = directory / "review record.json"
    intended = directory / "expected assignment.json"
    saved.write_text(json.dumps({"assignment": expected, "rounds": rounds}))
    intended.write_text(json.dumps(expected))
    return {
        "record": str(saved), "expected_assignment": str(intended),
        "document": str(document), "review_id": REVIEW_ID, "round": index,
    }


def codex_decision(context):
    revision = hashlib.sha256(Path(context["document"]).read_bytes()).hexdigest()
    result = run_python_cli(
        STATE, context["record"], "--expected-assignment", context["expected_assignment"], "--actual-revision", revision,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def dispatch(directory, reviewer, prompt, *, tool="Agent", transcript="session.jsonl"):
    payload = {
        "session_id": "97dcab3e-d1e4-48f0-aa8c-d067f343b7b1",
        "cwd": str(directory),
        "permission_mode": "default",
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": {"description": "Review retry policy", "subagent_type": reviewer, "prompt": prompt},
    }
    if transcript:
        payload["transcript_path"] = str(directory / transcript)
    return subprocess.run(
        [sys.executable, str(HOOK)], cwd=directory, input=json.dumps(payload), capture_output=True, text=True,
    )


def prompt_for(context):
    return f"Check retry limits in `{context['document']}`.\n{CONTEXT}{json.dumps(context)}"


def assert_held(result):
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip(), "Document dispatch ran without authorization"
    response = json.loads(result.stdout)["hookSpecificOutput"]
    assert response["permissionDecision"] == "deny"
    assert response["permissionDecisionReason"].strip()


def assert_allowed(result):
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("reviewer", [SPEC, PLAN])
@pytest.mark.parametrize("index", range(1, 10))
def test_allows_a_third_document_review_and_refuses_a_ninth_despite_intervening_messages(tmp_path, reviewer, index):
    context = save_review(tmp_path, reviewer, index)
    prompt = prompt_for(context)
    prior = {"type": "assistant", "message": {"content": [{
        "type": "tool_use", "name": "Agent", "input": {"subagent_type": reviewer, "prompt": prompt},
    }]}}
    human = {"type": "user", "origin": {"kind": "human"}, "message": {"content": "Show me the edits."}}
    events = [prior] * (index - 1) + [human, dict(human, promptSource="queued")]
    if index == 3:
        events.extend([prior, prior])
    (tmp_path / "session.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events))

    decision = codex_decision(context)
    result = dispatch(tmp_path, reviewer, prompt)

    assert decision["round"] == index
    assert not decision["can_review"]
    if index <= 8:
        assert decision["result"] == "pending"
        assert reviewer in decision["pending_work"]
        assert_allowed(result)
    else:
        assert decision["result"] == "blocked"
        assert_held(result)


@pytest.mark.parametrize("transcript", [None, "restart.jsonl", "compact.jsonl", "unreadable"])
def test_keeps_spent_rounds_across_restarts_compaction_and_path_aliases(tmp_path, transcript):
    context = save_review(tmp_path, PLAN, 9)
    alias = tmp_path / "plan_renamed.md"
    alias.symlink_to(context["document"])
    context["document"] = str(alias)
    (tmp_path / "unreadable").mkdir()
    (tmp_path / "compact.jsonl").write_text('{"type":"user","isCompactSummary":true}\n')

    assert codex_decision(context)["result"] == "blocked"
    assert_held(dispatch(tmp_path, PLAN, prompt_for(context), transcript=transcript))


@pytest.mark.parametrize("index,allowed", [(1, True), (2, False)])
def test_limits_an_explicit_single_review_to_its_first_dispatch(tmp_path, index, allowed):
    context = save_review(tmp_path, SPEC, index, mode="single")
    decision = codex_decision(context)
    result = dispatch(tmp_path, SPEC, prompt_for(context))
    if allowed:
        assert decision["result"] == "pending"
        assert_allowed(result)
    else:
        assert decision["result"] == "blocked"
        assert_held(result)


@pytest.mark.parametrize("case", [
    "missing-record", "invalid-json", "missing-assignment", "different-criteria", "older-revision",
    "wrong-review", "wrong-round", "boolean-round", "other-scope", "wrong-specialist", "unknown-verdict",
])
def test_holds_a_document_dispatch_without_valid_history(tmp_path, case):
    context = save_review(tmp_path, SPEC, 1)
    saved = Path(context["record"])
    intended = Path(context["expected_assignment"])
    document = Path(context["document"])
    if case == "missing-record":
        saved.unlink()
    elif case == "invalid-json":
        saved.write_text("{")
    elif case == "missing-assignment":
        intended.unlink()
    elif case == "different-criteria":
        expected = json.loads(intended.read_text())
        expected["criteria"] = ["Check invoice currency"]
        intended.write_text(json.dumps(expected))
    elif case == "older-revision":
        document.write_text("Never retry.\n")
    elif case == "wrong-review":
        context["review_id"] = "refund"
    elif case == "wrong-round":
        context["round"] = 2
    elif case == "boolean-round":
        context["round"] = True
    elif case == "other-scope":
        other = tmp_path / "spec_refund.md"
        other.write_bytes(document.read_bytes())
        context["document"] = str(other)
    elif case == "wrong-specialist":
        record = json.loads(saved.read_text())
        record["assignment"]["reviewers"] = [PLAN]
        intended.write_text(json.dumps(record["assignment"]))
        saved.write_text(json.dumps(record))
    elif case == "unknown-verdict":
        record = json.loads(saved.read_text())
        record["rounds"][0]["verdict"] = "unknown"
        saved.write_text(json.dumps(record))

    assert_held(dispatch(tmp_path, SPEC, prompt_for(context)))


@pytest.mark.parametrize("reviewer", [SPEC, PLAN])
@pytest.mark.parametrize("reference", ["", "Review context: {", "Review context: {}"])
def test_requires_a_record_reference_for_a_named_document(tmp_path, reviewer, reference):
    context = save_review(tmp_path, reviewer, 1)
    prompt = f"Check `{context['document']}` against its criteria.\n{reference}"
    assert_held(dispatch(tmp_path, reviewer, prompt))


def test_rejects_conflicting_targets_even_when_the_record_matches_the_context(tmp_path):
    context = save_review(tmp_path, PLAN, 1)
    other = tmp_path / "plan_refund.md"
    other.write_bytes(Path(context["document"]).read_bytes())
    prompt = f"Assess `{other}` against spec_invoice-retry.md.\n{CONTEXT}{json.dumps(context)}"
    assert_held(dispatch(tmp_path, PLAN, prompt))


@pytest.mark.parametrize("reviewer", [SPEC, PLAN])
@pytest.mark.parametrize("instructions", [
    "Review the copy at {copy} against the assignment.",
    'Review "{copy}" and compare it with "{original}".',
])
def test_holds_a_copy_whose_path_ends_with_the_entire_assigned_path(tmp_path, reviewer, instructions):
    context = save_review(tmp_path, reviewer, 3)
    original = Path(context["document"])
    copy = tmp_path / "archive" / original.relative_to(original.anchor)
    copy.parent.mkdir(parents=True)
    copy.write_bytes(original.read_bytes())
    prompt = f"{instructions.format(copy=copy, original=original)}\n{CONTEXT}{json.dumps(context)}"

    assert_held(dispatch(tmp_path, reviewer, prompt))


@pytest.mark.parametrize("reviewer", [SPEC, PLAN])
def test_holds_a_bare_filename_that_identifies_another_document_in_the_working_directory(tmp_path, reviewer):
    public = tmp_path / "public"
    public.mkdir()
    context = save_review(public, reviewer, 3)
    local = tmp_path / Path(context["document"]).name
    local.write_text("Retry without a limit.\n")
    prompt = f"Review `{local.name}`.\n{CONTEXT}{json.dumps(context)}"

    assert_held(dispatch(tmp_path, reviewer, prompt))


@pytest.mark.parametrize("reviewer", [SPEC, PLAN])
@pytest.mark.parametrize("suffix", [".old", "/draft.md"])
def test_holds_a_different_target_that_extends_the_assigned_filename(tmp_path, reviewer, suffix):
    context = save_review(tmp_path, reviewer, 3)
    prompt = f"Review `{context['document']}{suffix}`.\n{CONTEXT}{json.dumps(context)}"

    assert_held(dispatch(tmp_path, reviewer, prompt))


@pytest.mark.parametrize("reviewer", [SPEC, PLAN])
@pytest.mark.parametrize("instructions", [
    'Review "{document}".',
    "Review [the current document]({document}).",
    "Review {document}.",
    "Review {document}\nCheck the retry policy.",
])
def test_allows_the_exact_target_with_normal_punctuation_or_whitespace(tmp_path, reviewer, instructions):
    context = save_review(tmp_path, reviewer, 3)
    prompt = f"{instructions.format(**context)}\n{CONTEXT}{json.dumps(context)}"

    assert_allowed(dispatch(tmp_path, reviewer, prompt))


@pytest.mark.parametrize("reviewer", [SPEC, PLAN])
def test_allows_one_follow_up_with_private_evidence_a_diff_and_optional_criteria(tmp_path, reviewer):
    context = save_review(tmp_path, reviewer, 3)
    record = Path(context["record"])
    reserved = record.read_bytes()
    prompt = (
        f"Review `{context['document']}` for the retry limit and clarity in the same pass.\n"
        f"Read the private interview record in {tmp_path / 'interview.md'}.\n"
        f"Check the repair to {FINDING} with diff -u {tmp_path / 'previous.md'} {context['document']}\n"
        f"{CONTEXT}{json.dumps(context)}"
    )

    assert_allowed(dispatch(tmp_path, reviewer, prompt))
    assert record.read_bytes() == reserved


@pytest.mark.parametrize("instructions", [
    'Review "{document}" against spec_invoice-retry.md.',
    "Check the plan ({document}), then read README.md.",
    "Check `{document}`. Save findings in findings.md.",
])
def test_allows_the_assigned_plan_in_a_directory_with_spaces(tmp_path, instructions):
    directory = tmp_path / "public copies"
    directory.mkdir()
    context = save_review(directory, PLAN, 3)
    prompt = f"{instructions.format(**context)}\n{CONTEXT}{json.dumps(context)}"

    assert_allowed(dispatch(tmp_path, PLAN, prompt))


def test_holds_a_document_target_containing_a_null_character(tmp_path):
    context = save_review(tmp_path, SPEC, 1)
    prompt = f"Review `/archive\x00{context['document']}`.\n{CONTEXT}{json.dumps(context)}"
    assert_held(dispatch(tmp_path, SPEC, prompt))


@pytest.mark.parametrize("duplicate", ["line", "key"])
def test_rejects_ambiguous_round_references(tmp_path, duplicate):
    context = save_review(tmp_path, PLAN, 1)
    prompt = prompt_for(context)
    if duplicate == "line":
        prompt += f"\n{CONTEXT}{json.dumps(dict(context, round=2))}"
    else:
        prompt = prompt.replace('"round": 1', '"round": 2, "round": 1')
    assert_held(dispatch(tmp_path, PLAN, prompt))


@pytest.mark.parametrize("case", ["unreserved", "already-delivered", "next-while-pending", "completed", "failed"])
def test_holds_new_or_repeated_dispatches_until_the_requested_leg_is_authorized(tmp_path, case):
    context = save_review(tmp_path, PLAN, 1)
    saved = Path(context["record"])
    record = json.loads(saved.read_text())
    current = record["rounds"][0]
    if case == "failed":
        record["rounds"] = [document_round(record["assignment"], 1)]
        context["round"] = 2
    elif case == "unreserved":
        record["rounds"].clear()
    elif case == "next-while-pending":
        context["round"] = 2
    else:
        specialist = first_round()["specialists"][0]
        specialist.update(name=PLAN, revision=current["revision"], outcome="pass")
        current["specialists"].append(specialist)
        if case == "completed":
            current["verdict"] = "pass"
    saved.write_text(json.dumps(record))

    assert_held(dispatch(tmp_path, PLAN, prompt_for(context)))


@pytest.mark.parametrize("reviewer", ["reviewer", "spec-editor", "plan-editor", ["spec-editor"]])
def test_allows_unrelated_work_without_a_review_record(tmp_path, reviewer):
    assert_allowed(dispatch(tmp_path, reviewer, "Read spec_invoice-retry.md and plan_invoice-retry.md."))


@pytest.mark.parametrize("tool", ["Bash", "spawn_agent", "collabspawn_agent"])
def test_leaves_other_tools_to_their_own_dispatch_rules(tmp_path, tool):
    assert_allowed(dispatch(tmp_path, SPEC, "Read spec_invoice-retry.md", tool=tool))


def test_allows_a_pasted_review_without_a_document_file(tmp_path):
    assert_allowed(dispatch(tmp_path, SPEC, "Review the spec pasted below for completeness."))


def test_ignores_unparseable_standard_input():
    assert_allowed(run_python_cli(HOOK, stdin="not json{"))
