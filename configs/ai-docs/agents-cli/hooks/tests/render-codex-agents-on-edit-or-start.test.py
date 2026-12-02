"""Blackbox CLI tests for render-codex-agents-on-edit-or-start.py.

Codex reads its custom agents only from rendered TOML files,
so this hook re-renders them: on every Codex session start, and
after a Codex apply_patch that touches an agents/*.md source
or a Codex-only codex/agents/*.toml source.
A failed render only warns, since it must never block Codex.

Payload shapes follow the Codex hooks guide (the patch sits in
tool_input.command): https://learn.chatgpt.com/docs/hooks

The PostToolUse fields come from the Codex v0.172.0 payload
schema:
https://raw.githubusercontent.com/openai/codex/rust-v0.172.0/codex-rs/hooks/schema/generated/post-tool-use.command.input.schema.json

Fixtures: each test writes throwaway agent files under
tmp_path and renders into tmp_path, never the real folder.

Usage:
  ./run-tests.py <this file>
"""

import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "render-codex-agents-on-edit-or-start.py"


def write_agent(agents_dir, name, text=None):
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / f"{name}.md").write_text(
        text
        if text is not None
        else f"---\nname: {name}\ndescription: Reviews a diff\nmodel: sonnet\n---\nReview it.\n"
    )


def session_start_payload(cwd):
    return {
        "session_id": "019a7c2e-4d1b-7f20-9c3e-5b8a1d6f0e42",
        "turn_id": "019a7c2e-4d1b-7f20-9c3e-5b8a1d6f0e43",
        "hook_event_name": "SessionStart",
        "source": "startup",
        "cwd": str(cwd),
    }


def apply_patch_payload(cwd, patch):
    return {
        "session_id": "019a7c2e-4d1b-7f20-9c3e-5b8a1d6f0e42",
        "turn_id": "019a7c2e-4d1b-7f20-9c3e-5b8a1d6f0e43",
        "hook_event_name": "PostToolUse",
        "cwd": str(cwd),
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    }


def update_patch(path):
    return (
        "*** Begin Patch\n"
        f"*** Update File: {path}\n"
        "@@\n"
        "-Review it.\n"
        "+Review it twice.\n"
        "*** End Patch\n"
    )


def run_hook(tmp_path, stdin_text):
    return subprocess.run(
        [
            sys.executable,
            str(HOOK),
            "--agents-dir", str(tmp_path / "agents"),
            "--codex-agents-dir", str(tmp_path / "codex-agents"),
            "--out-dir", str(tmp_path / "out"),
        ],
        input=stdin_text,
        capture_output=True,
        text=True,
    )


def test_session_start_renders_every_agent(tmp_path):
    write_agent(tmp_path / "agents", "diff-reviewer")

    result = run_hook(tmp_path, json.dumps(session_start_payload(tmp_path)))

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out" / "diff-reviewer.toml").is_file()


def test_prints_nothing_to_stdout_since_codex_reads_session_start_stdout_as_context(
    tmp_path,
):
    write_agent(tmp_path / "agents", "diff-reviewer")

    result = run_hook(tmp_path, json.dumps(session_start_payload(tmp_path)))

    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


def test_renders_after_an_apply_patch_that_edits_an_agent_source_by_absolute_path(tmp_path):
    write_agent(tmp_path / "agents", "diff-reviewer")
    patch = update_patch(tmp_path / "agents" / "diff-reviewer.md")

    result = run_hook(tmp_path, json.dumps(apply_patch_payload(tmp_path / "elsewhere", patch)))

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out" / "diff-reviewer.toml").is_file()


def test_renders_after_an_apply_patch_that_edits_an_agent_source_relative_to_the_session_folder(
    tmp_path,
):
    write_agent(tmp_path / "agents", "diff-reviewer")
    patch = update_patch("agents/diff-reviewer.md")

    result = run_hook(tmp_path, json.dumps(apply_patch_payload(tmp_path, patch)))

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out" / "diff-reviewer.toml").is_file()


def write_codex_only_agent(codex_agents_dir, name):
    codex_agents_dir.mkdir(parents=True, exist_ok=True)
    (codex_agents_dir / f"{name}.toml").write_text(
        f'name = "{name}"\ndescription = "Advises before a decision"\n'
        'developer_instructions = "Advise."\n'
    )


def test_renders_after_an_apply_patch_that_edits_a_codex_only_agent_source(tmp_path):
    write_codex_only_agent(tmp_path / "codex-agents", "custom-advisor")
    patch = update_patch(tmp_path / "codex-agents" / "custom-advisor.toml")

    result = run_hook(tmp_path, json.dumps(apply_patch_payload(tmp_path, patch)))

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out" / "custom-advisor.toml").is_file()


def test_renders_nothing_after_an_apply_patch_to_a_toml_file_outside_the_codex_only_agents_folder(
    tmp_path,
):
    write_codex_only_agent(tmp_path / "codex-agents", "custom-advisor")
    patch = update_patch(tmp_path / "config" / "custom-advisor.toml")

    result = run_hook(tmp_path, json.dumps(apply_patch_payload(tmp_path, patch)))

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "out").exists()


def test_renders_nothing_after_an_apply_patch_that_touches_no_agent_source(tmp_path):
    write_agent(tmp_path / "agents", "diff-reviewer")
    patch = update_patch(tmp_path / "notes.md")

    result = run_hook(tmp_path, json.dumps(apply_patch_payload(tmp_path, patch)))

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "out").exists()


def test_renders_nothing_after_an_apply_patch_to_a_markdown_file_in_a_subfolder_of_the_agents_folder(
    tmp_path,
):
    write_agent(tmp_path / "agents", "diff-reviewer")
    patch = update_patch(tmp_path / "agents" / "drafts" / "diff-reviewer.md")

    result = run_hook(tmp_path, json.dumps(apply_patch_payload(tmp_path, patch)))

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "out").exists()


def test_exits_zero_with_a_one_line_warning_when_an_agent_source_cannot_render(tmp_path):
    write_agent(tmp_path / "agents", "broken-agent", "---\nname: broken-agent\nBody.\n")

    result = run_hook(tmp_path, json.dumps(session_start_payload(tmp_path)))

    assert result.returncode == 0
    assert len(result.stderr.strip().splitlines()) == 1
    assert "broken-agent.md" in result.stderr


def test_exits_zero_with_a_one_line_warning_when_stdin_is_not_a_json_object(tmp_path):
    write_agent(tmp_path / "agents", "diff-reviewer")

    result = run_hook(tmp_path, "not json at all")

    assert result.returncode == 0
    assert len(result.stderr.strip().splitlines()) == 1
    assert result.stdout == ""
