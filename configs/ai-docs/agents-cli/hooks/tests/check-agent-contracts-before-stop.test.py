"""Tests for the check-agent-contracts-before-stop.py Stop hook.

The hook gates only agent files inside the git repo holding the
hook itself, so CLI tests run a copy of it from a temporary git
repo standing in for unix-utils. Fixtures under that repo are
"inside unix-utils"; fixtures elsewhere in tmp_path are "another
repo".

The checker is not stubbed: each hook copy sits beside a scripts
link to this checkout's scripts directory, the layout the hook
resolves the checker through, and HOME holds no .claude/scripts.
A stub that always reports a violation would assert the filters
away.

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/hooks/tests/\
check-agent-contracts-before-stop.test.py
"""

import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

AGENTS_CLI = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(AGENTS_CLI / "scripts" / "tests"))
run_with_fresh_package = importlib.import_module("python_cli").run_with_fresh_package
HOOK_SOURCE = AGENTS_CLI / "hooks" / "check-agent-contracts-before-stop.py"
CANONICAL_HEADINGS = ("## Inputs", "## Sources and tools", "## Procedure", "## Boundaries", "## Report format")
FIX_COMMAND = "check-agent-contract.py <agents-directory>"


@dataclass
class Fixture:
    root: Path
    repo: Path
    hook: Path
    home: Path
    env: dict[str, str]


@dataclass
class Outcome:
    code: int
    out: str

    def decision(self):
        return json.loads(self.out)["decision"] if self.out else ""

    def reason(self):
        return json.loads(self.out)["reason"] if self.out else ""


def install_hook(directory):
    (directory / "hooks").mkdir(parents=True)
    shutil.copy2(HOOK_SOURCE, directory / "hooks")
    (directory / "scripts").symlink_to(AGENTS_CLI / "scripts")
    return directory / "hooks" / HOOK_SOURCE.name


@pytest.fixture
def fixture(tmp_path, child_process_env):
    root = tmp_path.resolve()
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    repo = root / "unix-utils"
    hook = install_hook(repo)
    env = child_process_env({"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "LC_ALL": "C.UTF-8"})
    subprocess.run(["git", "init", "-q", str(repo)], env=env, check=True)
    return Fixture(root, repo, hook, home, env)


def write_agent(directory, name, is_valid):
    directory.mkdir(parents=True, exist_ok=True)
    text = f"---\nname: {name}\ndescription: fixture\nmodel: sonnet\neffort: high\n---\n\n## Objective\nSomething.\n"
    if is_valid:
        text += "".join(f"\n{heading}\nx.\n" for heading in CANONICAL_HEADINGS)
    path = directory / f"{name}.md"
    path.write_text(text, encoding="utf-8")
    return path


def write_transcript(path, *edited, tool="Edit"):
    rows = [{"message": {"content": [{"type": "tool_use", "name": tool, "input": {"file_path": str(p)}}]}} for p in edited]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def stop_event(transcript, is_active=False):
    return json.dumps({"session_id": "s", "stop_hook_active": is_active, "transcript_path": str(transcript)})


def run_hook(fixture, stdin, hook=None, extra_env=None, *, in_subprocess=False):
    env = {**fixture.env, **(extra_env or {})}
    script = hook or fixture.hook
    if in_subprocess:
        completed = subprocess.run(
            [sys.executable, str(script)],
            input=stdin,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
    else:
        completed = run_with_fresh_package("lib", script, stdin=stdin, env=env)
    return Outcome(completed.returncode, completed.stdout)


@pytest.fixture
def checked_in_hook():
    spec = importlib.util.spec_from_file_location("hooks.check-agent-contracts-before-stop", HOOK_SOURCE)
    assert spec is not None and spec.loader is not None
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    return hook


class TestCheckerOutput:
    def test_pairs_each_checker_reason_with_its_agent_path(self, checked_in_hook, tmp_path):
        agents = tmp_path / "agents"
        first = write_agent(agents, "first", is_valid=False)
        second = write_agent(agents, "second", is_valid=False)
        write_agent(agents, "valid", is_valid=True)
        checker = AGENTS_CLI / "scripts" / "check-agent-contract.py"

        assert checked_in_hook.get_directory_violations(checker, str(agents)) == [
            (str(agent), f"missing required heading: {heading}")
            for agent in (first, second)
            for heading in CANONICAL_HEADINGS
        ]

    def test_returns_no_violations_when_the_checker_reports_no_rows(self, checked_in_hook, tmp_path):
        agents = tmp_path / "agents"
        write_agent(agents, "valid", is_valid=True)
        (agents / "notes.txt").write_text("not an agent file\n", encoding="utf-8")
        checker = AGENTS_CLI / "scripts" / "check-agent-contract.py"

        assert checked_in_hook.get_directory_violations(checker, str(agents)) == []


class TestBlocking:
    @pytest.mark.parametrize("tool", ["Edit", "Write", "NotebookEdit"])
    def test_blocks_when_an_agent_file_this_session_wrote_breaks_the_contract(self, fixture, tool):
        agent = write_agent(fixture.repo / "case-block" / "agents", "touched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", agent, tool=tool)
        outcome = run_hook(fixture, stop_event(transcript))
        assert (outcome.code, outcome.decision()) == (0, "block")

    def test_names_the_offending_path_once_with_its_reasons_and_the_recheck_command(self, fixture):
        agent = write_agent(fixture.repo / "case-group" / "agents", "touched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", agent)
        reasons = ", ".join(f"missing required heading: {heading}" for heading in CANONICAL_HEADINGS)
        expected = (
            "Agent files you edited this session are off the agent-standards contract - "
            f"{agent} ({reasons}). Fix them, then confirm with: {FIX_COMMAND} (exit 0 = clean)."
        )
        assert run_hook(fixture, stop_event(transcript), in_subprocess=True).reason() == expected

    def test_joins_two_offending_files_from_two_agent_directories(self, fixture):
        first = write_agent(fixture.repo / "one" / "agents", "first", is_valid=False)
        second = write_agent(fixture.repo / "two" / "agents", "second", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", second, first, first)
        reason = run_hook(fixture, stop_event(transcript)).reason()
        assert (reason.count(str(first)), reason.count(str(second)), reason.count("; ")) == (1, 1, 1)

    def test_blocks_when_the_broken_agent_file_is_edited_through_a_symlink_into_the_repo(self, fixture):
        write_agent(fixture.repo / "case-symlink" / "agents", "touched", is_valid=False)
        (fixture.home / ".claude" / "agents").symlink_to(fixture.repo / "case-symlink" / "agents")
        linked = fixture.home / ".claude" / "agents" / "touched.md"
        transcript = write_transcript(fixture.root / "t.jsonl", linked)
        outcome = run_hook(fixture, stop_event(transcript))
        assert (outcome.decision(), str(linked) in outcome.reason()) == ("block", True)


class TestScopeFilters:
    def test_omits_a_broken_agent_file_this_session_never_touched(self, fixture):
        agents = fixture.repo / "case-filter" / "agents"
        touched = write_agent(agents, "touched", is_valid=False)
        untouched = write_agent(agents, "untouched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", touched)
        reason = run_hook(fixture, stop_event(transcript)).reason()
        assert (str(touched) in reason, str(untouched) in reason) == (True, False)

    def test_stays_silent_when_only_an_untouched_sibling_agent_file_is_broken(self, fixture):
        agents = fixture.repo / "case-sibling" / "agents"
        touched = write_agent(agents, "touched", is_valid=True)
        write_agent(agents, "untouched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", touched)
        assert run_hook(fixture, stop_event(transcript)) == Outcome(0, "")

    def test_stays_silent_when_the_edited_agent_file_satisfies_the_contract(self, fixture):
        agent = write_agent(fixture.repo / "case-clean" / "agents", "touched", is_valid=True)
        transcript = write_transcript(fixture.root / "t.jsonl", agent)
        assert run_hook(fixture, stop_event(transcript)) == Outcome(0, "")

    def test_stays_silent_when_the_session_touched_no_file_inside_an_agents_directory(self, fixture):
        write_agent(fixture.repo / "case-scope" / "agents", "touched", is_valid=False)
        readme = fixture.repo / "case-scope" / "docs" / "README.md"
        readme.parent.mkdir(parents=True)
        readme.write_text("not an agent file\n", encoding="utf-8")
        transcript = write_transcript(fixture.root / "t.jsonl", readme)
        assert run_hook(fixture, stop_event(transcript)) == Outcome(0, "")

    def test_stays_silent_when_the_only_broken_agent_file_edited_lives_in_another_repo(self, fixture):
        agent = write_agent(fixture.root / "other-repo" / ".claude" / "agents", "bad", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", agent)
        assert run_hook(fixture, stop_event(transcript)) == Outcome(0, "")


class TestFailOpen:
    def test_stays_silent_when_its_own_block_caused_this_stop(self, fixture):
        agent = write_agent(fixture.repo / "case-loop" / "agents", "touched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", agent)
        assert run_hook(fixture, stop_event(transcript, is_active=True)) == Outcome(0, "")

    @pytest.mark.parametrize(
        "stdin",
        ['{"session_id":"s","stop_hook_active":false}', "not json", '{"transcript_path":"/nonexistent/t.jsonl"}'],
        ids=["no-transcript-key", "malformed-event", "transcript-file-absent"],
    )
    def test_stays_silent_without_a_readable_transcript(self, fixture, stdin):
        assert run_hook(fixture, stdin) == Outcome(0, "")

    def test_stays_silent_when_the_checker_beside_the_hook_is_absent(self, fixture):
        agent = write_agent(fixture.repo / "case-nochecker" / "agents", "touched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", agent)
        (fixture.repo / "scripts").unlink()
        assert run_hook(fixture, stop_event(transcript)) == Outcome(0, "")

    def test_skips_malformed_transcript_lines_and_still_blocks_on_the_valid_ones(self, fixture):
        agent = write_agent(fixture.repo / "case-malformed" / "agents", "touched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", agent)
        transcript.write_text('{"message": "text only"}\nnot json\n' + transcript.read_text(encoding="utf-8"), encoding="utf-8")
        assert run_hook(fixture, stop_event(transcript)).decision() == "block"

    def test_stays_silent_when_the_hook_does_not_sit_inside_a_git_repo(self, fixture):
        outside = fixture.root / "no-repo"
        hook = install_hook(outside)
        agent = write_agent(outside / "agents", "touched", is_valid=False)
        transcript = write_transcript(fixture.root / "t.jsonl", agent)
        ceiling = {"GIT_CEILING_DIRECTORIES": str(fixture.root)}
        assert run_hook(fixture, stop_event(transcript), hook=hook, extra_env=ceiling, in_subprocess=True) == Outcome(0, "")
