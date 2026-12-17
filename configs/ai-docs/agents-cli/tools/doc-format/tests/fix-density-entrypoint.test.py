import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def density_fixer():
    source = Path(__file__).resolve().parents[1] / "fix-density.py"
    spec = importlib.util.spec_from_file_location("fix-density", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_applies_distinct_caps_to_prose_and_bullets(density_fixer, tmp_path):
    first = "Alpha keeps five separate words."
    second = "Beta has two."
    line = f"{first} {second}"
    document = tmp_path / "caps.md"
    document.write_text(f"{line}\n\n- {line}\n", encoding="utf-8")

    exit_code = density_fixer.main([
        "--max-chars", "80", "--max-words", "20",
        "--bullet-chars", "40", "--bullet-words", "10",
        "--", str(document),
    ])

    assert exit_code == 0
    assert document.read_text(encoding="utf-8") == f"{line}\n\n- {first}\n  - {second}\n"


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ([], "usage: fix-density.py "),
        (["--unknown"], "fix-density.py: unknown opt: --unknown"),
    ],
)
def test_reports_invalid_invocations_on_stderr(density_fixer, arguments, message, capsys):
    assert density_fixer.main(arguments) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith(message)
