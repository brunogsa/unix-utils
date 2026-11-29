"""Blackbox CLI tests for run-harness-folder-rename.py.

Every run happens on a throwaway git repo built under tmp_path,
with a temp HOME. The script under test is copied into that repo
at its real relative path, because it finds the repo root from
its own file location. The install command is a stub written
by the test, so no test runs the real ./install.sh, touches
the live ~/.claude, or reads the live process list.

The old harness folder name is built from two parts so the
script's own reference sweep never rewrites this file.

Usage:
  ./run-tests.py <this file>
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_rename_fixtures import (
    FAILING_INSTALL, NEW_FOLDER, OLD_FOLDER,
    QUIET_PROCESS_LIST, SCRIPT_SOURCE,
    SETTINGS_BASE, make_repo, run_git, run_rename,
    write_file,
)

REPO_ROOT = Path(__file__).resolve().parents[5]


def test_help_describes_what_the_script_does():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_SOURCE), "--help"], capture_output=True, text=True
    )

    assert result.returncode == 0
    assert "Move the harness folder to its agent-neutral name" in result.stdout

class TestRenameMovesHarnessFolder:
    def test_should_move_the_harness_folder_and_its_claude_md_to_agents_cli_and_agents_md(self, tmp_path):
        repo = make_repo(tmp_path)

        result, home = run_rename(repo, tmp_path)

        assert result.returncode == 0, result.stderr
        assert not (repo / OLD_FOLDER / "CLAUDE.md").exists()
        assert (repo / NEW_FOLDER / "AGENTS.md").read_text() == "# Global instructions\n"
        assert not (repo / NEW_FOLDER / "CLAUDE.md").exists()
        assert (repo / NEW_FOLDER / "settings.json").is_file()
        moved = run_git(repo, "status", "--porcelain").stdout
        assert f"{NEW_FOLDER}/AGENTS.md" in moved
        link = home / ".claude" / "CLAUDE.md"
        assert link.resolve() == (repo / NEW_FOLDER / "AGENTS.md").resolve()

    def test_should_move_the_harness_folder_when_its_instructions_already_sit_in_agents_md_beside_a_claude_md_link(self, tmp_path):
        repo = _make_agents_md_repo(tmp_path)

        result, _ = run_rename(repo, tmp_path)

        assert result.returncode == 0, result.stderr
        assert (repo / NEW_FOLDER / "AGENTS.md").read_text() == "# Global instructions\n"
        assert not (repo / OLD_FOLDER).exists()


def _make_agents_md_repo(tmp_path):
    """A fixture repo whose harness folder already holds a
    regular AGENTS.md and a CLAUDE.md symlink to it."""
    repo = make_repo(tmp_path)
    run_git(repo, "mv", f"{OLD_FOLDER}/CLAUDE.md", f"{OLD_FOLDER}/AGENTS.md")
    (repo / OLD_FOLDER / "CLAUDE.md").symlink_to("AGENTS.md")
    run_git(repo, "add", f"{OLD_FOLDER}/CLAUDE.md")
    run_git(repo, "commit", "-q", "-m", "instructions in AGENTS.md")
    return repo


class TestRenameRewritesReferences:
    def test_should_rewrite_every_tracked_reference_to_the_old_folder_that_git_grep_lists_at_run_time(self, tmp_path):
        repo = make_repo(tmp_path)

        result, _ = run_rename(repo, tmp_path)

        assert result.returncode == 0, result.stderr
        leftover = run_git(repo, "grep", "-l", OLD_FOLDER)
        assert leftover.stdout == ""
        assert (repo / "README.md").read_text() == (
            f"See {NEW_FOLDER}/AGENTS.md and {NEW_FOLDER}/skills.\n"
        )
        assert NEW_FOLDER in (repo / ".gitignore").read_text()
        assert NEW_FOLDER in (repo / "docs" / "notes.md").read_text()
        assert NEW_FOLDER in (repo / NEW_FOLDER / "settings.json").read_text()


class TestRenameStopsOnDirtyHarness:
    def test_should_stop_when_a_tracked_harness_file_is_dirty(self, tmp_path):
        repo = make_repo(tmp_path)
        (repo / OLD_FOLDER / "CLAUDE.md").write_text("# edited, not committed\n")

        result, home = run_rename(repo, tmp_path)

        assert result.returncode != 0
        assert (repo / OLD_FOLDER / "CLAUDE.md").is_file()
        assert not (repo / NEW_FOLDER).exists()
        assert not (home / ".claude").exists()

    def test_should_print_the_clearing_commands_when_a_tracked_harness_file_is_dirty(self, tmp_path):
        repo = make_repo(tmp_path)
        (repo / "install.sh").write_text("# edited, not committed\n")

        result, _ = run_rename(repo, tmp_path)

        output = result.stdout + result.stderr
        assert "install.sh" in output
        assert "git commit" in output
        assert "git restore" in output

    def test_should_run_when_settings_json_differs_only_in_the_model_effort_level_and_advisor_model_keys(self, tmp_path):
        repo = make_repo(tmp_path)
        session_choices = {"model": "opus", "effortLevel": "high", "advisorModel": "sonnet"}
        write_file(repo / OLD_FOLDER / "settings.json",
               json.dumps({**SETTINGS_BASE, **session_choices}, indent=4) + "\n")

        result, _ = run_rename(repo, tmp_path)

        assert result.returncode == 0, result.stderr
        moved = json.loads((repo / NEW_FOLDER / "settings.json").read_text())
        assert moved["model"] == "opus"

    def test_should_stop_when_settings_json_also_differs_in_another_key(self, tmp_path):
        repo = make_repo(tmp_path)
        write_file(repo / OLD_FOLDER / "settings.json",
               json.dumps({**SETTINGS_BASE, "model": "opus", "theme": "dark"}) + "\n")

        result, _ = run_rename(repo, tmp_path)

        assert result.returncode != 0
        assert (repo / OLD_FOLDER / "settings.json").is_file()
        assert not (repo / NEW_FOLDER).exists()


class TestRenameStopsOnRunningClaude:
    def test_should_stop_when_the_fake_process_list_holds_a_claude_process_outside_the_script_tree(self, tmp_path):
        repo = make_repo(tmp_path)
        process_list = QUIET_PROCESS_LIST + "52001 1 claude --resume\n"

        result, home = run_rename(repo, tmp_path, process_list=process_list)

        assert result.returncode != 0
        assert "claude" in result.stderr
        assert "52001" in result.stderr
        assert (repo / OLD_FOLDER / "CLAUDE.md").is_file()
        assert not (repo / NEW_FOLDER).exists()
        assert not (home / ".claude").exists()


class TestRenameIgnoresClaudeProcessesThatAreNotSessions:
    def test_should_not_stop_on_the_claude_in_chrome_native_host(self, tmp_path):
        repo = make_repo(tmp_path)
        process_list = (
            QUIET_PROCESS_LIST
            + "52002 1 /Users/someone/.local/bin/claude --chrome-native-host\n"
        )

        result, _ = run_rename(repo, tmp_path, process_list=process_list)

        assert result.returncode == 0, result.stderr
        assert (repo / NEW_FOLDER / "AGENTS.md").is_file()

    def test_should_still_stop_on_a_claude_session_started_with_a_permissions_flag(self, tmp_path):
        repo = make_repo(tmp_path)
        process_list = (
            QUIET_PROCESS_LIST
            + "52003 1 claude --allow-dangerously-skip-permissions\n"
        )

        result, _ = run_rename(repo, tmp_path, process_list=process_list)

        assert result.returncode != 0
        assert "52003" in result.stderr
        assert not (repo / NEW_FOLDER).exists()


class TestRenameStopsWhenProcessListingFails:
    def test_should_stop_when_the_process_listing_command_exits_non_zero(self, tmp_path):
        repo = make_repo(tmp_path)
        failing = tmp_path / "failing-ps.sh"
        failing.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
        failing.chmod(0o755)

        result, _ = run_rename(repo, tmp_path, ps_cmd=str(failing))

        assert result.returncode == 1
        assert str(failing) in result.stderr
        assert (repo / OLD_FOLDER / "CLAUDE.md").is_file()
        assert not (repo / NEW_FOLDER).exists()

    def test_should_stop_when_the_process_listing_command_does_not_exist(self, tmp_path):
        repo = make_repo(tmp_path)
        missing = str(tmp_path / "no-such-ps")

        result, _ = run_rename(repo, tmp_path, ps_cmd=missing)

        assert result.returncode == 1
        assert missing in result.stderr
        assert "Traceback" not in result.stderr
        assert (repo / OLD_FOLDER / "CLAUDE.md").is_file()
        assert not (repo / NEW_FOLDER).exists()


def _add_inventory(repo):
    """Commit 2 skills, 3 agents and 4 hook commands."""
    for skill in ("alpha", "beta"):
        write_file(repo / OLD_FOLDER / "skills" / skill / "SKILL.md", "# skill\n")
    write_file(repo / OLD_FOLDER / "skills" / "alpha" / "references" / "SKILL.md", "# nested\n")
    for agent in ("one", "two", "three"):
        write_file(repo / OLD_FOLDER / "agents" / f"{agent}.md", "# agent\n")
    write_file(repo / OLD_FOLDER / "agents" / "notes.txt", "not an agent\n")
    hooks = {
        "PreToolUse": [
            {"matcher": "Bash", "hooks": [
                {"type": "command", "command": "guard-a.sh"},
                {"type": "command", "command": "guard-b.sh"},
            ]},
            {"matcher": "Edit", "hooks": [{"type": "command", "command": "guard-c.sh"}]},
        ],
        "Stop": [{"hooks": [{"type": "command", "command": "stop.sh"}]}],
    }
    write_file(repo / OLD_FOLDER / "settings.json",
           json.dumps({**SETTINGS_BASE, "hooks": hooks}, indent=2) + "\n")
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-q", "-m", "inventory")


class TestRenameRecordsCountsBeforeTheMove:
    def test_should_record_the_skill_agent_and_hook_command_counts_before_the_move(self, tmp_path):
        repo = make_repo(tmp_path)
        _add_inventory(repo)

        result, _ = run_rename(repo, tmp_path, install_text=FAILING_INSTALL)

        assert result.returncode == 1
        assert "skills: before 2" in result.stdout
        assert "agents: before 3" in result.stdout
        assert "hook commands: before 4" in result.stdout


class TestRenamePrintsCountsBeforeAndAfter:
    def test_should_print_each_count_before_and_after_the_move_on_one_line_per_kind(self, tmp_path):
        repo = make_repo(tmp_path)
        _add_inventory(repo)

        result, _ = run_rename(repo, tmp_path)

        assert result.returncode == 0, result.stderr
        lines = result.stdout.splitlines()
        assert "skills: before 2, after 2" in lines
        assert "agents: before 3, after 3" in lines
        assert "hook commands: before 4, after 4" in lines

    def test_should_print_no_after_count_when_the_install_fails(self, tmp_path):
        repo = make_repo(tmp_path)
        _add_inventory(repo)

        result, _ = run_rename(repo, tmp_path, install_text=FAILING_INSTALL)

        assert "after" not in result.stdout


class TestRenameRollsBackOnFailedInstall:
    def test_should_move_the_folder_back_when_the_stub_install_command_exits_1(self, tmp_path):
        repo = make_repo(tmp_path)

        result, _ = run_rename(repo, tmp_path, install_text=FAILING_INSTALL)

        assert result.returncode == 1
        assert not (repo / NEW_FOLDER).exists()
        assert (repo / OLD_FOLDER / "CLAUDE.md").read_text() == "# Global instructions\n"
        assert OLD_FOLDER in (repo / "README.md").read_text()
        assert run_git(repo, "status", "--porcelain").stdout == ""

    def test_should_move_an_agents_md_harness_folder_back_unchanged_when_the_stub_install_command_exits_1(self, tmp_path):
        repo = _make_agents_md_repo(tmp_path)

        result, _ = run_rename(repo, tmp_path, install_text=FAILING_INSTALL)

        assert result.returncode == 1
        assert not (repo / NEW_FOLDER).exists()
        assert (repo / OLD_FOLDER / "AGENTS.md").read_text() == "# Global instructions\n"
        assert run_git(repo, "status", "--porcelain").stdout == ""


def _counting_install(tmp_path, first_run_body, later_runs_body=""):
    """An install stub that logs each call and runs a different
    body on the first call than on later ones."""
    calls = tmp_path / "install-calls.log"
    return calls, (
        "#!/bin/sh\n"
        f'echo run >> "{calls}"\n'
        'mkdir -p "$HOME/.claude"\n'
        f'if [ "$(wc -l < "{calls}")" -eq 1 ]; then\n{first_run_body}\n'
        f"else\n{later_runs_body or ':'}\nfi\n"
    )


class TestRenameRollsBackWhenInstallLeavesAnAgentsMdLink:
    def test_should_move_the_folder_back_and_re_run_install_when_the_install_makes_a_second_link_in_the_claude_home(self, tmp_path):
        repo = make_repo(tmp_path)
        calls, install = _counting_install(
            tmp_path,
            'ln -sfn "$PWD/configs/ai-docs/agents-cli/AGENTS.md" "$HOME/.claude/AGENTS.md"',
        )

        result, _ = run_rename(repo, tmp_path, install_text=install)

        assert result.returncode == 1
        assert not (repo / NEW_FOLDER).exists()
        assert (repo / OLD_FOLDER / "CLAUDE.md").read_text() == "# Global instructions\n"
        assert run_git(repo, "status", "--porcelain").stdout == ""
        assert len(calls.read_text().splitlines()) == 2
        assert "move was undone" in result.stderr


class TestRenameRollsBackWhenInstallExitsZeroButLeavesDanglingLinks:
    def test_should_move_the_folder_back_and_re_run_install_when_a_claude_home_link_still_names_the_old_folder(self, tmp_path):
        repo = make_repo(tmp_path)
        calls, install = _counting_install(
            tmp_path,
            f'ln -sfn "$PWD/{OLD_FOLDER}/skills" "$HOME/.claude/skills"',
        )

        result, home = run_rename(repo, tmp_path, install_text=install)

        assert result.returncode == 1
        assert not (repo / NEW_FOLDER).exists()
        assert (repo / OLD_FOLDER / "CLAUDE.md").is_file()
        assert len(calls.read_text().splitlines()) == 2
        assert "move was undone" in result.stderr
        assert "Renamed" not in result.stdout

    def test_should_not_flag_a_claude_home_link_that_points_into_the_new_folder(self, tmp_path):
        repo = make_repo(tmp_path)
        _, install = _counting_install(
            tmp_path,
            'ln -sfn "$PWD/configs/ai-docs/agents-cli/AGENTS.md" "$HOME/.claude/CLAUDE.md"',
        )

        result, _ = run_rename(repo, tmp_path, install_text=install)

        assert result.returncode == 0, result.stderr


LEFTOVER_INSTALL = f"""#!/bin/sh
mkdir -p "$HOME/.claude"
ln -sfn "$PWD/configs/ai-docs/agents-cli/AGENTS.md" "$HOME/.claude/CLAUDE.md"
echo "{OLD_FOLDER}" > late-note.txt
git add late-note.txt
"""

LEAD_AFTER_THE_MOVE = "The folder was moved and installed, but"


class TestRenameExitMessagesSayTheFolderWasAlreadyMoved:
    def test_should_say_the_folder_was_moved_and_installed_when_tracked_files_still_name_the_old_folder(self, tmp_path):
        repo = make_repo(tmp_path)

        result, _ = run_rename(repo, tmp_path, install_text=LEFTOVER_INSTALL)

        assert result.returncode == 1
        assert LEAD_AFTER_THE_MOVE in result.stderr
        assert "late-note.txt" in result.stderr


INSTALL_SH_LINK = re.compile(
    r"^ln .*configs/ai-docs/[^/ ]+/(?:CLAUDE|AGENTS)\.md (\S+)$", re.MULTILINE
)


class TestInstallShNamesTheInstructionsLink:
    def test_should_name_claude_md_as_the_link_destination_so_the_rename_rewrite_cannot_change_its_basename(self):
        install_sh = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        destinations = INSTALL_SH_LINK.findall(install_sh)

        assert destinations == ["~/.claude/CLAUDE.md"]
