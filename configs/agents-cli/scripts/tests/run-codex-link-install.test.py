import importlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).resolve().parent.parent / "run-codex-link-install.py"


def test_help_describes_what_the_script_does():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True
    )

    assert result.returncode == 0
    assert "Link the harness into the Codex user-side paths" in result.stdout

HARNESS = Path("configs/agents-cli")
INSTRUCTIONS_SOURCE = HARNESS / "AGENTS.md"
AGENTS_SOURCE = HARNESS / ".generated" / "codex-agents"
SKILLS_SOURCE = HARNESS / "skills"
RESOURCES = ("formats", "internal-skills")
RESOURCE_LINKS = [Path(folder) / name for folder in (".agents", ".codex") for name in RESOURCES]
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
    for name in RESOURCES:
        (root / HARNESS / name).mkdir()
    (root / CONFIG_TEMPLATE).parent.mkdir(parents=True)
    (root / CONFIG_TEMPLATE).write_text(CONFIG_TEMPLATE_TEXT)
    (root / SYSTEM_HOOKS_SOURCE).write_text("{}\n")
    return root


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


@pytest.fixture(scope="module")
def fake_bin(tmp_path_factory):
    folder = tmp_path_factory.mktemp("fake-bin")
    sudo = folder / "fake-sudo"
    sudo.write_text('#!/bin/sh\necho "$*" >> "$SUDO_LOG"\nexec "$@"\n')
    sudo.chmod(0o755)
    codex = folder / "codex"
    codex.write_text('#!/bin/sh\nprintf "%s\\n" "$DOCTOR_REPLY"\nexit "$DOCTOR_STATUS"\n')
    codex.chmod(0o755)
    return folder


@pytest.fixture
def codex_reply(monkeypatch):
    def set_reply(reply, exit_code=0):
        monkeypatch.setenv("DOCTOR_REPLY", reply)
        monkeypatch.setenv("DOCTOR_STATUS", str(exit_code))

    set_reply(DOCTOR_OK)
    return set_reply


@pytest.fixture
def fake_sudo(fake_bin, sudo_log, monkeypatch):
    monkeypatch.setenv("PATH", str(fake_bin), prepend=os.pathsep)
    monkeypatch.setenv("SUDO_LOG", str(sudo_log))
    return fake_bin / "fake-sudo"


@pytest.fixture
def run_install(home, repo, etc, fake_sudo, codex_reply):
    def run(*, separate_process=False, check_claude=False):
        args = [
            "--home", str(home), "--repo", str(repo),
            "--etc", str(etc), "--sudo", str(fake_sudo),
        ]
        if check_claude:
            args.append("--check-claude-resources")
        if not separate_process:
            return run_python_cli(SCRIPT, *args)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
        )

    return run


def link_state(home):
    paths = [
        home / ".codex" / "AGENTS.md",
        home / ".codex" / "agents",
        home / ".agents" / "skills",
    ]
    return {str(p): (p.is_symlink(), p.readlink() if p.is_symlink() else None) for p in paths}


def test_codex_links_formats_and_internal_helpers_beside_skills_and_instructions_and_preserves_local_skills(
    home, repo, run_install,
):
    local = home / ".codex/skills/local/SKILL.md"
    local.parent.mkdir(parents=True)
    local.write_text("personal")
    before = local.stat().st_mtime_ns

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert local.read_text() == "personal"
    assert local.stat().st_mtime_ns == before
    assert (home / ".agents/skills").resolve() == repo / SKILLS_SOURCE
    assert (home / ".codex/AGENTS.md").resolve() == repo / INSTRUCTIONS_SOURCE
    for path in RESOURCE_LINKS:
        assert (home / path).is_symlink()
        assert (home / path).resolve(strict=True) == repo / HARNESS / path.name


def resource_snapshot(home):
    return {
        path: ((home / path).resolve(), (home / path).lstat().st_ctime_ns)
        if (home / path).is_symlink() else None
        for path in RESOURCE_LINKS
    }


def test_reinstall_keeps_each_existing_codex_resource_link(home, repo, run_install):
    first = run_install()
    before = resource_snapshot(home)

    second = run_install()
    after = resource_snapshot(home)

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    expected = {path: repo / HARNESS / path.name for path in RESOURCE_LINKS}
    assert {path: link[0] if link else None for path, link in before.items()} == expected
    assert after == before


@pytest.fixture(params=[".agents", ".codex", ".claude"])
def client_parent(home, request):
    return home / request.param


@pytest.mark.parametrize("kind", ["file", "dangling-link"])
def test_installation_rejects_an_unusable_client_parent_before_writes(
    client_parent, repo, kind, run_install, sudo_log,
):
    home = client_parent.parent
    if kind == "file":
        client_parent.write_text("personal")
    else:
        client_parent.symlink_to(home / "missing")

    result = run_install(check_claude=True, separate_process=True)

    assert result.returncode != 0, result
    assert str(client_parent) in result.stderr
    assert list(home.iterdir()) == [client_parent]
    assert not (repo / SYSTEM_CONFIG_SOURCE).exists()
    assert not sudo_log.exists()
    if kind == "file":
        assert client_parent.read_text() == "personal"
    else:
        assert client_parent.readlink() == home / "missing"


@pytest.mark.parametrize("kind", ["missing", "directory-link"])
def test_installation_accepts_missing_client_parents_and_links_to_directories(
    home, repo, client_parent, kind, run_install,
):
    target = home / "settings"
    if kind == "directory-link":
        target.mkdir()
        client_parent.symlink_to(target)

    result = run_install(check_claude=True)

    assert result.returncode == 0, result.stderr
    if kind == "directory-link":
        assert client_parent.readlink() == target
    for path in RESOURCE_LINKS:
        assert (home / path).resolve(strict=True) == repo / HARNESS / path.name


@pytest.mark.parametrize("missing", RESOURCES)
def test_missing_resource_source_stops_codex_before_user_and_system_links(
    home, repo, missing, run_install, sudo_log,
):
    source = repo / HARNESS / missing
    source.rmdir()

    result = run_install()

    assert result.returncode != 0
    assert str(source) in result.stderr
    assert list(home.iterdir()) == []
    assert not sudo_log.exists()


@pytest.mark.parametrize("destination", RESOURCE_LINKS)
@pytest.mark.parametrize("kind", ["directory", "wrong-link"])
def test_codex_refuses_unmanaged_resources_before_installing_other_links(
    home, destination, kind, run_install, sudo_log,
):
    path = home / destination
    path.parent.mkdir()
    if kind == "directory":
        path.mkdir()
        (path / "mine").write_text("personal")
    else:
        path.symlink_to(home / "wrong")
    before = path.lstat().st_ctime_ns

    result = run_install()

    assert result.returncode != 0
    assert str(path) in result.stderr
    assert path.lstat().st_ctime_ns == before
    if kind == "directory":
        assert (path / "mine").read_text() == "personal"
    else:
        assert path.readlink() == home / "wrong"
    assert list(home.iterdir()) == [path.parent]
    assert list(path.parent.iterdir()) == [path]
    assert not sudo_log.exists()


@pytest.mark.parametrize("destination", RESOURCE_LINKS)
def test_codex_rejects_a_broken_link_that_normalizes_to_the_source_before_any_writes(
    home, repo, destination, run_install, sudo_log,
):
    path = home / destination
    path.parent.mkdir()
    target = repo / HARNESS / "missing" / ".." / destination.name
    path.symlink_to(target)
    before = path.lstat().st_ctime_ns
    assert not path.exists()

    result = run_install()

    assert result.returncode != 0, result
    assert str(path) in result.stderr
    assert path.readlink() == target
    assert path.lstat().st_ctime_ns == before
    assert list(home.iterdir()) == [path.parent]
    assert list(path.parent.iterdir()) == [path]
    assert not (repo / SYSTEM_CONFIG_SOURCE).exists()
    assert not sudo_log.exists()


def test_should_link_the_codex_instructions_agents_and_skills_to_the_harness_folder(home, repo, run_install):
    result = run_install(separate_process=True)

    assert result.returncode == 0, result.stderr
    assert (home / ".codex" / "AGENTS.md").readlink() == repo / INSTRUCTIONS_SOURCE
    assert (home / ".codex" / "agents").readlink() == repo / AGENTS_SOURCE
    assert (home / ".agents" / "skills").readlink() == repo / SKILLS_SOURCE
    assert (home / ".codex" / "AGENTS.md").read_text() == "# Shared instructions\n"


def test_should_change_nothing_on_a_second_run(home, repo, run_install):
    run_install()
    before = link_state(home)
    mtimes = {p: Path(p).lstat().st_mtime_ns for p in before}

    result = run_install()

    assert result.returncode == 0, result.stderr
    assert link_state(home) == before
    assert {p: Path(p).lstat().st_mtime_ns for p in before} == mtimes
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
    assert (agents_folder / "skills").readlink() == repo / SKILLS_SOURCE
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
    assert sorted(p.name for p in codex_folder.iterdir()) == [
        "AGENTS.md", "agents", "config.toml", "formats", "internal-skills",
    ]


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
