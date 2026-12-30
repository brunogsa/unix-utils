import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest


CHECKER = Path(__file__).resolve().parents[1] / "check-skill-boundaries.py"


@pytest.fixture(scope="module")
def checker():
    spec = importlib.util.spec_from_file_location("check-skill-boundaries", CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def scan(checker, monkeypatch):
    def run(tree, *options):
        monkeypatch.setattr(sys, "argv", [str(CHECKER), str(tree), *options])
        return checker.main()

    return run


@pytest.fixture
def skills(tmp_path):
    for name in ("alpha", "beta"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "SKILL.md").write_text(f"# {name}\n")
    return tmp_path


@pytest.mark.parametrize(("filename", "content"), [
    ("SKILL.md", "[details](../alpha/references/nested/../policy.md)"),
    ("source.py", "run('~/.claude/skills/alpha/scripts/check.py')"),
    ("config.json", '{"include": ["../alpha/scripts"]}'),
    ("SKILL.md", "Open [alpha](../alpha/SKILL.md#act)."),
    ("SKILL.md", "Call [alpha](../alpha/SKILL.md) and run step 4."),
    ("SKILL.md", "Follow alpha's step 4."),
    ("SKILL.md", "Read alpha's `references/rules.md`."),
    ("source.py", "script = skills / 'alpha' / 'scripts' / 'check.py'"),
    ("source.py", "from alpha.scripts import helper"),
    ("test_call.sh", "bash ../alpha/scripts/validate.sh"),
    ("tests/fixture.sh", "source ../../alpha/scripts/shared.sh"),
])
def test_private_access_names_its_caller_and_provider(skills, filename, content, scan, capsys):
    source = skills / "beta" / filename
    source.parent.mkdir(exist_ok=True)
    source.write_text(content)
    assert scan(skills) == 1
    assert f"beta/{filename}:1: private dependency: alpha" in capsys.readouterr().out


def test_owner_public_calls_and_a_quoted_fixture(skills, scan):
    (skills / "beta" / "SKILL.md").write_text(
        "Invoke [alpha](../alpha/SKILL.md). Read [notes](references/notes.md).\n"
        "See [upstream](https://example.org/alpha/scripts/doc.md).\n")
    (skills / "beta" / "tests").mkdir()
    (skills / "beta" / "tests" / "bad.md").write_text(
        "A test fixture containing ../alpha/scripts/check.py\n")
    assert scan(skills) == 0


@pytest.mark.parametrize("public_root", ["missing", "skills", "agents"])
def test_internal_helpers_cannot_replace_a_missing_or_empty_public_skill_inventory(tmp_path, public_root):
    helper = tmp_path / "internal-skills/inspect/SKILL.md"
    helper.parent.mkdir(parents=True)
    helper.write_text("# Inspect\n")
    (tmp_path / "skills").mkdir()
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents/reviewer.md").write_text("# Reviewer\n")

    result = subprocess.run(
        [sys.executable, str(CHECKER), str(tmp_path / public_root)], text=True, capture_output=True,
    )

    assert result.returncode == 2, result
    assert str(tmp_path / public_root) in result.stderr


def test_a_public_skill_cannot_use_the_private_resources_of_a_namesake_internal_helper(tmp_path):
    public = tmp_path / "skills/read"
    internal = tmp_path / "internal-skills/read"
    public.mkdir(parents=True)
    (internal / "references").mkdir(parents=True)
    (internal / "SKILL.md").write_text("# Read")
    (internal / "references/private.md").write_text("Private notes")
    (public / "SKILL.md").write_text("[Notes](../../internal-skills/read/references/private.md)")

    result = subprocess.run(
        [sys.executable, str(CHECKER), str(tmp_path / "skills")], text=True, capture_output=True,
    )

    assert result.returncode != 0, result
    assert "read" in result.stderr + result.stdout


def test_empty_skill_tree_is_an_error(tmp_path):
    result = subprocess.run(
        [sys.executable, str(CHECKER), str(tmp_path)], text=True, capture_output=True,
    )
    assert result.returncode == 2
    assert "no skill entry points" in result.stderr


def test_path_filter_becomes_a_dependency_when_used_to_open_a_file(skills, scan):
    script = skills / "beta" / "files.py"
    content = "VENDOR = 'alpha/scripts/'\nexcluded = VENDOR in path\n"
    script.write_text(content)
    assert scan(skills) == 0
    script.write_text(content + "open(VENDOR + 'runner.py')\n")
    assert scan(skills) == 1


def test_path_filter_does_not_hide_a_later_dependency(skills, scan, capsys):
    (skills / "beta" / "files.py").write_text(
        "VENDOR = 'alpha/scripts/'\n"
        "excluded = VENDOR in path\n"
        "open('../alpha/scripts/runner.py')\n"
    )

    assert scan(skills) == 1
    assert capsys.readouterr().out.splitlines() == [
        "beta/files.py:3: private dependency: alpha",
        "1 private dependencies across 2 skills",
    ]

    assert scan(skills, "--show-data") == 1
    assert capsys.readouterr().out.splitlines() == [
        "beta/files.py:1: path filter: alpha",
        "beta/files.py:3: private dependency: alpha",
        "1 private dependencies across 2 skills",
    ]


def test_new_command_without_filename_extension_is_scanned(skills, scan):
    command = skills / "beta" / "run"
    command.write_text("#!/bin/sh\nexec ../alpha/scripts/validate.sh\n")
    command.chmod(0o755)
    assert scan(skills) == 1


@pytest.mark.parametrize(("filename", "mode", "header"), [
    ("inactive", 0o644, "#!/bin/sh\n"),
    ("payload.bin", 0o755, "#!/bin/sh\n"),
    ("plain-text", 0o755, ""),
], ids=["non-executable", "unknown-suffix", "missing-shebang"])
def test_command_like_files_without_a_supported_source_format_are_ignored(
    skills, scan, filename, mode, header,
):
    candidate = skills / "beta" / filename
    candidate.write_text(header + "exec ../alpha/scripts/validate.sh\n")
    candidate.chmod(mode)

    assert scan(skills) == 0


def test_fixture_destination_does_not_hide_real_source_dependency(skills, scan):
    tests = skills / "beta" / "tests"
    tests.mkdir()
    (tests / "copy_inputs.py").write_text(
        'copy("../alpha/scripts/real.py", tmp_path / "alpha/scripts/fake.py")\n')
    assert scan(skills) == 1


def test_show_data_labels_temporary_provider_without_counting_it(skills, scan, capsys):
    temporary_provider = skills / "gamma"
    temporary_provider.mkdir()
    (temporary_provider / "SKILL.md").write_text("# gamma\n")
    tests = skills / "beta" / "tests"
    tests.mkdir()
    (tests / "copy_inputs.py").write_text(
        'copy("../alpha/scripts/real.py", tmp_path / "gamma/scripts/fake.py")\n'
    )

    assert scan(skills, "--show-data") == 1
    assert capsys.readouterr().out.splitlines() == [
        "beta/tests/copy_inputs.py:1: private dependency: alpha",
        "beta/tests/copy_inputs.py:1: temporary test input: gamma",
        "1 private dependencies across 3 skills",
    ]
