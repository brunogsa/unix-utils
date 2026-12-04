"""Invariants spread across install.sh and settings.json.

Scoped to files an interpreter reads. CLAUDE.md prose stays
out: its reader is an LLM, so a check on it catches a wording
edit and never the behavior it asks for.

Usage:
  ./run-tests.py <this file>
"""

import glob
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
INSTALL_SH = REPO_ROOT / "install.sh"
AGENTS_CLI = REPO_ROOT / "configs" / "ai-docs" / "agents-cli"
SETTINGS_PATH = "configs/ai-docs/agents-cli/settings.json"
STATUSLINE_SH = AGENTS_CLI / "scripts" / "statusline.sh"
CLAUDE_HUD_CONFIG = AGENTS_CLI / "plugins" / "claude-hud" / "config.json"
HOOKS_DIR = AGENTS_CLI / "hooks"
SUBAGENT_BUMP_HOOK = HOOKS_DIR / "render-subagent-compaction-count.py"
DEAD_COMPACT_ROUTER = HOOKS_DIR / "claude-tmux-compact-bump.py"
DEAD_COMPACT_ROUTER_HARNESS = HOOKS_DIR / "tests" / "test-claude-tmux-compact-bump.sh"
PYTEST_SITE_PACKAGES_GUARD = 'if [[ -d "$pytest_site_packages" ]]; then'
PYTEST_SITE_PACKAGES_LINK = re.compile(
    r'^ *ln -sfn "\$pytest_site_packages" ~/unix-utils/configs/ai-docs/agents-cli/scripts/\.pytest-site-packages$'
)
SUITE_GLOBS = [
    "configs/ai-docs/agents-cli/tests/test-*.sh",
    "configs/ai-docs/agents-cli/scripts/tests/test-*.sh",
    "configs/ai-docs/agents-cli/hooks/tests/test-*.sh",
    "configs/ai-docs/agents-cli/skills/*/scripts/tests/test-*.sh",
    "configs/ai-docs/agents-cli/tools/*/tests/test-*.sh",
    "configs/ai-docs/agents-cli/scripts/*/tests/test-*.sh",
]


@pytest.fixture(scope="module")
def git_env(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    return {"PATH": os.environ["PATH"], "HOME": str(home), "LC_ALL": "C"}


def run_git(git_env, *args):
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True, env=git_env, check=True
    ).stdout


@pytest.fixture(scope="module")
def committed_settings(git_env):
    """settings.json at this checkout's HEAD, so session-scoped
    /model, /effort and /advisor writes in the working tree,
    never committed, cannot flap these tests."""
    return json.loads(run_git(git_env, "show", f"HEAD:{SETTINGS_PATH}"))


@pytest.fixture(scope="module")
def working_settings():
    """The working-tree settings.json. Hook wiring and
    permissions are never written per session, so a wiring
    change is red before its commit lands."""
    return json.loads((REPO_ROOT / SETTINGS_PATH).read_text())


def install_lines():
    return INSTALL_SH.read_text().splitlines()


def count_matching(pattern, flags=0):
    return sum(1 for line in install_lines() if re.search(pattern, line, flags))


def jq_raw(value):
    """What jq -r prints for one value."""
    if isinstance(value, str):
        return value
    return json.dumps(value)


def pytest_site_packages_block():
    """install.sh lines from the pytest site-packages guard up
    to its matching else or fi."""
    block = []
    inside = False
    for line in install_lines():
        if not inside:
            inside = line == PYTEST_SITE_PACKAGES_GUARD
        elif line in ("else", "fi"):
            break
        else:
            block.append(line)
    return block


def session_start_compact_commands(settings):
    return [
        hook["command"]
        for entry in settings["hooks"]["SessionStart"]
        if entry.get("matcher") == "compact"
        for hook in entry["hooks"]
    ]


def session_start_matchers_for(settings, command):
    return "\n".join(
        jq_raw(entry.get("matcher"))
        for entry in settings["hooks"]["SessionStart"]
        if any(hook.get("command") == command for hook in entry["hooks"])
    )


def suite_exec_bit_violations(git_env):
    """Tracked suites under the run-tests.py bash globs whose
    git INDEX mode is not 100755: a clone materializes the
    index mode, so a filesystem-only chmod still breaks it."""
    suites = [path for pattern in SUITE_GLOBS for path in sorted(glob.glob(pattern, root_dir=REPO_ROOT))]
    if not suites:
        return []
    staged = run_git(git_env, "ls-files", "-s", "--", *suites)
    violations = []
    for line in staged.splitlines():
        meta, path = line.split("\t", 1)
        if meta.split()[0] != "100755":
            violations.append(path)
    return sorted(violations)


class TestInstallScriptContract:
    def test_should_install_ccstatusline_and_ccburn_as_npm_globals(self):
        lines = install_lines()

        assert (lines.count("npm install -g ccstatusline"), lines.count("npm install -g ccburn")) == (1, 1)

    def test_should_link_the_pipx_pytest_site_packages_into_the_scripts_tree_only_when_that_dir_resolved(self):
        link_count = sum(1 for line in pytest_site_packages_block() if PYTEST_SITE_PACKAGES_LINK.search(line))

        assert link_count == 1

    def test_should_fail_when_the_orphaned_codeburn_npm_global_install_line_survives(self):
        assert install_lines().count("npm install -g codeburn") == 0

    def test_should_install_or_symlink_statusline_tier_py_via_install_sh(self):
        assert count_matching("statusline-tier.py") > 0

    def test_should_stay_a_no_op_on_re_run_for_the_section_claude_hud_previously_occupied(self):
        counts = [
            count_matching("claude plugin marketplace add jarrodwatts/claude-hud"),
            count_matching("claude plugin install claude-hud@claude-hud"),
            count_matching("mkdir -p ~/.claude/plugins/claude-hud"),
            count_matching("plugins/claude-hud/config.json"),
            count_matching("claude-hud:setup"),
        ]

        assert counts == [0, 0, 0, 0, 0]

    def test_should_fail_when_any_claude_hud_marketplace_plugin_or_symlink_step_survives(self):
        assert count_matching("claude-hud", re.IGNORECASE) == 0


class TestSettingsEnvContract:
    def test_should_set_max_concurrent_subagents_to_the_string_16_in_the_committed_env_block(self, committed_settings):
        assert jq_raw(committed_settings["env"].get("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS")) == "16"

    def test_should_keep_the_three_pre_existing_env_keys_intact_alongside_the_new_cap(self, committed_settings):
        env = committed_settings["env"]
        keys = [
            "CLAUDE_CODE_DISABLE_1M_CONTEXT",
            "CLAUDE_CODE_AUTO_COMPACT_WINDOW",
            "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH",
        ]

        assert [jq_raw(env.get(key)) for key in keys] == ["1", "200000", "4"]

    def test_should_fail_when_the_committed_env_block_defines_claude_code_subagent_model(self, committed_settings):
        assert "CLAUDE_CODE_SUBAGENT_MODEL" not in committed_settings["env"]

    def test_should_disable_the_native_advisor_in_the_committed_env_block(self, committed_settings):
        assert json.dumps(committed_settings["env"].get("CLAUDE_CODE_DISABLE_ADVISOR_TOOL")) == '"1"'


class TestSettingsModelDefaults:
    def test_should_record_model_as_sonnet_in_the_committed_settings_json(self, committed_settings):
        assert jq_raw(committed_settings.get("model")) == "sonnet"


class TestClaudeHudRemoval:
    def test_should_point_statusline_command_at_the_ccstatusline_invocation(self, committed_settings):
        command = committed_settings["statusLine"]["command"]

        assert (
            bool(re.search("ccburn", command)),
            bool(re.search("ccstatusline", command)),
            not re.search("statusline.sh", command),
        ) == (True, True, True)

    def test_should_fail_when_scripts_statusline_sh_still_exists(self):
        assert not STATUSLINE_SH.is_file()

    def test_should_fail_when_enabled_plugins_still_lists_claude_hud(self, committed_settings):
        assert "claude-hud@claude-hud" not in committed_settings["enabledPlugins"]

    def test_should_fail_when_the_plugins_claude_hud_config_file_still_exists(self):
        assert not CLAUDE_HUD_CONFIG.is_file()

    def test_should_fail_when_extra_known_marketplaces_still_lists_claude_hud(self, committed_settings):
        assert "claude-hud" not in committed_settings["extraKnownMarketplaces"]


class TestSubagentCompactionCounterWiring:
    def test_should_run_the_subagent_compaction_bump_hook_when_a_subagent_stops(self, working_settings):
        commands = [
            hook["command"] for entry in working_settings["hooks"].get("SubagentStop") or [] for hook in entry["hooks"]
        ]

        assert any(re.search("hooks/render-subagent-compaction-count.py", command) for command in commands)

    def test_should_ship_the_subagent_compaction_bump_hook_script_the_settings_command_names(self):
        assert SUBAGENT_BUMP_HOOK.is_file()

    def test_should_allow_the_subagent_compaction_bump_hook_path_bare_and_python3_prefixed_on_both_macos_and_linux(
        self, working_settings
    ):
        allow = working_settings["permissions"]["allow"]
        hook_paths = [
            "/Users/brunoagostini/unix-utils/configs/ai-docs/agents-cli/hooks/render-subagent-compaction-count.py",
            "/home/brunogsa/unix-utils/configs/ai-docs/agents-cli/hooks/render-subagent-compaction-count.py",
            "~/.claude/hooks/render-subagent-compaction-count.py",
        ]

        assert [sum(1 for entry in allow if path in entry) for path in hook_paths] == [2, 2, 2]

    def test_should_bump_the_main_compaction_counter_straight_from_the_title_script_on_a_main_session_compaction(
        self, working_settings
    ):
        commands = session_start_compact_commands(working_settings)

        assert any(re.search("tmux-window-title.py --bump-counter", command) for command in commands)

    def test_should_fail_when_the_session_start_compaction_router_is_still_wired(self, working_settings):
        commands = session_start_compact_commands(working_settings)

        assert not any(re.search("claude-tmux-compact-bump.py", command) for command in commands)

    def test_should_fail_when_the_dead_session_start_compaction_router_script_or_its_harness_survives(self):
        assert (DEAD_COMPACT_ROUTER.is_file(), DEAD_COMPACT_ROUTER_HARNESS.is_file()) == (False, False)


class TestTmuxTitleSessionStartWiring:
    def test_should_wire_the_reset_entry_on_startup_clear_resume_and_fork(self, committed_settings):
        command = "python3 ~/.claude/scripts/tmux-window-title.py --reset-counter"

        assert session_start_matchers_for(committed_settings, command) == "startup|clear|resume|fork"

    def test_should_wire_the_reminder_entry_on_startup_clear_resume_and_fork_but_never_on_compact(
        self, committed_settings
    ):
        command = "python3 ~/.claude/hooks/post-tmux-title-reminder.py"

        assert session_start_matchers_for(committed_settings, command) == "startup|clear|resume|fork"


class TestOpenInTmuxPermissions:
    def test_should_prompt_for_every_open_in_tmux_call_since_it_runs_any_shell_command_it_is_given(
        self, working_settings
    ):
        allow = working_settings["permissions"]["allow"]

        assert [entry for entry in allow if "open-in-tmux.py" in entry and "*" in entry] == []


class TestSuiteExecBitPermissions:
    def test_should_mark_every_run_tests_discovered_suite_executable_in_the_git_index(self, git_env):
        assert suite_exec_bit_violations(git_env) == []
