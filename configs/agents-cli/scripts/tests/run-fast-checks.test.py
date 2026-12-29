import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from quality_metrics.size import FILE_LINES_LIMIT

CLI = SCRIPTS / "run-fast-checks.py"
VALID = "total = 3\n"
INVALID = "total = (\n"
CHECKS = {"python", "ruff", "bash", "size", "density", "bullet-structure"}


def git(repo, *args, check=True):
    return subprocess.run(
        ["git", *args], cwd=repo, text=True, capture_output=True, check=check, timeout=10
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    repo = tmp_path / "order processing"
    repo.mkdir()
    git(repo, "init", "--template=")
    git(repo, "config", "user.name", "Ana Silva")
    git(repo, "config", "user.email", "ana@example.org")
    git(repo, "commit", "--allow-empty", "-m", "Start project")
    return repo


def stage(repo, name, contents):
    path = repo / name
    path.write_text(contents)
    git(repo, "add", "--", name)
    return path


def run_checks(repo, *args, expected):
    result = subprocess.run(
        ["python3", "-I", str(CLI), *args], cwd=repo, text=True, capture_output=True, timeout=10
    )
    assert result.returncode == expected, (result.stdout, result.stderr)
    return result.stdout


def receipt(output):
    assert output.strip().startswith("{"), output
    report = json.loads(output)
    assert report["elapsed_ms"] >= 0
    for name in ("tree", "base", "checkout", "policy", "tools"):
        assert report[name]
    for check in report["checks"].values():
        assert check["elapsed_ms"] >= 0
    return report


def test_native_hook_blocks_invalid_index_and_preserves_unstaged_fix(repo):
    run_checks(repo, "--install", expected=0)
    path = stage(repo, "orders.py", INVALID)
    path.write_text(VALID)
    commit = git(repo, "commit", "-m", "Calculate totals", check=False)
    assert commit.returncode == 1
    assert path.name in commit.stderr + commit.stdout
    assert git(repo, "show", ":orders.py").stdout == INVALID
    assert path.read_text() == VALID


def test_staged_checks_allow_failing_test_and_ignore_unstaged_syntax_error(repo):
    path = stage(repo, "test_total.py", "def test_total():\n    assert 3 == 4\n")
    path.write_text(INVALID)
    report = receipt(run_checks(repo, "--staged", expected=0))
    assert report["checks"]["python"]["status"] == "passed"
    assert report["tree"] == git(repo, "write-tree").stdout.strip()
    assert report["base"] == git(repo, "rev-parse", "HEAD").stdout.strip()
    git_dir = repo / git(repo, "rev-parse", "--git-dir").stdout.strip()
    assert json.loads((git_dir / "fast-checks.json").read_text()) == report


@pytest.mark.parametrize("external", [False, True], ids=["default", "external"])
def test_installer_protects_existing_hook_and_hooks_path(repo, external):
    hooks = repo / ".git" / "hooks"
    if external:
        hooks = repo.parent / "team-hooks"
        git(repo, "config", "core.hooksPath", str(hooks))
    hooks.mkdir(exist_ok=True)
    hook = hooks / "pre-commit"
    original = b"#!/bin/sh\nexit 1\n"
    hook.write_bytes(original)
    hook.chmod(0o755)
    run_checks(repo, "--install", expected=1)
    assert hook.read_bytes() == original
    assert os.access(hook, os.X_OK)
    if external:
        assert git(repo, "config", "core.hooksPath").stdout.strip() == str(hooks)
        assert not (repo / ".git/hooks/pre-commit").exists()


@pytest.mark.parametrize(
    "extra, expected, status", [("", 0, "passed"), (VALID, 1, "failed")],
    ids=["same-size", "growth"],
)
def test_existing_oversized_file_can_change_but_cannot_grow(repo, extra, expected, status):
    old = VALID * (FILE_LINES_LIMIT + 1)
    stage(repo, "orders.py", old)
    git(repo, "commit", "-m", "Import old orders")
    updated = old.replace("3", "4")
    stage(repo, "orders.py", updated + extra)
    report = receipt(run_checks(repo, "--staged", expected=expected))
    assert report["checks"]["size"]["status"] == status


def test_new_lint_and_markdown_violations_block_even_with_staged_ruff_ignore(repo):
    stage(repo, "ruff.toml", 'lint.ignore = ["F401"]\n')
    stage(repo, "orders.py", "import os\n")
    stage(repo, "delivery.md", "Delivery instructions. " * 40 + "\n")
    output = run_checks(repo, "--staged", expected=1)
    checks = receipt(output)["checks"]
    assert checks["ruff"]["status"] == checks["density"]["status"] == "failed"
    assert "orders.py" in output and "delivery.md" in output


@pytest.mark.parametrize("options", [(), ("--single-core",)], ids=["parallel", "single-core"])
def test_single_core_and_parallel_pass_the_same_checks(repo, options):
    stage(repo, "orders.py", VALID)
    stage(repo, "delivery.md", "# Delivery\n\n- Call the recipient.\n")
    stage(repo, "deliver.sh", "#!/bin/sh\necho delivered\n")
    report = receipt(run_checks(repo, "--staged", *options, expected=0))
    assert report["checks"].keys() == CHECKS
    assert report["deferred"] == []
    assert all(check["status"] == "passed" for check in report["checks"].values())


def fake_ruff(repo, monkeypatch, body):
    binary = repo.parent / "ruff"
    binary.write_text("#!/bin/sh\n" + body)
    binary.chmod(0o755)
    monkeypatch.setenv("PATH", f"{binary.parent}{os.pathsep}{os.environ['PATH']}")


@pytest.mark.parametrize(
    "source, expected, status", [(VALID, 0, "passed"), (INVALID, 1, "failed")],
    ids=["allow-deferred", "block-known-error"],
)
def test_deadline_terminates_slow_descendant_and_preserves_python_result(
    repo, monkeypatch, source, expected, status
):
    stage(repo, "orders.py", source)
    fake_ruff(repo, monkeypatch, """
if [ "$1" = "--version" ]; then echo 'ruff 0.12.0'; exit 0; fi
sleep 9 &
echo "$!" > "$HOME/descendant"
wait
""")
    start = time.monotonic()
    report = receipt(run_checks(repo, "--staged", expected=expected))
    assert time.monotonic() - start < 4.5
    assert report["elapsed_ms"] <= 4000
    assert report["checks"]["python"]["status"] == status
    assert report["checks"]["ruff"]["status"] == "deferred"
    assert "ruff" in report["deferred"]
    pid = int((repo.parent / "descendant").read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_review_checks_committed_syntax_even_when_fixed_locally_without_hook(repo):
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    path = stage(repo, "orders.py", INVALID)
    git(repo, "commit", "-m", "Import orders")
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    path.write_text(VALID)
    report = receipt(run_checks(repo, "--review", base, head, expected=1))
    assert report["checks"]["python"]["status"] == "failed"
    assert report["tree"] == git(repo, "rev-parse", "HEAD^{tree}").stdout.strip()
    assert report["base"] == base


@pytest.fixture
def clean_pair(repo):
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    stage(repo, "orders.py", VALID)
    git(repo, "commit", "-m", "Import orders")
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    return base, head


def test_review_reruns_clean_commits_despite_deferred_receipt(repo, clean_pair):
    base, head = clean_pair
    report = {
        "tree": git(repo, "rev-parse", f"{head}^{{tree}}").stdout.strip(),
        "base": base,
        "checkout": str(repo),
        "policy": "fixture",
        "tools": {"ruff": "0.12.0"},
        "elapsed_ms": 4000,
        "deferred": ["ruff"],
        "checks": {"ruff": {"status": "deferred", "elapsed_ms": 3900}},
    }
    (repo / ".git/fast-checks.json").write_text(json.dumps(report))
    clean = receipt(run_checks(repo, "--review", base, head, expected=0))
    assert clean["deferred"] == []
    assert clean["checks"]["ruff"]["status"] == "passed"


def test_review_blocks_tool_errors_on_clean_commits(repo, clean_pair, monkeypatch):
    fake_ruff(repo, monkeypatch, "exit 2\n")
    incomplete = receipt(run_checks(repo, "--review", *clean_pair, expected=2))
    assert incomplete["checks"]["ruff"]["status"] == "error"
