import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "run-codex-link-install.py"


def test_help_describes_what_the_script_does():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True
    )

    assert result.returncode == 0
    assert "Link the harness into the Codex user-side paths" in result.stdout

HARNESS = Path("configs/ai-docs/claude")
INSTRUCTIONS_SOURCE = HARNESS / "CLAUDE.md"
AGENTS_SOURCE = HARNESS / ".generated" / "codex-agents"
SKILLS_SOURCE = HARNESS / "skills"
CODEX_SKILLS = HARNESS / ".generated" / "codex-skills"
SETTINGS_SOURCE = HARNESS / "settings.json"
SYSTEM_CONFIG_SOURCE = HARNESS / ".generated" / "codex-config" / "config.toml"
SYSTEM_HOOKS_SOURCE = HARNESS / "codex" / "hooks.json"
CONFIG_TEMPLATE = HARNESS / "codex" / "config.toml"
CONFIG_TEMPLATE_TEXT = """\
[features]
subagent_default_context_limits = false

[mcp_servers.notes]
command = "$HOME/bin/notes-server"
args = ["--root", "$HOME/notes", "--cache", "$HOME/.cache/notes"]

[mcp_servers.search]
command = "node"
args = [
  "$HOME/search/index.js",
]

[mcp_servers.linear]
url = "https://mcp.linear.app/mcp"

[profile]
note = "$HOME stays in non-MCP tables"
"""


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "unix-utils"
    (root / INSTRUCTIONS_SOURCE).parent.mkdir(parents=True)
    (root / INSTRUCTIONS_SOURCE).write_text("# Shared instructions\n")
    (root / AGENTS_SOURCE).mkdir(parents=True)
    (root / SKILLS_SOURCE).mkdir(parents=True)
    (root / CONFIG_TEMPLATE).parent.mkdir(parents=True)
    (root / CONFIG_TEMPLATE).write_text(CONFIG_TEMPLATE_TEXT)
    (root / SYSTEM_HOOKS_SOURCE).write_text("{}\n")
    write_settings(root, {"model": "sonnet"})
    return root


def write_settings(repo, settings):
    (repo / SETTINGS_SOURCE).write_text(json.dumps(settings))


def write_skill(repo, folder, name):
    """A harness skill; name None leaves out its name: line."""
    skill_file = repo / SKILLS_SOURCE / folder / "SKILL.md"
    skill_file.parent.mkdir(parents=True)
    name_line = f"name: {name}\n" if name else ""
    skill_file.write_text(f"---\n{name_line}description: A skill.\n---\n")


def codex_skill_links(repo):
    """Each entry of the generated Codex skills folder."""
    return {entry.name: entry.readlink() if entry.is_symlink() else None
            for entry in (repo / CODEX_SKILLS).iterdir()}


@pytest.fixture
def home(tmp_path):
    folder = tmp_path / "home"
    folder.mkdir()
    return folder


@pytest.fixture
def etc(tmp_path):
    return tmp_path / "etc"


@pytest.fixture
def sudo_log(tmp_path):
    return tmp_path / "sudo.log"


@pytest.fixture
def fake_sudo(tmp_path, sudo_log):
    """Stand-in for sudo: log argv, then run the command."""
    script = tmp_path / "fake-sudo"
    script.write_text(f'#!/bin/sh\necho "$*" >> {sudo_log}\nexec "$@"\n')
    script.chmod(0o755)
    return script


def doctor_check(check_id, status, summary="all good"):
    category = check_id.split(".")[0]
    return {
        "id": check_id,
        "category": category,
        "status": status,
        "summary": summary,
        "details": {},
        "remediation": None,
        "durationMs": 3,
    }


def doctor_reply(*checks, overall="ok"):
    """Codex 0.172 shape: checks is a dict keyed by check id."""
    return json.dumps(
        {
            "schemaVersion": 1,
            "generatedAt": "2026-01-01T00:00:00Z",
            "overallStatus": overall,
            "codexVersion": "0.172.0",
            "checks": {check["id"]: check for check in checks},
        }
    )


DOCTOR_OK = doctor_reply(
    doctor_check("config.load", "ok"),
    doctor_check("mcp.config", "ok"),
)


@pytest.fixture
def fake_bin(tmp_path):
    folder = tmp_path / "fake-bin"
    folder.mkdir()
    return folder


@pytest.fixture
def codex_reply(fake_bin):
    """A fake codex on PATH; the real binary never runs."""
    script = fake_bin / "codex"

    def set_reply(reply, exit_code=0):
        script.write_text(f"#!/bin/sh\ncat <<'EOF'\n{reply}\nEOF\nexit {exit_code}\n")
        script.chmod(0o755)

    set_reply(DOCTOR_OK)
    return set_reply


@pytest.fixture
def run_install(home, repo, etc, fake_sudo, fake_bin, codex_reply):
    # codex_reply is listed so the fake codex exists first.
    def run():
        env = {**os.environ, "PATH": f"{fake_bin}:{os.environ['PATH']}"}
        return subprocess.run(
            [
                sys.executable, str(SCRIPT),
                "--home", str(home), "--repo", str(repo),
                "--etc", str(etc), "--sudo", str(fake_sudo),
            ],
            capture_output=True,
            text=True,
            env=env,
        )

    return run


def link_state(home):
    paths = [
        home / ".codex" / "AGENTS.md",
        home / ".codex" / "agents",
        home / ".agents" / "skills",
    ]
    return {str(p): (p.is_symlink(), p.readlink() if p.is_symlink() else None) for p in paths}


def test_should_link_the_codex_instructions_and_agents_to_the_harness_and_skills_to_the_generated_codex_skills_folder(
    home, repo, run_install
):
    result = run_install()

    assert result.returncode == 0, result.stderr
    assert (home / ".codex" / "AGENTS.md").readlink() == repo / INSTRUCTIONS_SOURCE
    assert (home / ".codex" / "agents").readlink() == repo / AGENTS_SOURCE
    assert (home / ".agents" / "skills").readlink() == repo / CODEX_SKILLS
    assert (home / ".codex" / "AGENTS.md").read_text() == "# Shared instructions\n"


def test_should_link_each_harness_skill_folder_into_the_generated_codex_skills_folder(repo, run_install):
    write_skill(repo, "improve-from-user", "improve-from-user")
    write_skill(repo, "debug-sync-agreement-flow", "debug-sync-agreement-flow")

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert codex_skill_links(repo) == {
        "improve-from-user": repo / SKILLS_SOURCE / "improve-from-user",
        "debug-sync-agreement-flow": repo / SKILLS_SOURCE / "debug-sync-agreement-flow",
    }


def test_should_keep_the_synced_skills_out_of_the_codex_skills_folder(repo, run_install):
    write_skill(repo, "improve-from-user", "improve-from-user")
    synced_bucket = Path("synced") / "906ecd05-59be-4ca6_b8b84961-acca-4cae"
    write_skill(repo, synced_bucket / "pptx", "pptx")

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert list(codex_skill_links(repo)) == ["improve-from-user"]


def test_should_remove_the_codex_link_of_a_skill_deleted_since_the_last_run(repo, run_install):
    write_skill(repo, "improve-from-user", "improve-from-user")
    write_skill(repo, "debug-sync-agreement-flow", "debug-sync-agreement-flow")
    run_install()
    deleted = repo / SKILLS_SOURCE / "debug-sync-agreement-flow"
    (deleted / "SKILL.md").unlink()
    deleted.rmdir()

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert list(codex_skill_links(repo)) == ["improve-from-user"]


def test_should_keep_a_file_placed_by_hand_in_the_codex_skills_folder(repo, run_install):
    (repo / CODEX_SKILLS).mkdir(parents=True)
    hand_made = repo / CODEX_SKILLS / "notes.txt"
    hand_made.write_text("why pptx is hidden\n")

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert hand_made.read_text() == "why pptx is hidden\n"


# Claude Code's settings.json skillOverrides: a skill set to
# "off" stays out of Codex too.

def test_should_keep_out_a_skill_the_claude_code_settings_turn_off_by_its_name_when_its_folder_is_named_otherwise(
    repo, run_install
):
    write_skill(repo, "improve-from-user", "improve-from-user")
    write_skill(repo, "coach", "english-coach")
    write_settings(repo, {"skillOverrides": {"english-coach": "off"}})

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert list(codex_skill_links(repo)) == ["improve-from-user"]


def test_should_keep_out_a_skill_with_no_name_line_that_the_claude_code_settings_turn_off_by_its_folder_name(
    repo, run_install
):
    write_skill(repo, "improve-from-user", "improve-from-user")
    write_skill(repo, "gh-answer-claude-mentions", None)
    write_settings(repo, {"skillOverrides": {"gh-answer-claude-mentions": "off"}})

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert list(codex_skill_links(repo)) == ["improve-from-user"]


def test_should_still_link_a_skill_the_claude_code_settings_only_restrict(repo, run_install):
    write_skill(repo, "brag", "brag")
    write_settings(repo, {"skillOverrides": {"brag": "user-invocable-only"}})

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert list(codex_skill_links(repo)) == ["brag"]


def test_should_exit_non_zero_naming_the_claude_code_settings_when_they_are_missing_and_link_no_skills(
    home, repo, run_install
):
    write_skill(repo, "english-coach", "english-coach")
    (repo / SETTINGS_SOURCE).unlink()

    result = run_install()

    assert result.returncode == 1
    assert str(repo / SETTINGS_SOURCE) in result.stderr
    assert not (home / ".agents" / "skills").is_symlink()


def test_should_exit_non_zero_naming_the_claude_code_settings_when_they_are_not_valid_json_and_link_no_skills(
    home, repo, run_install
):
    write_skill(repo, "english-coach", "english-coach")
    (repo / SETTINGS_SOURCE).write_text('{"skillOverrides": {"english-coach": "off",}')

    result = run_install()

    assert result.returncode == 1
    assert str(repo / SETTINGS_SOURCE) in result.stderr
    assert not (home / ".agents" / "skills").is_symlink()


def test_should_change_nothing_on_a_second_run(home, repo, run_install):
    write_skill(repo, "improve-from-user", "improve-from-user")
    run_install()
    before = link_state(home)
    skill_link = repo / CODEX_SKILLS / "improve-from-user"
    watched = [*before, str(skill_link)]
    mtimes = {p: Path(p).lstat().st_mtime_ns for p in watched}

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert link_state(home) == before
    assert skill_link.readlink() == repo / SKILLS_SOURCE / "improve-from-user"
    assert {p: Path(p).lstat().st_mtime_ns for p in watched} == mtimes
    assert list((home / ".codex").glob("*.bak-*")) == []


def test_should_replace_a_codex_side_regular_file_with_the_link_again_after_backing_it_up(home, repo, run_install):
    codex_folder = home / ".codex"
    codex_folder.mkdir()
    (codex_folder / "AGENTS.md").write_text("hand-edited instructions\n")

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert (codex_folder / "AGENTS.md").readlink() == repo / INSTRUCTIONS_SOURCE
    backups = list(codex_folder.glob("AGENTS.md.bak-*"))
    assert len(backups) == 1
    assert backups[0].read_text() == "hand-edited instructions\n"
    assert str(backups[0]) in result.stdout


def test_should_keep_the_backup_of_a_replaced_skills_file_and_print_its_path_beside_the_link(home, repo, run_install):
    agents_folder = home / ".agents"
    agents_folder.mkdir()
    (agents_folder / "skills").write_text("hand-made skills index\n")

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert (agents_folder / "skills").readlink() == repo / CODEX_SKILLS
    (backup,) = agents_folder.glob("skills.bak-*")
    assert backup.read_text() == "hand-made skills index\n"
    assert f"backed up {agents_folder / 'skills'} to {backup}" in result.stdout.splitlines()


def test_should_skip_sudo_when_both_system_links_already_point_at_the_harness(
    home, repo, etc, sudo_log, run_install
):
    (etc / "codex").mkdir(parents=True)
    (etc / "codex" / "config.toml").symlink_to(repo / SYSTEM_CONFIG_SOURCE)
    (etc / "codex" / "hooks.json").symlink_to(repo / SYSTEM_HOOKS_SOURCE)

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert not sudo_log.exists()


def test_should_run_sudo_mkdir_of_the_system_folder_before_writing_the_two_links(
    home, repo, etc, sudo_log, run_install
):
    config_link = etc / "codex" / "config.toml"
    hooks_link = etc / "codex" / "hooks.json"

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert sudo_log.read_text().splitlines() == [
        f"mkdir -p {etc / 'codex'}",
        f"ln -sfn {repo / SYSTEM_CONFIG_SOURCE} {config_link}",
        f"ln -sfn {repo / SYSTEM_HOOKS_SOURCE} {hooks_link}",
    ]
    assert config_link.readlink() == repo / SYSTEM_CONFIG_SOURCE
    assert hooks_link.readlink() == repo / SYSTEM_HOOKS_SOURCE


def rendered_config(repo):
    return tomllib.loads((repo / SYSTEM_CONFIG_SOURCE).read_text())


def test_should_render_the_codex_config_with_the_home_folder_in_each_mcp_command(home, repo, run_install):
    result = run_install()

    assert result.returncode == 0, result.stderr
    servers = rendered_config(repo)["mcp_servers"]
    assert servers["notes"]["command"] == f"{home}/bin/notes-server"
    assert servers["search"]["command"] == "node"
    assert servers["linear"] == {"url": "https://mcp.linear.app/mcp"}
    assert rendered_config(repo)["profile"]["note"] == "$HOME stays in non-MCP tables"


def test_should_leave_no_home_variable_in_the_mcp_commands_and_arguments_of_the_rendered_copy(
    home, repo, run_install
):
    result = run_install()

    assert result.returncode == 0, result.stderr
    servers = rendered_config(repo)["mcp_servers"]
    assert servers["notes"]["args"] == ["--root", f"{home}/notes", "--cache", f"{home}/.cache/notes"]
    assert servers["search"]["args"] == [f"{home}/search/index.js"]
    for server in servers.values():
        assert "$HOME" not in server.get("command", "")
        assert all("$HOME" not in argument for argument in server.get("args", []))


def test_should_point_the_system_config_link_at_the_rendered_copy_not_the_template(
    home, repo, etc, run_install
):
    result = run_install()

    assert result.returncode == 0, result.stderr
    link = etc / "codex" / "config.toml"
    assert link.readlink() == repo / SYSTEM_CONFIG_SOURCE
    assert f"{home}/bin/notes-server" in link.read_text()


def test_should_link_hooks_json_beside_config_toml_straight_to_the_harness_hooks_file(
    home, repo, etc, run_install
):
    (etc / "codex").mkdir(parents=True)
    (etc / "codex" / "config.toml").symlink_to(repo / SYSTEM_CONFIG_SOURCE)
    (etc / "codex" / "hooks.json").symlink_to(repo / "stale-hooks.json")

    result = run_install()

    assert result.returncode == 0, result.stderr
    hooks_link = etc / "codex" / "hooks.json"
    assert hooks_link.readlink() == repo / SYSTEM_HOOKS_SOURCE


def test_should_never_write_the_codex_user_config_or_add_files_beyond_the_named_links(
    home, repo, run_install
):
    codex_folder = home / ".codex"
    codex_folder.mkdir()
    user_config = codex_folder / "config.toml"
    user_config.write_bytes(b'[projects."/work/repo"]\ntrust_level = "trusted"\nmodel = "gpt-x"\n')
    before_bytes = user_config.read_bytes()
    before_mtime = user_config.stat().st_mtime_ns

    first = run_install()
    second = run_install()

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert user_config.read_bytes() == before_bytes
    assert user_config.stat().st_mtime_ns == before_mtime
    assert not user_config.is_symlink()
    assert sorted(p.name for p in codex_folder.iterdir()) == ["AGENTS.md", "agents", "config.toml"]


def test_should_exit_non_zero_naming_the_check_and_its_summary_when_config_load_fails_while_unrelated_checks_warn(
    codex_reply, run_install
):
    reply = doctor_reply(
        doctor_check("config.load", "fail", "invalid key in /etc/codex/hooks.json"),
        doctor_check("mcp.config", "ok"),
        doctor_check("security.endpoint", "warning", "endpoint is plain http"),
        overall="fail",
    )
    codex_reply(reply, exit_code=1)

    result = run_install()

    assert result.returncode != 0
    assert "config.load" in result.stderr
    assert "invalid key in /etc/codex/hooks.json" in result.stderr


def test_should_exit_non_zero_naming_the_check_when_mcp_config_fails(
    codex_reply, run_install
):
    reply = doctor_reply(
        doctor_check("config.load", "ok"),
        doctor_check("mcp.config", "fail", "server notes needs a command"),
        overall="fail",
    )
    codex_reply(reply, exit_code=1)

    result = run_install()

    assert result.returncode != 0
    assert "mcp.config" in result.stderr
    assert "server notes needs a command" in result.stderr


def test_should_pass_when_only_checks_unrelated_to_config_warn_and_the_overall_status_is_warning(
    codex_reply, run_install
):
    reply = doctor_reply(
        doctor_check("config.load", "ok"),
        doctor_check("mcp.config", "ok"),
        doctor_check("security.endpoint", "warning", "endpoint is plain http"),
        doctor_check("state.rollout_db_parity", "warning", "rollout db is behind"),
        overall="warning",
    )
    codex_reply(reply, exit_code=0)

    result = run_install()

    assert result.returncode == 0, result.stderr


def test_should_pass_when_an_unrelated_check_fails_and_both_config_checks_are_ok(
    codex_reply, run_install
):
    reply = doctor_reply(
        doctor_check("config.load", "ok"),
        doctor_check("mcp.config", "ok"),
        doctor_check("auth.credentials", "fail", "no login stored"),
        overall="fail",
    )
    codex_reply(reply, exit_code=1)

    result = run_install()

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("reply", "absent_check", "present_check"),
    [
        (doctor_reply(doctor_check("mcp.config", "ok")), "config.load", "mcp.config"),
        (doctor_reply(doctor_check("config.load", "ok")), "mcp.config", "config.load"),
    ],
)
def test_should_exit_non_zero_naming_a_config_check_the_doctor_reply_leaves_out(
    codex_reply, run_install, reply, absent_check, present_check
):
    codex_reply(reply)

    result = run_install()

    assert result.returncode != 0
    assert f"{absent_check}: missing from codex doctor --json" in result.stderr
    assert present_check not in result.stderr


@pytest.mark.parametrize("stdout", ["not json", '{"status": "ok"}'])
def test_should_exit_non_zero_when_codex_doctor_gives_no_usable_reply(
    codex_reply, run_install, stdout
):
    codex_reply(stdout)

    result = run_install()

    assert result.returncode != 0
    assert "codex doctor gave no usable reply" in result.stderr


def test_should_not_call_a_doctor_that_gave_no_usable_reply_a_rejection(
    home, repo, etc, codex_reply, run_install
):
    codex_reply("not json")

    result = run_install()

    assert "rejected" not in result.stderr


def test_should_prefix_each_failing_check_with_codex_doctor_rejected(
    home, repo, etc, codex_reply, run_install
):
    reply = doctor_reply(
        doctor_check("config.load", "fail", "invalid key in /etc/codex/hooks.json"),
        doctor_check("mcp.config", "ok"),
        overall="fail",
    )
    codex_reply(reply, exit_code=1)

    result = run_install()

    assert (
        "codex doctor rejected config.load: invalid key in /etc/codex/hooks.json"
        in result.stderr.splitlines()
    )


@pytest.mark.parametrize("name", ["config.toml", "hooks.json"])
def test_should_back_up_a_regular_system_file_before_linking_over_it(
    home, repo, etc, run_install, name
):
    (etc / "codex").mkdir(parents=True)
    system_file = etc / "codex" / name
    system_file.write_text("admin-managed settings\n")

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert system_file.is_symlink()
    (backup,) = (etc / "codex").glob(f"{name}.bak-*")
    assert backup.read_text() == "admin-managed settings\n"
    assert f"backed up {system_file} to {backup}" in result.stdout.splitlines()
