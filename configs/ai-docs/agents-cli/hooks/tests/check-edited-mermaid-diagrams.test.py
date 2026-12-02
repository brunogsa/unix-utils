import json
import os
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "check-edited-mermaid-diagrams.py"
OVERSIZED = "```mermaid\nflowchart LR\n" + "\n".join(f"node{i}" for i in range(17)) + "\n```\n"
REPAIRED = OVERSIZED.replace("node16\n", "")


def run_hook(*, event, payload, tmp_path):
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"hook_event_name": event, **payload}),
        env={**os.environ, "TMPDIR": str(tmp_path)},
        text=True,
        capture_output=True,
        timeout=55,
    )


def claude_payload(*, path, tool_name):
    return {
        "tool_name": tool_name,
        "tool_input": {"file_path": str(path)},
        "session_id": "claude-session",
        "tool_use_id": "toolu_0714",
    }


def codex_payload(*, tmp_path, patch):
    return {
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
        "cwd": str(tmp_path),
        "session_id": "codex-session",
        "tool_use_id": "tool-0715",
        "turn_id": "turn-0202",
    }


def snapshot(*, payload, tmp_path):
    result = run_hook(event="PreToolUse", payload=payload, tmp_path=tmp_path)
    assert result.returncode == 0, result.stderr


def review_edit(*, payload, tmp_path):
    return run_hook(event="PostToolUse", payload=payload, tmp_path=tmp_path)


def test_reports_node_oversize_when_claude_writes_a_new_diagram(tmp_path):
    path = tmp_path / "release-flow.md"
    payload = claude_payload(path=path, tool_name="Write")
    snapshot(payload=payload, tmp_path=tmp_path)
    path.write_text("# Release flow\n\n" + OVERSIZED)

    result = review_edit(payload=payload, tmp_path=tmp_path)

    assert result.returncode == 2, result.stderr
    assert f"{path}:3" in result.stderr
    assert "17" in result.stderr and "16" in result.stderr


def test_reports_oversize_when_codex_changes_a_markdown_diagram(tmp_path):
    path = tmp_path / "release-flow.md"
    path.write_text(REPAIRED)
    patch = "*** Begin Patch\n*** Update File: release-flow.md\n@@\n node15\n+node16\n*** End Patch"
    payload = codex_payload(tmp_path=tmp_path, patch=patch)
    snapshot(payload=payload, tmp_path=tmp_path)
    path.write_text(OVERSIZED)

    result = review_edit(payload=payload, tmp_path=tmp_path)

    assert result.returncode == 2, result.stderr
    assert "release-flow.md:1" in result.stderr


def test_ignores_an_unchanged_oversized_diagram_when_prose_moves_its_line(tmp_path):
    path = tmp_path / "release-flow.md"
    path.write_text(OVERSIZED)
    payload = claude_payload(path=path, tool_name="Edit")
    snapshot(payload=payload, tmp_path=tmp_path)
    path.write_text("See the release flow below.\n\n" + OVERSIZED)

    result = review_edit(payload=payload, tmp_path=tmp_path)

    assert result.returncode == 0, result.stderr


def test_checks_the_extra_copy_when_an_oversized_diagram_is_duplicated(tmp_path):
    path = tmp_path / "release-flow.md"
    path.write_text(OVERSIZED)
    payload = claude_payload(path=path, tool_name="Edit")
    snapshot(payload=payload, tmp_path=tmp_path)
    path.write_text(OVERSIZED + "\n" + OVERSIZED)

    result = review_edit(payload=payload, tmp_path=tmp_path)

    assert result.returncode == 2, result.stderr
    assert f"{path}:22" in result.stderr


def test_allows_a_diagram_repair_that_meets_the_cap(tmp_path):
    path = tmp_path / "release-flow.md"
    path.write_text(OVERSIZED)
    payload = claude_payload(path=path, tool_name="Edit")
    snapshot(payload=payload, tmp_path=tmp_path)
    path.write_text(REPAIRED)

    result = review_edit(payload=payload, tmp_path=tmp_path)

    assert result.returncode == 0, result.stderr


def test_ignores_unchanged_oversized_diagrams_when_codex_renames_a_file(tmp_path):
    path = tmp_path / "release-flow.md"
    path.write_text(OVERSIZED)
    patch = (
        "*** Begin Patch\n*** Update File: release-flow.md\n"
        "*** Move to: publish-flow.md\n*** End Patch"
    )
    payload = codex_payload(tmp_path=tmp_path, patch=patch)
    snapshot(payload=payload, tmp_path=tmp_path)
    path.rename(tmp_path / "publish-flow.md")

    result = review_edit(payload=payload, tmp_path=tmp_path)

    assert result.returncode == 0, result.stderr


def test_reports_when_the_snapshot_is_missing_for_a_mermaid_edit(tmp_path):
    path = tmp_path / "release-flow.md"
    path.write_text(REPAIRED)
    payload = claude_payload(path=path, tool_name="Edit")

    result = review_edit(payload=payload, tmp_path=tmp_path)

    assert result.returncode == 2, result.stderr
    assert "snapshot" in result.stderr
