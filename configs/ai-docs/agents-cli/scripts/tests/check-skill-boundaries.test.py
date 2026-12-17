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
    def run(tree):
        monkeypatch.setattr(sys, "argv", [str(CHECKER), str(tree)])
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


def test_new_command_without_filename_extension_is_scanned(skills, scan):
    command = skills / "beta" / "run"
    command.write_text("#!/bin/sh\nexec ../alpha/scripts/validate.sh\n")
    command.chmod(0o755)
    assert scan(skills) == 1


def test_fixture_destination_does_not_hide_real_source_dependency(skills, scan):
    tests = skills / "beta" / "tests"
    tests.mkdir()
    (tests / "copy_inputs.py").write_text(
        'copy("../alpha/scripts/real.py", tmp_path / "alpha/scripts/fake.py")\n')
    assert scan(skills) == 1
