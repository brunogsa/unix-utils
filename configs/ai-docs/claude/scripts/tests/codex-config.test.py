import json
import re
import tomllib
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[2] / "codex" / "config.toml"
HOOKS_JSON_PATH = Path(__file__).resolve().parents[2] / "codex" / "hooks.json"
SESSION_START_SOURCES = ("startup", "resume", "clear", "fork")
COMPACT_SOURCE = "compact"
TITLE_REMINDER = "bash ~/.claude/hooks/claude-tmux-title-reminder.sh"
TITLE_COMPACT_REMINDER = "bash ~/.claude/hooks/claude-tmux-title-compact-reminder.sh"
TITLE_RESET_COUNTER = "bash ~/.claude/scripts/tmux-window-title.sh --reset-counter"
TITLE_BUMP_COUNTER = "bash ~/.claude/scripts/tmux-window-title.sh --bump-counter"
IMPLEMENT_COMPACT_REMINDER = "bash ~/.claude/hooks/claude-implement-compact-reminder.sh"
SKILL_RELOAD = "bash ~/.claude/hooks/claude-compact-skill-reload.sh"
TITLE_RELEASE_OWNER = "bash ~/.claude/scripts/tmux-window-title.sh --release-owner"


# The one repo path the source may hold: the harness's own
# scripts, spelled from $HOME so the install render expands
# it per machine.
HARNESS_HOME_PREFIX = "$HOME/unix-utils/configs/ai-docs/"


def load_config():
    with CONFIG_PATH.open("rb") as handle:
        return tomllib.load(handle)


def test_should_default_codex_to_no_approval_prompts_with_full_disk_and_network_access():
    config = load_config()

    assert config["approval_policy"] == "never"
    assert config["sandbox_mode"] == "danger-full-access"


def test_should_compact_the_main_session_at_200000_tokens():
    config = load_config()

    assert config["model_auto_compact_token_limit"] == 200000


def test_should_show_model_effort_context_weekly_usage_and_thread_cost_with_no_5h_item():
    status_line = load_config()["tui"]["status_line"]

    assert status_line == [
        "model-with-reasoning",
        "context-used",
        "weekly-limit",
        "estimated-thread-cost",
    ]


def test_should_turn_on_the_status_line_provider_and_point_it_at_the_harness_server():
    config = load_config()
    provider = config["tui"]["status_line_provider"]
    server = config["mcp_servers"][provider["server"]]

    assert config["features"]["tui_extensions_statusline"] is True
    assert provider["tool"] == "statusline"
    assert server["command"] == (
        "$HOME/unix-utils/configs/ai-docs/claude/scripts/run-codex-statusline-server.py"
    )


def test_should_search_the_web_live():
    assert load_config()["web_search"] == "live"


def collect_strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from collect_strings(key)
            yield from collect_strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from collect_strings(item)


def collect_commands(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "command" and isinstance(value, str):
                yield value
            else:
                yield from collect_commands(value)
    elif isinstance(node, list):
        for item in node:
            yield from collect_commands(item)


def test_should_hold_no_absolute_path_into_a_work_repo():
    forbidden = ["/Users/", "/home/", "configs/ai-docs/"]

    offenders = [
        text
        for text in collect_strings(load_config())
        if any(token in text.replace(HARNESS_HOME_PREFIX, "") for token in forbidden)
    ]

    assert offenders == []


def test_should_hold_no_relative_path_in_an_mcp_or_hook_command():
    # Codex resolves a relative path against /etc/codex,
    # so a relative command never finds its script.
    offenders = [
        command
        for command in collect_commands(load_config())
        if "/" in command and not command.startswith(("/", "$HOME/"))
    ]

    assert offenders == []


def test_should_hold_no_users_home_or_configs_ai_docs_path_leaving_them_to_the_render():
    # The source keeps $HOME-relative forms;
    # the install render expands them.
    source = CONFIG_PATH.read_text().replace(HARNESS_HOME_PREFIX, "")

    present = [
        prefix
        for prefix in ["/Users/", "/home/", "configs/ai-docs/"]
        if prefix in source
    ]

    assert present == []


def test_should_define_no_profile_since_auto_mode_stays_a_launch_flag():
    config = load_config()

    assert "profile" not in config
    assert "profiles" not in config


def test_should_cap_subagents_at_16_at_a_time_under_the_agents_table():
    assert load_config()["agents"]["max_concurrent_threads_per_session"] == 16


def test_should_set_no_multi_agent_v2_thread_cap_that_would_override_the_agents_table():
    multi_agent_v2 = load_config().get("features", {}).get("multi_agent_v2", {})

    # A bare `multi_agent_v2 = true` is a bool: no cap.
    caps = (
        [key for key in multi_agent_v2 if "thread" in key or "concurren" in key]
        if isinstance(multi_agent_v2, dict)
        else []
    )

    assert caps == []


def test_should_leave_subagent_default_context_limits_off_so_subagents_inherit_the_200000_token_compaction():
    assert load_config()["features"]["subagent_default_context_limits"] is False


def test_should_register_the_auto_review_policy_with_every_claude_soft_deny_rule():
    policy = load_config()["auto_review"]["policy"].lower()

    # Claude's two soft-deny rules: the production psql alias
    # and the evidence production files.
    assert "deny" in policy
    assert "psql" in policy
    assert "production" in policy
    assert "evidence" in policy


def test_should_reach_chrome_devtools_linear_slack_and_drive_through_a_plugin_or_the_official_mcp_server():
    config = load_config()
    servers = config["mcp_servers"]
    plugins = config["plugins"]

    chrome = servers["chrome-devtools"]
    assert chrome["command"] == "npx"
    assert "chrome-devtools-mcp@1.13.0" in chrome["args"]

    assert servers["linear"]["url"] == "https://mcp.linear.app/mcp"

    assert plugins["slack@openai-curated"]["enabled"] is True
    drive_plugins = [name for name in plugins if name.startswith("google-drive@")]
    assert len(drive_plugins) == 1
    assert plugins[drive_plugins[0]]["enabled"] is True

    # Fallbacks stay named, switched off while the plugin works.
    assert servers["slack"]["url"] == "https://mcp.slack.com/mcp"
    assert servers["slack"]["enabled"] is False
    assert servers["google-drive"]["url"] == "https://drivemcp.googleapis.com/mcp/v1"
    assert servers["google-drive"]["enabled"] is False



def load_hooks_file():
    return json.loads(HOOKS_JSON_PATH.read_text(encoding="utf-8"))


def session_start_commands(source):
    """Each SessionStart command whose matcher selects `source`.

    A group with no matcher selects every source, per the Codex
    hooks guide: https://learn.chatgpt.com/docs/hooks
    """
    commands = []
    for group in load_hooks_file()["hooks"].get("SessionStart", []):
        matcher = group.get("matcher")
        if matcher is None or re.fullmatch(matcher, source):
            commands.extend(hook["command"] for hook in group["hooks"])
    return commands


def test_should_register_the_tmux_title_hook_on_codexs_matching_events():
    for source in SESSION_START_SOURCES:
        commands = session_start_commands(source)
        assert TITLE_REMINDER in commands
        assert TITLE_RESET_COUNTER in commands

    compact_commands = session_start_commands(COMPACT_SOURCE)
    assert TITLE_COMPACT_REMINDER in compact_commands
    assert TITLE_BUMP_COUNTER in compact_commands

    # The start-of-session directive stays off after a compact.
    assert TITLE_REMINDER not in compact_commands


def test_should_register_the_canary_hook_on_codexs_matching_events():
    # Claude Code has no canary hook: the rule lives in the
    # global instructions, which Codex loads as AGENTS.md.
    #
    # A hook would repeat that rule, so none is registered and
    # the description says where the canary comes from.
    hooks_file = load_hooks_file()

    assert "canary" not in json.dumps(hooks_file["hooks"]).lower()
    assert "canary" in hooks_file["description"]
    assert "AGENTS.md" in hooks_file["description"]


def test_should_register_the_compaction_re_ground_hook_on_codexs_matching_events():
    commands = session_start_commands(COMPACT_SOURCE)
    description = load_hooks_file()["description"]

    assert IMPLEMENT_COMPACT_REMINDER in commands

    # Only the compact source: a fresh session has nothing to
    # re-ground.
    for source in SESSION_START_SOURCES:
        assert IMPLEMENT_COMPACT_REMINDER not in session_start_commands(source)

    # The skill-reload hook greps a Claude transcript for Skill
    # tool calls, which a Codex transcript never holds, so it
    # would run and do nothing. It is a named gap instead.
    assert SKILL_RELOAD not in commands
    assert "claude-compact-skill-reload" in description

    # The two jobs Codex has no event for stay named gaps.
    assert "PostToolUseFailure" in description
    assert "StopFailure" in description


def test_should_release_the_title_owner_on_codexs_session_end_within_its_3_second_cap():
    # Codex sends SessionEnd reason "other" only, which
    # --release-owner treats as a process exit, so it frees the
    # window.

    # Codex runs it synchronously: the default timeout is 1 s
    # and the cap is 3 s, per
    # https://learn.chatgpt.com/docs/hooks.md
    hooks_file = load_hooks_file()
    groups = hooks_file["hooks"].get("SessionEnd", [])
    hooks = [hook for group in groups for hook in group["hooks"]]

    release = [hook for hook in hooks if hook["command"] == TITLE_RELEASE_OWNER]

    assert len(release) == 1
    assert release[0]["timeout"] == 3
    assert "SessionEnd" in hooks_file["description"]
