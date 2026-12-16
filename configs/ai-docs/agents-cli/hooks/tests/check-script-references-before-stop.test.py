import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GATE = HOOKS_DIR / "check-script-references-before-stop.py"
CHECKER = HOOKS_DIR / "check-rename-references.py"
SHIM = HOOKS_DIR / "check-script-references-before-stop.sh"
LEGACY_ALIAS = HOOKS_DIR / "claude-rename-guard-stop-hook.sh"
BLOCKED = 2


@pytest.fixture
def gate(tmp_path):
    home = tmp_path / "home"
    home.mkdir()

    def run(stop_hook_active=False, args=(), argv=None):
        stdin = json.dumps({"session_id": "sess-rg-0193", "stop_hook_active": stop_hook_active})
        return subprocess.run(
            [*(argv or [sys.executable, str(GATE)]), *args],
            input=stdin, capture_output=True, text=True, timeout=60,
            cwd=str(tmp_path),
            env=with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"}),
        )

    return run


@pytest.fixture
def dangling_settings(tmp_path):
    repo = tmp_path / "fail-repo"
    repo.mkdir()
    settings = repo / "settings.json"
    settings.write_text(json.dumps({"hooks": {}, "note": f"{repo}/hooks/renamed-away.sh"}), encoding="utf-8")
    return ["--repo", str(repo), "--settings", str(settings)]


def no_settings_args(tmp_path, repo):
    return ["--repo", str(repo), "--settings", str(tmp_path / "no-settings.json")]


def isolated_gate(tmp_path, checker_source=None, entry=GATE):
    hooks = tmp_path / "isolated-hooks"
    hooks.mkdir(exist_ok=True)
    shutil.copy(GATE, hooks / GATE.name)
    shutil.copytree(HOOKS_DIR / "lib", hooks / "lib", dirs_exist_ok=True)
    if entry != GATE:
        shutil.copy(entry, hooks / entry.name)
    if checker_source is not None:
        (hooks / CHECKER.name).write_text(checker_source, encoding="utf-8")
    return hooks / entry.name


def fake_checker(stdout, status):
    return f"import sys\nsys.stdout.write({stdout!r})\nsys.stderr.write('checker noise\\n')\nsys.exit({status})\n"


def reason_of(result):
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    return decision["reason"]


def assert_silent(result):
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


class TestDanglingReferenceBlock:
    def test_blocks_naming_the_dangling_path_the_real_checker_found(self, gate, dangling_settings):
        reason = reason_of(gate(args=dangling_settings))

        assert reason.startswith("check-rename-references.py found a dangling script reference -- FAIL:")
        assert "renamed-away.sh" in reason
        assert reason.endswith(". Fix the reference, then confirm with: check-rename-references.py (exit 0 = clean).")

    def test_joins_every_fail_line_and_drops_the_warn_lines_between_them(self, gate, tmp_path):
        checker_out = "FAIL: settings.json -> /a/gone.sh\nWARN: README.md -> b.sh\nFAIL: install.sh -> /c/gone.sh\n"
        isolated = isolated_gate(tmp_path, fake_checker(checker_out, 1))

        reason = reason_of(gate(argv=[sys.executable, str(isolated)]))

        assert reason == (
            "check-rename-references.py found a dangling script reference -- "
            "FAIL: settings.json -> /a/gone.sh\nFAIL: install.sh -> /c/gone.sh. "
            "Fix the reference, then confirm with: check-rename-references.py (exit 0 = clean)."
        )

    def test_prints_the_block_as_indented_json_with_the_checker_stderr_dropped(self, gate, tmp_path):
        isolated = isolated_gate(tmp_path, fake_checker("FAIL: settings.json -> /a/gone.sh\n", 1))

        result = gate(argv=[sys.executable, str(isolated)])

        assert result.returncode == 0
        assert result.stdout.startswith('{\n  "decision": "block",\n  "reason": "check-rename-references.py')
        assert result.stdout.endswith('"\n}\n')
        assert "checker noise" not in result.stderr


class TestStopsThatAreAllowed:
    def test_stays_silent_when_the_repo_has_no_dangling_reference(self, gate, tmp_path):
        repo = tmp_path / "clean-repo"
        (repo / "hooks").mkdir(parents=True)
        (repo / "hooks" / "foo.sh").write_text("#!/usr/bin/env bash\necho one\n", encoding="utf-8")
        (repo / "README.md").write_text("See hooks/foo.sh for details.\n", encoding="utf-8")

        assert_silent(gate(args=no_settings_args(tmp_path, repo)))

    def test_stays_silent_when_only_a_markdown_warn_finding_exists(self, gate, tmp_path):
        repo = tmp_path / "warn-only-repo"
        repo.mkdir()
        (repo / "README.md").write_text("Prose example: run `example-script.sh` to see how it works.\n",
                                        encoding="utf-8")

        assert_silent(gate(args=no_settings_args(tmp_path, repo)))

    def test_stays_silent_on_a_stop_its_own_block_caused(self, gate, dangling_settings):
        assert_silent(gate(stop_hook_active=True, args=dangling_settings))

    def test_fails_open_when_the_checker_is_missing_beside_the_gate(self, gate, tmp_path, dangling_settings):
        isolated = isolated_gate(tmp_path)

        assert_silent(gate(args=dangling_settings, argv=[sys.executable, str(isolated)]))

    @pytest.mark.parametrize("status", [2, 3], ids=["checker usage error", "checker crash"])
    def test_fails_open_when_the_checker_exits_with_neither_clean_nor_findings(self, gate, tmp_path, status):
        isolated = isolated_gate(tmp_path, fake_checker("FAIL: settings.json -> /a/gone.sh\n", status))

        assert_silent(gate(argv=[sys.executable, str(isolated)]))

    def test_stays_silent_when_the_checker_reports_findings_with_no_fail_line(self, gate, tmp_path):
        isolated = isolated_gate(tmp_path, fake_checker("WARN: README.md -> b.sh\n", 1))

        assert_silent(gate(argv=[sys.executable, str(isolated)]))

    @pytest.mark.parametrize("stdin", ["{not json at all", ""], ids=["malformed", "empty"])
    def test_still_runs_the_check_when_stdin_is_no_json_object(self, tmp_path, stdin):
        isolated = isolated_gate(tmp_path, fake_checker("FAIL: settings.json -> /a/gone.sh\n", 1))

        result = subprocess.run([sys.executable, str(isolated)], input=stdin, capture_output=True, text=True,
                                timeout=30, env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)})

        assert "gone.sh" in reason_of(result)


class TestCheckerWorkload:
    def test_runs_the_checker_exactly_once_per_stop_forwarding_the_gate_arguments(self, gate, tmp_path):
        invocations = tmp_path / "checker-invocations.txt"
        counting_checker = (
            "import sys\n"
            f"with open({str(invocations)!r}, 'a') as log:\n"
            "    log.write(' '.join(sys.argv[1:]) + '\\n')\n"
        )
        isolated = isolated_gate(tmp_path, counting_checker)

        assert_silent(gate(args=["--repo", "/fixture/repo"], argv=[sys.executable, str(isolated)]))
        assert invocations.read_text(encoding="utf-8") == "--repo /fixture/repo\n"


class TestLegacyShellRegistrations:
    @pytest.mark.parametrize("entry", [SHIM, LEGACY_ALIAS], ids=["shim", "alias"])
    def test_blocks_a_dangling_reference_through_a_legacy_name(self, gate, dangling_settings, entry):
        assert "renamed-away.sh" in reason_of(gate(args=dangling_settings, argv=["bash", str(entry)]))

    # Claude Code blocks only on exit 2, so a gate crash
    # (python exits 1) must still block the stop.
    def test_blocks_the_stop_when_the_python_gate_crashes(self, gate, tmp_path):
        shim = tmp_path / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / GATE.name).write_text("raise RuntimeError('rename gate broke')\n", encoding="utf-8")

        result = gate(argv=["bash", str(shim)])

        assert result.returncode == BLOCKED
        assert "rename gate broke" in result.stderr
