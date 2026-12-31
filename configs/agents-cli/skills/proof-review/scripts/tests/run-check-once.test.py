import importlib.util
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RUNNER = Path(__file__).resolve().parents[1] / "run-check-once.py"
CHECK = [
    sys.executable,
    "-c",
    "from pathlib import Path; import sys; "
    "with_marker = Path('invocations').open('a'); "
    "with_marker.write('ran\\n'); with_marker.close(); "
    "print('full stdout', flush=True); "
    "print('full stderr', file=sys.stderr); "
    "sys.exit(int(sys.argv[1]))",
]


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-c", "maintenance.auto=false", "-C", str(repo), *args],
        text=True, stderr=subprocess.PIPE,
    ).strip()


@pytest.fixture(scope="module")
def checkout_template(tmp_path_factory):
    repo = tmp_path_factory.mktemp("checkout-template")
    git(repo, "init", "--template=", "-q")
    git(repo, "-c", "user.name=Tester", "-c", "user.email=test@example.com",
        "commit", "--allow-empty", "--no-gpg-sign", "-m", "first")
    return repo


@pytest.fixture
def checkout(tmp_path, checkout_template):
    return shutil.copytree(checkout_template, tmp_path / "checkout")


def request(checkout, *, command=None, revision=None, scope="unit", environment="local"):
    return [
        sys.executable, str(RUNNER),
        "--run-dir", str(checkout.parent / "gate"),
        "--cwd", str(checkout),
        "--commit", revision or git(checkout, "rev-parse", "HEAD"),
        "--scope", scope,
        "--environment", environment,
        "--", *(command if command is not None else [*CHECK, "0"]),
    ]


def run(args, *, env=None):
    return subprocess.run(args, capture_output=True, text=True, check=False, env=env)


@pytest.fixture
def run_in_process(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(RUNNER.parent))
    spec = importlib.util.spec_from_file_location("run-check-once", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def run_command(args):
        monkeypatch.setattr(sys, "argv", args[1:])
        code = module.main()
        output = capsys.readouterr()
        return subprocess.CompletedProcess(args, code, output.out, output.err)

    return run_command


def read_receipt(result):
    reply = json.loads(result.stdout)
    path = Path(reply["receipt"])
    return reply, json.loads(path.read_text())


def repair_request(checkout, *flags, **fields):
    args = request(checkout)
    plan = checkout.parent / "repair.json"
    plan.write_text(json.dumps({
        "id": "R1", "revision": git(checkout, "rev-parse", "HEAD"),
        "expensive": [*CHECK, "0"], **fields,
    }))
    index = args.index("--")
    args[index:index] = [str(plan) if flag == "PLAN" else flag for flag in flags]
    return args


@pytest.fixture
def checkout_runner(checkout):
    runner = checkout / "configs/agents-cli/run-tests.py"
    runner.parent.mkdir(parents=True)
    runner.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "with open('invocations', 'a') as output:\n"
        "    print(json.dumps(sys.argv[1:]), file=output)\n"
    )
    runner.chmod(0o755)
    return ["./configs/agents-cli/run-tests.py", "test_payments.py", "--"]


@pytest.fixture
def completed_plan(checkout):
    plan = checkout.parent / "plan_payments.md"
    plan.write_text("""## Task Breakdown

### 8. [Done] Validate payments

**Depends on**: none

### 9. [Done] Publish payments

**Depends on**: none

### 10. [Done] Export invoices

**Depends on**: none

## PR Breakdown

Mode: merge

7. **PR-7** - Payments. Tasks: 8, 9. Depends on: none.
8. **PR-8** - Invoices. Tasks: 10. Depends on: none.
""")
    return {
        "authorized": True, "mode": "merge", "plan": str(plan), "active": [],
        "tasks": {str(task): {"writes": [f"feature-{task}.py"], "callers": [], "outputs": [], "helpers": 1}
                  for task in (8, 9, 10)},
        "estimates": {str(task): {"cpu": cpu, "memory_mib": 512} for task, cpu in [(8, 1), (9, 2), (10, 6)]},
    }


def managed_request(checkout, command, snapshot, selector=("--pr", "PR-7")):
    path = checkout.parent / "snapshot.json"
    path.write_text(json.dumps(snapshot))
    args = request(checkout, command=command)
    index = args.index("--")
    args[index:index] = ["--snapshot", str(path), *selector]
    return args


def runner_calls(checkout):
    return [json.loads(line) for line in (checkout / "invocations").read_text().splitlines()]


def assert_worker_request(checkout, result, command, *, requested, limit):
    assert result.returncode == 0, result.stderr
    _, receipt = read_receipt(result)
    identity = receipt["identity"]
    assert identity["requested_command"] == command
    assert identity["requested_workers"] == requested
    assert identity["estimated_workers"] == 2
    fields = Path(receipt["log"]).read_text().split()
    assert f"requested_workers={requested}" in fields
    assert "estimated_workers=2" in fields
    launched = [*command, f"--maxprocesses={limit}"]
    assert runner_calls(checkout) == [launched[1:]]
    assert identity["command"] == launched


class TestManagedLaunchLimits:
    @pytest.fixture
    def installed_runner(self, checkout, child_process_env):
        harness = checkout / "configs/agents-cli"
        for relative in (
            "run-tests.py", "conftest.py", "scripts/git_ignored.py",
            "scripts/check-test-readiness.py",
            "lib/machine/admitted_pytest.py", "lib/machine/machine_capacity.py",
        ):
            target = harness / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(RUNNER.parents[3] / relative, target)
        gate = harness / "scripts/check-machine-headroom.py"
        gate.write_text("#!/bin/sh\necho HEADROOM=GO\n")
        gate.chmod(0o755)
        (harness / "test_payments.py").write_text(
            "import os, pathlib\n"
            "def test_payments():\n"
            "    (pathlib.Path.home() / 'workers').write_text(os.environ['PYTEST_XDIST_WORKER_COUNT'])\n"
        )
        return child_process_env({"HOME": str(checkout.parent), "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"})

    @pytest.mark.parametrize("source", ["override", "project"])
    def test_keeps_the_lower_pytest_worker_limit(self, checkout, completed_plan, source, installed_runner):
        options = ["-o", "addopts=--maxprocesses=1"]
        if source == "project":
            (checkout / "configs/agents-cli/pytest.ini").write_text("[pytest]\naddopts = --maxprocesses=1\n")
            options = []
        command = ["./configs/agents-cli/run-tests.py", "configs/agents-cli/test_payments.py", "--", *options, "-n8"]
        result = run(managed_request(checkout, command, completed_plan), env=installed_runner)

        assert result.returncode == 0, result.stderr
        assert (checkout.parent / "workers").read_text() == "1"

    def test_refuses_combined_python_flags_without_an_estimate(self, checkout, checkout_runner):
        command = [sys.executable, "-IB", *checkout_runner, "-n8"]
        result = run(request(checkout, command=command))

        assert result.returncode == 125, result.stderr
        assert not (checkout / "invocations").exists()

    def test_applies_the_worker_limit_after_the_runner_separator(self, checkout, checkout_runner, completed_plan):
        command = [sys.executable, "--", *checkout_runner, "-n8"]
        result = run(managed_request(checkout, command, completed_plan))

        assert result.returncode == 0, result.stderr
        assert runner_calls(checkout) == [[*checkout_runner[1:], "-n8", "--maxprocesses=2"]]

    def test_refuses_a_runner_from_another_checkout(self, checkout, checkout_runner, completed_plan):
        foreign = checkout.parent / "other" / checkout_runner[0]
        foreign.parent.mkdir(parents=True)
        shutil.copy2(checkout / checkout_runner[0], foreign)
        result = run(managed_request(checkout, [str(foreign), *checkout_runner[1:], "-n8"], completed_plan))

        assert result.returncode == 125, result.stderr
        assert not (checkout / "invocations").exists()


class TestPythonLaunchBoundaries:
    @pytest.fixture(params=[("-B", "-IW", "ignore"), ("-IX", "dev")], ids=["warnings", "dev"])
    def launcher(self, request):
        return [sys.executable, *request.param]

    def test_refuses_the_checkout_runner_without_an_estimate(self, checkout, checkout_runner, launcher):
        result = run(request(checkout, command=[*launcher, *checkout_runner, "-n8"]))

        assert result.returncode == 125, result.stderr
        assert not (checkout / "invocations").exists()

    def test_limits_the_checkout_runner_to_the_pr_estimate(self, checkout, checkout_runner, completed_plan, launcher):
        command = [*launcher, *checkout_runner, "-n8"]
        result = run(managed_request(checkout, command, completed_plan))

        assert result.returncode == 0, result.stderr
        assert runner_calls(checkout) == [[*checkout_runner[1:], "-n8", "--maxprocesses=2"]]

    def test_refuses_a_foreign_runner_without_a_snapshot(self, checkout, checkout_runner, launcher):
        foreign = checkout.parent / "other" / checkout_runner[0]
        foreign.parent.mkdir(parents=True)
        shutil.copy2(checkout / checkout_runner[0], foreign)
        command = [*launcher, str(foreign), *checkout_runner[1:], "-n8"]
        result = run(request(checkout, command=command))

        assert result.returncode == 125, result.stderr
        assert not (checkout / "invocations").exists()


class TestManagedWorkerEstimates:
    @pytest.mark.parametrize("prefix", [[], [sys.executable]], ids=["direct", "python"])
    def test_refuses_the_checkout_runner_without_an_estimate(self, checkout, checkout_runner, prefix):
        result = run(request(checkout, command=[*prefix, *checkout_runner, "-n", "8"]))

        assert result.returncode == 125, result.stderr
        assert not (checkout / "invocations").exists()

    @staticmethod
    @pytest.mark.parametrize("options, expected", [
        pytest.param(["-n", "8"], 2, id="explicit"),
        pytest.param(["-n", "auto"], 2, id="automatic"),
        pytest.param([], 2, id="default"),
        pytest.param(["-n8", "--maxprocesses=1", "--maxprocesses", "8"], 1, id="stricter-first"),
    ])
    def test_caps_workers_at_the_largest_completed_pr_estimate_or_lower_limit(
        checkout, checkout_runner, completed_plan, options, expected,
    ):
        command = [*checkout_runner, *options]
        result = run(managed_request(checkout, command, completed_plan))

        assert result.returncode == 0, result.stderr
        [launched] = runner_calls(checkout)
        assert launched[:-1] == command[1:]
        assert launched[-1] == f"--maxprocesses={expected}"
        _, receipt = read_receipt(result)
        assert receipt["identity"]["requested_command"] == command
        assert receipt["identity"]["command"] == [checkout_runner[0], *launched]

    @staticmethod
    @pytest.mark.parametrize("options, requested", [
        pytest.param(["-n0", "-qn8"], 8, id="attached-count"),
        pytest.param(["-n0", "-qn", "8"], 8, id="separate-count"),
        pytest.param(["-n8", "-qn0"], 0, id="serial-last"),
    ])
    def test_records_the_last_grouped_worker_request_and_caps_the_launch_at_the_pr_estimate(
        checkout, checkout_runner, completed_plan, options, requested,
    ):
        command = [*checkout_runner, *options]
        result = run(managed_request(checkout, command, completed_plan))

        assert_worker_request(checkout, result, command, requested=requested, limit=2)

    @staticmethod
    @pytest.mark.parametrize("pytest_options, expected_workers", [
        pytest.param(("", ["-oaddopts=-n0", "-qoaddopts=-qn8", "--import-mode=importlib"]), (8, 2), id="attached"),
        pytest.param(("", ["-oaddopts=-n0", "-qo", "addopts=-n8"]), (8, 2), id="separate"),
        pytest.param(("", ["-oaddopts=-n0", "-qo=addopts=-n8"]), (8, 2), id="equals"),
        pytest.param(("", ["-oaddopts=-n0", "-qoaddopts=-qn8 --maxprocesses=1"]), (8, 1), id="lower-limit"),
        pytest.param(("-oaddopts=-n0 -qoaddopts=-qn8", []), (8, 2), id="environment"),
        pytest.param(("-oaddopts=-n8", ["-vqo", "addopts=-n0"]), (0, 2), id="cli-overrides-environment"),
        pytest.param(("", ["-oaddopts=-n0", "-doaddopts=-qn8", "--import-mode=importlib"]), (0, 2), id="do-serial"),
        pytest.param(("", ["-oaddopts=-qn8 --maxprocesses=1", "-doaddopts=-n0", "--import-mode=importlib"]), (8, 1), id="do-lower"),
        pytest.param(("", ["-xoaddopts=-n0", "-fo", "addopts=-n8"]), (0, 2), id="fo-separate"),
        pytest.param(("-loaddopts=-n8 -dqoaddopts=-n0", []), (8, 2), id="dqo-environment"),
        pytest.param(("", ["-oaddopts=-n0", "-qdoaddopts=-n8"]), (0, 2), id="qdo"),
    ])
    def test_records_the_last_grouped_addopts_worker_request_and_enforces_the_lower_limit(
        checkout, checkout_runner, completed_plan, pytest_options, expected_workers,
    ):
        addopts, options = pytest_options
        requested, limit = expected_workers
        command = [*checkout_runner, *options]
        args = managed_request(checkout, command, completed_plan)
        result = run(args, env=dict(os.environ, PYTEST_ADDOPTS=addopts))

        assert_worker_request(checkout, result, command, requested=requested, limit=limit)

    def test_records_the_requested_and_estimated_workers_for_a_standalone_task(self, checkout, checkout_runner):
        snapshot = {
            "authorized": True,
            "tasks": {"9": {"writes": ["payments.py"], "callers": [], "outputs": [], "helpers": 1}},
            "estimates": {"9": {"cpu": 2, "memory_mib": 512}},
        }
        args = managed_request(checkout, [*checkout_runner, "-n8"], snapshot, ("--task", "9"))
        result = run(args)

        assert result.returncode == 0, result.stderr
        [launched] = runner_calls(checkout)
        assert launched[-1] == "--maxprocesses=2"
        _, receipt = read_receipt(result)
        fields = Path(receipt["log"]).read_text().split()
        assert "requested_workers=8" in fields
        assert "estimated_workers=2" in fields

    def test_keeps_the_lower_environment_limit_with_a_python_launcher(self, checkout, checkout_runner, completed_plan):
        command = [sys.executable, *checkout_runner, "-n8"]
        args = managed_request(checkout, command, completed_plan)
        result = run(args, env=dict(os.environ, PYTEST_ADDOPTS="--maxprocesses=1"))

        assert result.returncode == 0, result.stderr
        [launched] = runner_calls(checkout)
        assert launched[-1] == "--maxprocesses=1"

    def test_keeps_a_serial_request_serial(self, checkout, checkout_runner, completed_plan):
        command = [*checkout_runner, "-n0"]
        result = run(managed_request(checkout, command, completed_plan))

        assert result.returncode == 0, result.stderr
        [launched] = runner_calls(checkout)
        assert launched[:3] == [*checkout_runner[1:], "-n0"]
        assert all(arg.startswith("--maxprocesses=") for arg in launched[3:])

    def test_reuses_the_check_until_the_completed_pr_worker_limit_changes(self, checkout, checkout_runner, completed_plan):
        command = [*checkout_runner, "-n8"]
        completed_plan["estimates"]["8"]["cpu"] = 2
        completed_plan["estimates"]["9"]["cpu"] = 1
        args = managed_request(checkout, command, completed_plan)
        first = run(args)
        assert first.returncode == 0, first.stderr
        original, _ = read_receipt(first)
        retry, _ = read_receipt(run(args))
        assert retry["reused"] is True
        assert retry["receipt"] == original["receipt"]

        completed_plan["estimates"]["8"]["cpu"] = 1
        changed, _ = read_receipt(run(managed_request(checkout, command, completed_plan)))
        assert changed["reused"] is False
        assert changed["receipt"] != original["receipt"]
        assert [call[-1] for call in runner_calls(checkout)] == ["--maxprocesses=2", "--maxprocesses=1"]

    @staticmethod
    @pytest.mark.parametrize("change, pr", [
        pytest.param({"estimates": {"9": {"cpu": 2, "memory_mib": 512}}}, "PR-7", id="missing-member"),
        pytest.param({"estimates": {"8": {"cpu": 0, "memory_mib": 512}, "9": {"cpu": 2, "memory_mib": 512}}},
                     "PR-7", id="invalid-member"),
        pytest.param({"authorized": False}, "PR-7", id="unauthorized"),
        pytest.param({"paused": True}, "PR-7", id="paused"),
        pytest.param({}, "PR-99", id="unknown-pr"),
    ])
    def test_refuses_unverified_estimates_before_launch(checkout, checkout_runner, completed_plan, change, pr):
        args = managed_request(checkout, [*checkout_runner, "-n8"], completed_plan | change, ("--pr", pr))
        result = run(args)

        assert result.returncode == 125, result.stderr
        assert not (checkout / "invocations").exists()


REPAIR_FLAGS = ("--repair-plan", "PLAN", "--repair-id", "R1")
GAP = {"unproved": "Cross-suite ordering", "reason": "Only the full run shares the fixture."}


@pytest.mark.parametrize(
    "flags, fields",
    [
        pytest.param(REPAIR_FLAGS, {}, id="missing-gap"),
        pytest.param(REPAIR_FLAGS, {"existing": [*CHECK, "00"], "gap": GAP}, id="cheaper-command"),
        pytest.param(REPAIR_FLAGS, {"revision": "stale", "gap": GAP}, id="stale-revision"),
        pytest.param(REPAIR_FLAGS, {"id": "R2", "gap": GAP}, id="another-finding"),
        pytest.param(("--repair-plan", "PLAN"), {"gap": GAP}, id="missing-id"),
        pytest.param(("--repair-id", "R1"), {"gap": GAP}, id="missing-plan"),
    ],
)
def test_refuses_unapproved_repair_commands_before_dispatch(checkout, flags, fields):
    result = run(repair_request(checkout, *flags, **fields))

    assert result.returncode == 125
    assert not (checkout / "invocations").exists()


def test_runs_a_justified_expensive_repair_and_reports_its_kind(checkout):
    result = run(repair_request(checkout, *REPAIR_FLAGS, gap=GAP))

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout).get("repair_kind") == "expensive"
    assert (checkout / "invocations").read_text() == "ran\n"


def test_rechecks_the_repair_plan_before_reusing_an_expensive_result(checkout):
    args = repair_request(checkout, *REPAIR_FLAGS, gap=GAP)
    assert run(args).returncode == 0

    retry = run(repair_request(checkout, *REPAIR_FLAGS, focused=[*CHECK, "00"], gap=GAP))

    assert retry.returncode == 125
    assert (checkout / "invocations").read_text() == "ran\n"


def test_should_run_concurrent_requests_once_and_preserve_full_failure_output(checkout):
    args = request(checkout, command=[*CHECK, "7"])
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as first:
        second = run(args)
        stdout, stderr = first.communicate(timeout=10)
        first_result = subprocess.CompletedProcess(args, first.returncode, stdout, stderr)

    assert first_result.returncode == second.returncode == 7
    first_reply, receipt = read_receipt(first_result)
    second_reply, _ = read_receipt(second)
    assert first_reply["receipt"] == second_reply["receipt"]
    assert first_reply["reused"] != second_reply["reused"]
    assert receipt["exit_code"] == 7
    assert Path(receipt["log"]).read_text() == "full stdout\nfull stderr\n"
    assert (checkout / "invocations").read_text() == "ran\n"


def test_should_reuse_a_success_for_the_same_inputs_and_rerun_changed_inputs(checkout):
    args = request(checkout)
    secret = "environment-value-should-not-appear-in-receipt"
    changed_env = dict(os.environ, CHECK_FIXTURE=secret)
    requests = [
        (args, None),
        (args, None),
        (request(checkout, command=[*CHECK, "00"]), None),
        (request(checkout, scope="integration"), None),
        (request(checkout, environment="service fixture v2"), None),
        (args, changed_env),
    ]
    outcomes = [run(argv, env=env) for argv, env in requests]
    assert [item.returncode for item in outcomes] == [0] * len(outcomes)
    assert [read_receipt(item)[0]["reused"] for item in outcomes] == [
        False, True, False, False, False, False
    ]
    assert (checkout / "invocations").read_text().splitlines() == ["ran"] * 5
    assert secret not in Path(read_receipt(outcomes[-1])[0]["receipt"]).read_text()


def test_should_require_fresh_proof_after_the_reviewed_commit_changes(checkout, run_in_process):
    previous = request(checkout)
    assert run_in_process(previous).returncode == 0
    git(checkout, "-c", "user.name=Tester", "-c", "user.email=test@example.com",
        "commit", "--allow-empty", "--no-gpg-sign", "-m", "next")

    stale = run_in_process(previous)
    fresh = run_in_process(request(checkout))

    assert stale.returncode == 125
    assert "HEAD" in stale.stderr
    assert fresh.returncode == 0
    assert read_receipt(fresh)[0]["reused"] is False
    assert (checkout / "invocations").read_text() == "ran\nran\n"


def test_should_reproduce_a_red_check_once_at_its_merge_base(checkout, run_in_process, monkeypatch):
    monkeypatch.setenv("CHECK_FIXTURE", "environment fixture")
    monkeypatch.setenv("_", "volatile launcher value")
    environment = {key: value for key, value in os.environ.items() if key != "_"}
    expected_hash = hashlib.sha256(json.dumps(environment, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    base_commit = git(checkout, "rev-parse", "HEAD")
    baseline = checkout.parent / "baseline"
    git(checkout, "worktree", "add", "--detach", str(baseline), base_commit)
    git(checkout, "-c", "user.name=Tester", "-c", "user.email=test@example.com",
        "commit", "--allow-empty", "--no-gpg-sign", "-m", "reviewed")
    command = [*CHECK, "7"]
    command[2] = "import os; print(os.getenv('CHECK_FIXTURE')); print('_' in os.environ); " + command[2]
    args = request(checkout, command=command)
    command_index = args.index("--")
    args[command_index:command_index] = [
        "--base-cwd", str(baseline), "--base-commit", base_commit,
    ]

    first = run_in_process(args)
    second = run_in_process(args)

    assert first.returncode == second.returncode == 7
    first_reply, reviewed_receipt = read_receipt(first)
    second_reply, _ = read_receipt(second)
    baseline_reply = first_reply["baseline"]
    baseline_receipt = json.loads(Path(baseline_reply["receipt"]).read_text())
    assert baseline_receipt["identity"]["commit"] == base_commit
    assert baseline_receipt["identity"]["cwd"] == str(baseline.resolve())
    assert baseline_receipt["exit_code"] == reviewed_receipt["exit_code"] == 7
    for receipt in (baseline_receipt, reviewed_receipt):
        assert receipt["identity"]["environment_hash"] == expected_hash
        assert "environment fixture\nFalse\n" in Path(receipt["log"]).read_text()
    assert baseline_reply["reused"] is False
    assert second_reply["baseline"] == {**baseline_reply, "reused": True}
    assert (checkout / "invocations").read_text() == "ran\n"
    assert (baseline / "invocations").read_text() == "ran\n"


def test_refuses_to_reproduce_a_failed_check_in_an_unrelated_repository(checkout, run_in_process):
    baseline = checkout.parent / "unrelated"
    baseline.mkdir()
    git(baseline, "init", "-q")
    git(baseline, "-c", "user.name=Tester", "-c", "user.email=test@example.com",
        "commit", "--allow-empty", "--no-gpg-sign", "-m", "unrelated baseline")
    args = request(checkout, command=[*CHECK, "7"])
    command_index = args.index("--")
    args[command_index:command_index] = [
        "--base-cwd", str(baseline), "--base-commit", git(baseline, "rev-parse", "HEAD"),
    ]

    result = run_in_process(args)

    assert result.returncode == 7
    reply, _ = read_receipt(result)
    assert reply["baseline"] == {"problem": "Baseline checkout is from a different repository."}
    assert not (baseline / "invocations").exists()


def test_should_skip_baseline_reproduction_for_a_green_local_check(checkout, run_in_process):
    args = request(checkout)
    command_index = args.index("--")
    args[command_index:command_index] = [
        "--base-cwd", str(checkout.parent / "unused"),
        "--base-commit", "unused",
    ]

    result = run_in_process(args)

    assert result.returncode == 0
    reply, _ = read_receipt(result)
    assert "baseline" not in reply


def test_should_refuse_to_credit_a_receipt_whose_log_is_missing(checkout, run_in_process):
    args = request(checkout)
    result = run_in_process(args)
    assert result.returncode == 0
    _, receipt = read_receipt(result)
    Path(receipt["log"]).unlink()

    retry = run_in_process(args)

    assert retry.returncode == 125
    assert "log" in retry.stderr
    assert (checkout / "invocations").read_text() == "ran\n"


def test_should_report_a_corrupt_receipt_without_rerunning_the_check(checkout, run_in_process):
    args = request(checkout)
    result = run_in_process(args)
    assert result.returncode == 0
    reply, _ = read_receipt(result)
    Path(reply["receipt"]).write_text("[]")

    retry = run_in_process(args)

    assert retry.returncode == 125
    assert "receipt" in retry.stderr
    assert (checkout / "invocations").read_text() == "ran\n"


def test_should_record_unavailable_checks_and_reuse_the_unavailable_result(checkout, run_in_process):
    args = request(checkout, command=[str(checkout / "unavailable-command")])
    result = run_in_process(args)
    retry = run_in_process(args)

    assert result.returncode == retry.returncode == 125
    reply, receipt = read_receipt(result)
    retry_reply, _ = read_receipt(retry)
    assert reply["reused"] is False
    assert retry_reply["reused"] is True
    assert receipt["exit_code"] is None
    assert "unavailable-command" in Path(receipt["log"]).read_text()
