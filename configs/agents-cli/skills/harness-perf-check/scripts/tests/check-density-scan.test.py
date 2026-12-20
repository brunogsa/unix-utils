"""check.py's density section, driven through a stub format
checker so each scan outcome is exercised on purpose."""

import importlib

from perf_check_support import new_fixture, run_check

write_shell_stub = importlib.import_module("shell_stub").write_shell_stub


def install_density_stub(home, body):
    """Replace the installed check-doc-format.py with a Bash
    stub that refuses anything but the `density` subcommand."""
    checker = home / ".claude" / "scripts" / "check-doc-format.py"
    checker.unlink()
    write_shell_stub(
        checker,
        f"#!/usr/bin/env bash\n[[ $1 == density ]] || exit 2\nshift\n{body}\n",
    )


def test_a_scan_that_dies_partway_fails_the_density_section(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, "# Principles\n")
    install_density_stub(
        fake_home,
        'printf "== a.md\\n3:300:40\\n"; echo "check-density.py: cannot read b.md" >&2; exit 2',
    )

    report = run_check(fixture, fake_home).stdout

    assert "FAIL density scan could not complete: check-density.py: cannot read b.md" in report
    assert "All budgets met" not in report


def test_a_scan_that_dies_before_finding_anything_still_fails(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, "# Principles\n")
    install_density_stub(fake_home, 'echo "check-density.py: not valid UTF-8: b.md" >&2; exit 2')

    report = run_check(fixture, fake_home).stdout

    assert "FAIL density scan could not complete: check-density.py: not valid UTF-8: b.md" in report
    assert "Total violations: 0 (OK)" not in report


def test_a_completed_scan_with_violations_reports_the_count_as_over_per_file(
    tmp_path, fake_home
):
    fixture = new_fixture(tmp_path, "# Principles\n")
    install_density_stub(fake_home, 'printf "== a.md\\n3:300:40\\n9:280:35\\n"; exit 1')

    report = run_check(fixture, fake_home).stdout

    assert "Total violations: 2 (OVER)" in report
    assert "- a.md: 2" in report
    assert "density scan could not complete" not in report


def test_an_installed_agent_file_is_scanned_alongside_claude_md(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, "# Principles\n")
    (fake_home / ".claude" / "agents" / "dense-agent.md").write_text(
        "# Dense agent\n", encoding="utf-8"
    )
    install_density_stub(
        fake_home, 'for f in "$@"; do printf "== %s\\n3:300:40\\n" "$f"; done; exit 1'
    )

    report = run_check(fixture, fake_home).stdout

    assert "agents/dense-agent.md: 1" in report
    assert "Total violations: 2 (OVER)" in report
