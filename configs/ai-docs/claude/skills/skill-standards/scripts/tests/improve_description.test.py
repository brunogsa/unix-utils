"""Pin test for how improve_description.py calls `claude -p`.

The real `claude` binary is never run: subprocess.run is
replaced with a fake that records its call.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

SKILL_DIR = Path(__file__).resolve().parents[2]
SHARED_SCRIPTS_DIR = Path(__file__).resolve().parents[4] / "scripts"


def _load_improve_description():
    # improve_description imports `scripts.utils`, which
    # resolves against the skill directory.
    sys.path.insert(0, str(SKILL_DIR))
    return importlib.import_module("scripts.improve_description")


def test_should_call_claude_with_the_prompt_on_stdin_and_claudecode_stripped_before_and_after_the_move_into_call_claude(
    monkeypatch,
):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(returncode=0, stdout="improved", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("KEEP_ME", "yes")
    module = _load_improve_description()

    module.improve_description(
        skill_name="demo",
        skill_content="# Demo skill body",
        current_description="old description",
        eval_results={"results": [], "summary": {"passed": 0, "failed": 0, "total": 0}},
        history=[],
        model="some-model",
    )

    cmd, kwargs = calls[0]
    assert cmd[:4] == ["claude", "-p", "--output-format", "text"]
    assert cmd[-2:] == ["--model", "some-model"]
    assert "Demo skill body" in kwargs["input"]
    assert "CLAUDECODE" not in kwargs["env"]
    assert kwargs["env"]["KEEP_ME"] == "yes"
    assert kwargs.get("cwd") is None


def test_should_route_the_claude_call_through_the_shared_call_claude_without_extra_args_or_cwd(
    monkeypatch,
):
    sys.path.insert(0, str(SHARED_SCRIPTS_DIR))
    claude_cli = importlib.import_module("claude_cli")
    calls = []

    def fake_call_claude(*args, **kwargs):
        calls.append((args, kwargs))
        return "improved"

    monkeypatch.setattr(claude_cli, "call_claude", fake_call_claude)
    module = _load_improve_description()

    module.improve_description(
        skill_name="demo",
        skill_content="# Demo skill body",
        current_description="old description",
        eval_results={"results": [], "summary": {"passed": 0, "failed": 0, "total": 0}},
        history=[],
        model="some-model",
    )

    args, kwargs = calls[0]
    assert "Demo skill body" in args[0]
    assert "some-model" in args + tuple(kwargs.values())
    assert "extra_args" not in kwargs
    assert "cwd" not in kwargs


# --- Characterization of improve_description's own behavior ---
# call_claude is faked in every test below, so the real `claude`
# binary never runs.

SHORTEN_SUFFIX_TEMPLATE = (
    "\n\n---\n\n"
    "A previous attempt produced this description, which at "
    "{count} characters is over the 1024-character hard limit:\n\n"
    '"{description}"\n\n'
    "Rewrite it to be under 1024 characters while keeping the most "
    "important trigger words and intent coverage. Respond with only "
    "the new description in <new_description> tags."
)

MIXED_EVAL_RESULTS = {
    "results": [
        {"query": "should fire", "should_trigger": True, "pass": False, "triggers": 0, "runs": 3},
        {"query": "should not fire", "should_trigger": False, "pass": False, "triggers": 2, "runs": 3},
        {"query": "fine", "should_trigger": True, "pass": True, "triggers": 3, "runs": 3},
    ],
    "summary": {"passed": 1, "failed": 2, "total": 3},
}

ALL_PASSING_EVAL_RESULTS = {
    "results": [
        {"query": "fine", "should_trigger": True, "pass": True, "triggers": 3, "runs": 3},
    ],
    "summary": {"passed": 1, "failed": 0, "total": 1},
}


def _improve(module, **overrides):
    kwargs = {
        "skill_name": "demo",
        "skill_content": "# Demo skill body",
        "current_description": "old description",
        "eval_results": MIXED_EVAL_RESULTS,
        "history": [],
        "model": "some-model",
    }
    kwargs.update(overrides)
    return module.improve_description(**kwargs)


def _fake_claude(monkeypatch, module, responses):
    """Replace call_claude with a fake that returns the given
    responses in order and records (prompt, model, timeout)."""
    calls = []
    queue = list(responses)

    def fake_call_claude(prompt, model, timeout, extra_args=(), cwd=None):
        calls.append((prompt, model, timeout))
        return queue.pop(0)

    monkeypatch.setattr(module.claude_cli, "call_claude", fake_call_claude)
    return calls


def _first_prompt(monkeypatch, **overrides):
    module = _load_improve_description()
    calls = _fake_claude(monkeypatch, module, ["<new_description>x</new_description>"])
    _improve(module, **overrides)
    return calls[0][0]


def test_should_list_failed_and_false_triggers_in_their_sections_and_omit_passing_queries(
    monkeypatch,
):
    prompt = _first_prompt(monkeypatch)

    failed = (
        "FAILED TO TRIGGER (should have triggered but didn't):\n"
        '  - "should fire" (triggered 0/3 times)\n\n'
    )
    false = (
        "FALSE TRIGGERS (triggered but shouldn't have):\n"
        '  - "should not fire" (triggered 2/3 times)\n\n'
    )
    assert f"<scores_summary>\n{failed}{false}</scores_summary>" in prompt
    assert '"fine"' not in prompt


def test_should_leave_the_scores_block_empty_when_nothing_failed(monkeypatch):
    prompt = _first_prompt(monkeypatch, eval_results=ALL_PASSING_EVAL_RESULTS)

    assert "<scores_summary>\n</scores_summary>" in prompt
    assert "FAILED TO TRIGGER" not in prompt
    assert "FALSE TRIGGERS" not in prompt


def test_should_show_only_the_train_score_when_there_are_no_test_results(monkeypatch):
    prompt = _first_prompt(monkeypatch)

    assert "Current scores (Train: 1/3):" in prompt
    assert "Test:" not in prompt


def test_should_show_train_and_test_scores_when_test_results_are_given(monkeypatch):
    test_results = {"summary": {"passed": 2, "failed": 2, "total": 4}}

    prompt = _first_prompt(monkeypatch, test_results=test_results)

    assert "Current scores (Train: 1/3, Test: 2/4):" in prompt


def test_should_embed_the_skill_name_description_and_content_in_the_prompt(monkeypatch):
    prompt = _first_prompt(monkeypatch)

    assert 'a Claude Code skill called "demo".' in prompt
    assert '<current_description>\n"old description"\n</current_description>' in prompt
    assert "<skill_content>\n# Demo skill body\n</skill_content>" in prompt
    assert prompt.endswith(
        "Please respond with only the new description text in <new_description> tags, nothing else."
    )


def test_should_omit_previous_attempts_when_history_is_empty(monkeypatch):
    prompt = _first_prompt(monkeypatch)

    assert "PREVIOUS ATTEMPTS" not in prompt


def test_should_render_each_history_attempt_with_its_scores_results_and_note(monkeypatch):
    history = [
        {
            "train_passed": 2,
            "train_total": 5,
            "test_passed": 1,
            "test_total": 2,
            "description": "first try",
            "results": [
                {"query": "q" * 100, "pass": True, "triggers": 3, "runs": 3},
                {"query": "short", "pass": False, "triggers": 0, "runs": 3},
            ],
            "note": "a note",
        },
        {"passed": 4, "total": 6, "description": "legacy"},
        {"train_passed": 0, "train_total": 1, "test_passed": None, "description": "no test"},
        {"train_passed": 1, "train_total": 1, "test_passed": 0, "description": "zero test"},
    ]

    prompt = _first_prompt(monkeypatch, history=history)

    expected = (
        "PREVIOUS ATTEMPTS (do NOT repeat these - try something structurally different):\n\n"
        "<attempt train=2/5, test=1/2>\n"
        'Description: "first try"\n'
        "Train results:\n"
        f'  [PASS] "{"q" * 80}" (triggered 3/3)\n'
        '  [FAIL] "short" (triggered 0/3)\n'
        "Note: a note\n"
        "</attempt>\n\n"
        "<attempt train=4/6>\n"
        'Description: "legacy"\n'
        "</attempt>\n\n"
        "<attempt train=0/1>\n"
        'Description: "no test"\n'
        "</attempt>\n\n"
        "<attempt train=1/1, test=0/?>\n"
        'Description: "zero test"\n'
        "</attempt>\n\n"
        "</scores_summary>"
    )
    assert expected in prompt


def test_should_pass_the_model_and_the_300_second_timeout_to_call_claude(monkeypatch):
    module = _load_improve_description()
    calls = _fake_claude(monkeypatch, module, ["<new_description>x</new_description>"])

    _improve(module)

    assert [(model, timeout) for _, model, timeout in calls] == [("some-model", 300)]


def test_should_return_the_text_inside_the_new_description_tag_stripped_of_whitespace_and_quotes(
    monkeypatch,
):
    module = _load_improve_description()
    calls = _fake_claude(
        monkeypatch,
        module,
        ['noise <new_description>\n  "quoted desc"  \n</new_description> trailing'],
    )

    result = _improve(module)

    assert result == "quoted desc"
    assert len(calls) == 1


def test_should_fall_back_to_the_whole_response_when_there_is_no_new_description_tag(
    monkeypatch,
):
    module = _load_improve_description()
    _fake_claude(monkeypatch, module, ['  "plain text"  \n'])

    assert _improve(module) == "plain text"


def test_should_not_shorten_a_description_of_exactly_1024_characters(monkeypatch):
    module = _load_improve_description()
    description = "a" * 1024
    calls = _fake_claude(
        monkeypatch, module, [f"<new_description>{description}</new_description>"]
    )

    assert _improve(module) == description
    assert len(calls) == 1


def test_should_make_a_second_call_quoting_the_long_description_when_over_1024_characters(
    monkeypatch,
):
    module = _load_improve_description()
    long_description = "a" * 1100
    calls = _fake_claude(
        monkeypatch,
        module,
        [
            f"<new_description>{long_description}</new_description>",
            '<new_description>"short one"</new_description>',
        ],
    )

    result = _improve(module)

    assert result == "short one"
    assert len(calls) == 2
    first_prompt, _, _ = calls[0]
    second_prompt, second_model, second_timeout = calls[1]
    assert second_prompt == first_prompt + SHORTEN_SUFFIX_TEMPLATE.format(
        count=1100, description=long_description
    )
    assert (second_model, second_timeout) == ("some-model", 300)


def test_should_fall_back_to_the_whole_shorten_response_when_it_has_no_tag(monkeypatch):
    module = _load_improve_description()
    _fake_claude(
        monkeypatch,
        module,
        [f"<new_description>{'a' * 1100}</new_description>", '  "no tags"  '],
    )

    assert _improve(module) == "no tags"


def test_should_write_the_transcript_to_log_dir_named_by_iteration(monkeypatch, tmp_path):
    module = _load_improve_description()
    calls = _fake_claude(
        monkeypatch, module, ["raw <new_description>fine</new_description>"]
    )
    log_dir = tmp_path / "logs" / "nested"

    _improve(module, log_dir=log_dir, iteration=3)

    transcript = json.loads((log_dir / "improve_iter_3.json").read_text())
    assert transcript == {
        "iteration": 3,
        "prompt": calls[0][0],
        "response": "raw <new_description>fine</new_description>",
        "parsed_description": "fine",
        "char_count": 4,
        "over_limit": False,
        "final_description": "fine",
    }
    assert list(transcript) == [
        "iteration",
        "prompt",
        "response",
        "parsed_description",
        "char_count",
        "over_limit",
        "final_description",
    ]


def test_should_include_the_rewrite_fields_in_the_transcript_after_a_shorten_call(
    monkeypatch, tmp_path
):
    module = _load_improve_description()
    long_description = "a" * 1100
    first_response = f"<new_description>{long_description}</new_description>"
    second_response = "<new_description>short one</new_description>"
    calls = _fake_claude(monkeypatch, module, [first_response, second_response])

    _improve(module, log_dir=tmp_path, iteration=1)

    transcript = json.loads((tmp_path / "improve_iter_1.json").read_text())
    assert transcript == {
        "iteration": 1,
        "prompt": calls[0][0],
        "response": first_response,
        "parsed_description": long_description,
        "char_count": 1100,
        "over_limit": True,
        "rewrite_prompt": calls[1][0],
        "rewrite_response": second_response,
        "rewrite_description": "short one",
        "rewrite_char_count": 9,
        "final_description": "short one",
    }
    assert list(transcript) == [
        "iteration",
        "prompt",
        "response",
        "parsed_description",
        "char_count",
        "over_limit",
        "rewrite_prompt",
        "rewrite_response",
        "rewrite_description",
        "rewrite_char_count",
        "final_description",
    ]


def test_should_name_the_transcript_unknown_when_iteration_is_none_or_zero(
    monkeypatch, tmp_path
):
    module = _load_improve_description()
    _fake_claude(monkeypatch, module, ["<new_description>x</new_description>"] * 2)

    _improve(module, log_dir=tmp_path, iteration=None)
    _improve(module, log_dir=tmp_path, iteration=0)

    assert [p.name for p in tmp_path.iterdir()] == ["improve_iter_unknown.json"]
