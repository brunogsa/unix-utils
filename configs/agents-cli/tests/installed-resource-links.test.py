import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


HARNESS = Path(__file__).resolve().parents[1]
INSTALLER = HARNESS.parents[1] / "install.sh"
CLIENTS = (".claude", ".agents")
SOURCES = ("formats", "internal-skills")
LINKS = tuple(Path(folder) / name for folder in (*CLIENTS, ".codex") for name in SOURCES)
PLAN = "formats/plan/FORMAT.md"
HELPER = "internal-skills/review-fix-diff/SKILL.md"


def link_steps():
    script = INSTALLER.read_text()
    invocation = script.rindex("\n", 0, script.index("/run-codex-link-install.py")) + 1
    after_codex = script.index("\nnpm ", invocation)
    claude = script.index("mkdir -p ~/.claude", after_codex)
    end = script.index("mkdir -p ~/.config/", claude)
    return script[invocation:after_codex] + "\n" + script[claude:end]


def executable(path, body):
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)


@pytest.fixture
def home(tmp_path):
    folder = tmp_path / "isolated home"
    folder.mkdir()
    return folder


@pytest.fixture
def source(home):
    match = re.search(r"~/([^/]+)/configs/agents-cli/", link_steps())
    assert match is not None, "Expected a checkout path under ~/<checkout>/configs/agents-cli/ in install.sh"
    checkout = match.group(1)
    root = home / checkout / "configs/agents-cli"
    for directory in ("scripts", "codex", "agents", ".generated/codex-agents", *SOURCES):
        (root / directory).mkdir(parents=True)
    for name in ("scripts/run-codex-link-install.py", "codex/config.toml", "codex/hooks.json", "AGENTS.md"):
        shutil.copyfile(HARNESS / name, root / name)
    for name in ("to-plan", "address-ai-comments", "bro"):
        target = root / "skills" / name
        target.mkdir(parents=True)
        shutil.copyfile(HARNESS / "skills" / name / "SKILL.md", target / "SKILL.md")
    for name in (PLAN, HELPER, "skills/review-fix-diff/SKILL.md"):
        if (HARNESS / name).is_file():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HARNESS / name, root / name)
    return root


@pytest.fixture
def install(tmp_path, home, source):
    tools = tmp_path / "tools"
    tools.mkdir()
    for command in ("ln", "mkdir", "rm"):
        (tools / command).symlink_to(shutil.which(command))
    executable(tools / "python3", 'exec "$PYTHON" "$@" --etc "$HOME/etc" --sudo "$HOME/sudo"')
    executable(home / "sudo", """
for arg do
    case "$arg" in
        "$HOME"/*) ;;
        /*) exit 2 ;;
    esac
done
exec "$@"
""")
    executable(tools / "codex", """
printf '%s\\n' '{"checks":{"config.load":{"status":"ok"},"mcp.config":{"status":"ok"}}}'
""")

    def run():
        return subprocess.run(
            ["/bin/bash", "-c", link_steps()],
            cwd=tmp_path, capture_output=True, text=True,
            env={"HOME": str(home), "PATH": str(tools), "PYTHON": sys.executable},
        )

    return run


def state(home):
    return {
        path: (path.lstat().st_ctime_ns, path.readlink() if path.is_symlink() else None)
        for path in home.rglob("*") if path.relative_to(home).parts[0].startswith(".")
    }


def resource_snapshot(home):
    return {
        path: (path.resolve(), path.lstat().st_ctime_ns) if path.is_symlink() else None
        for path in (home / destination for destination in LINKS)
    }


@pytest.mark.parametrize("upgrade", [False, True], ids=["fresh", "upgrade"])
def test_install_all_six_links_and_leave_them_unchanged_on_repeat(home, source, install, upgrade):
    if upgrade:
        for client in CLIENTS:
            folder = home / client
            folder.mkdir()
            (folder / "skills").symlink_to(source / "skills")
        (home / ".codex").mkdir()
        (home / ".codex/AGENTS.md").symlink_to(source / "AGENTS.md")

    first = install()
    before = resource_snapshot(home)
    second = install()
    after = resource_snapshot(home)

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    expected = {home / path: source / path.name for path in LINKS}
    assert {path: link[0] if link else None for path, link in before.items()} == expected
    assert after == before


@pytest.mark.parametrize("client", CLIENTS)
@pytest.mark.parametrize("caller_and_target", [("to-plan", PLAN), ("address-ai-comments", HELPER)])
def test_installed_callers_read_the_same_resource_through_physical_and_normalized_paths(
    home, source, install, client, caller_and_target,
):
    caller, target = caller_and_target
    result = install()
    assert result.returncode == 0, result.stderr
    entry = home / client / "skills" / caller / "SKILL.md"
    assert not entry.is_relative_to(source)
    links = re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", entry.read_text())
    matches = [link for link in links if link.endswith("/" + target)]
    assert matches, links
    for link in matches:
        physical = entry.parent / link
        normalized = Path(os.path.normpath(physical))
        assert normalized == home / client / target
        assert physical.is_file(), physical
        assert normalized.is_file(), normalized
        assert physical.resolve(strict=True) == normalized.resolve(strict=True) == source / target
        assert physical.read_bytes() == normalized.read_bytes() == (source / target).read_bytes()


@pytest.mark.parametrize("client", CLIENTS)
def test_formats_and_internal_skills_stay_outside_both_skill_catalogs(home, source, client, install):
    result = install()

    assert result.returncode == 0, result.stderr
    catalog = home / client / "skills"
    assert catalog.resolve(strict=True) == source / "skills"
    assert {file.parent.name for file in catalog.rglob("SKILL.md")} == {"to-plan", "address-ai-comments", "bro"}
    assert "disable-model-invocation: true" in (catalog / "bro/SKILL.md").read_text().split("---")[1]
    assert (home / client / HELPER).is_file()
    assert (home / client / PLAN).is_file()
    assert not (home / ".codex/skills").exists()


@pytest.mark.parametrize("missing", SOURCES)
def test_missing_resource_directory_stops_both_clients_before_linking(home, source, install, missing):
    shutil.rmtree(source / missing)
    before = state(home)

    result = install()

    assert result.returncode != 0, result
    assert missing in result.stderr
    assert state(home) == before


def test_codex_preflight_failure_exits_before_changing_claude_files(home, install):
    personal = home / ".claude/skills/local/SKILL.md"
    personal.parent.mkdir(parents=True)
    personal.write_text("local")
    conflict = home / ".codex/internal-skills"
    conflict.parent.mkdir()
    conflict.write_text("unmanaged")
    before = state(home)

    result = install()

    assert result.returncode != 0, result
    assert str(conflict) in result.stderr
    assert state(home) == before
    assert personal.read_text() == "local"
    assert conflict.read_text() == "unmanaged"


def test_install_preserves_usable_relative_links_to_the_same_resource_directories(home, source, install):
    for location in LINKS:
        destination = home / location
        destination.parent.mkdir(exist_ok=True)
        destination.symlink_to(os.path.relpath(source / location.name, destination.parent))
    before = resource_snapshot(home)

    result = install()

    assert result.returncode == 0, result
    assert resource_snapshot(home) == before
    for location in LINKS:
        assert (home / location).samefile(source / location.name)


@pytest.mark.parametrize("location", LINKS)
def test_broken_links_that_normalize_to_a_resource_stop_the_install_before_either_client_changes(
    home, source, install, location,
):
    conflict = home / location
    conflict.parent.mkdir()
    conflict.symlink_to(source / "missing" / ".." / location.name)
    assert not conflict.exists()
    before = state(home)

    result = install()

    assert result.returncode != 0, result
    assert str(conflict) in result.stderr
    assert state(home) == before
    assert not (home / "etc").exists()
    assert not (source / ".generated/codex-config/config.toml").exists()


@pytest.mark.parametrize("location", LINKS)
@pytest.mark.parametrize("kind", ["file", "directory", "wrong-link"])
def test_preserve_unmanaged_files_directories_and_wrong_links_at_every_destination(home, install, location, kind):
    conflict = home / location
    conflict.parent.mkdir()
    if kind == "directory":
        conflict.mkdir()
        (conflict / "mine").write_text("local")
    elif kind == "file":
        conflict.write_text("local")
    else:
        conflict.symlink_to(home / "another-installation")
    before = state(home)

    result = install()

    assert result.returncode != 0, result
    assert str(conflict) in result.stderr
    assert state(home) == before
    if kind != "wrong-link":
        personal = conflict / "mine" if kind == "directory" else conflict
        assert personal.read_text() == "local"


def test_rehearse_manual_rollback_of_only_owned_links_still_pointing_to_installed_targets(home, source, install):
    existing = home / ".agents/formats"
    existing.parent.mkdir()
    existing.symlink_to(source / "formats")
    before = state(home)
    result = install()
    links = resource_snapshot(home)
    redirected = home / ".codex/internal-skills"
    redirected.unlink(missing_ok=True)
    redirected.symlink_to(home / "custom")
    personal = home / ".claude/formats"
    personal.unlink(missing_ok=True)
    personal.write_text("mine")

    owned = {path for path, link in links.items() if path not in before and link}
    removed = set()
    for path in owned:
        if path.is_symlink() and path.resolve() == source / path.name:
            path.unlink()
            removed.add(path)

    assert result.returncode == 0, result.stderr
    assert owned == {home / path for path in LINKS} - {existing}
    assert removed == {
        home / ".claude/internal-skills", home / ".agents/internal-skills", home / ".codex/formats",
    }
    assert existing.readlink() == source / "formats"
    assert existing.lstat().st_ctime_ns == before[existing][0]
    assert redirected.readlink() == home / "custom"
    assert personal.read_text() == "mine"
    assert {home / path for path in LINKS if os.path.lexists(home / path)} == {existing, redirected, personal}
