import importlib.util
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "collect-ci-evidence.py"
SPEC = importlib.util.spec_from_file_location("collect-ci-evidence", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
CI_EVIDENCE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CI_EVIDENCE)

HEAD = "a" * 40
OTHER_HEAD = "b" * 40
REPO = "test-owner/test-repo"
ROOT = f"repos/{REPO}"
COMMIT = f"{ROOT}/commits/{HEAD}"
CHECKS = f"{COMMIT}/check-runs?filter=latest&per_page=100"
STATUS = f"{COMMIT}/status?per_page=100"
WORKFLOWS = f"{ROOT}/actions/runs?head_sha={HEAD}&per_page=100"
JOB_LOG = f"{ROOT}/actions/jobs/12/logs"


def api_fixture(monkeypatch, replies):
    requests = []

    def api(endpoint, paginate=False):
        requests.append((endpoint, paginate))
        reply = replies[endpoint]
        if isinstance(reply, Exception):
            raise reply
        return json.dumps(reply) if paginate else reply

    monkeypatch.setattr(CI_EVIDENCE, "gh_api", api)
    return requests


def check(check_id, head=HEAD, url=f"https://github.com/{REPO}/actions/runs/11/job/12",
          *, conclusion="failure", app="github-actions"):
    return {
        "id": check_id, "head_sha": head, "name": "unit", "conclusion": conclusion,
        "app": {"slug": app}, "check_suite": {"id": 23}, "details_url": url,
    }


def test_collects_exact_head_and_fetches_each_log_once(monkeypatch, tmp_path):
    requests = api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": [check(1), check(2, head=OTHER_HEAD)]},
                 {"check_runs": [check(3)]}],
        STATUS: [{"sha": HEAD, "statuses": [{"context": "build", "state": "pending"}]}],
        WORKFLOWS: [{"workflow_runs": [
            {"head_sha": HEAD, "check_suite_id": 23, "path": ".github/workflows/unit.yml"},
            {"head_sha": OTHER_HEAD, "check_suite_id": 23, "path": ".github/workflows/legacy.yml"},
        ]}],
        JOB_LOG: "unit test failed\n",
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    assert requests == [(CHECKS, True), (STATUS, True), (WORKFLOWS, True), (JOB_LOG, False)]
    assert result["reviewed_commit"] == HEAD
    assert [record["check_id"] for record in result["check_runs"]] == [1, 3]
    for record in result["check_runs"]:
        assert record["workflow"] == ".github/workflows/unit.yml"
        log_path = Path(record["log_path"])
        assert log_path.name == f"{HEAD}-job-12.log"
        assert log_path.read_text() == "unit test failed\n"
    assert result["statuses"][0]["result"] == "pending"
    assert result["unavailable"] == [
        "check_runs: dropped a result attributed to a different commit",
    ]


def test_collects_status_only_ci_for_the_reviewed_commit(monkeypatch, tmp_path):
    status_url = f"https://ci.example.com/{REPO}/builds/418"
    requests = api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": []}],
        STATUS: [{"sha": HEAD, "statuses": [
            {"context": "build", "state": "success", "target_url": status_url},
        ]}],
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    assert result["statuses"] == [
        {"context": "build", "result": "success", "head_sha": HEAD, "url": status_url},
    ]
    assert result["check_runs"] == []
    assert result["coverage_reports"] == []
    assert result["unavailable"] == []
    assert requests == [(CHECKS, True), (STATUS, True)]


def test_rejects_statuses_from_a_different_commit(monkeypatch, tmp_path):
    api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": []}],
        STATUS: [{"sha": OTHER_HEAD, "statuses": [{"context": "build", "state": "success"}]}],
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    assert result["statuses"] == []
    assert result["unavailable"] == ["statuses: response names a different commit"]


def test_keeps_results_when_status_read_fails_and_ignores_external_log_url(monkeypatch, tmp_path):
    requests = api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": [check(1, url=f"https://example.com/{REPO}/actions/runs/11/job/12")]}],
        STATUS: ValueError("GitHub request failed (exit 1)"),
        WORKFLOWS: [{"workflow_runs": []}],
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    assert requests == [(CHECKS, True), (STATUS, True), (WORKFLOWS, True)]
    assert result["check_runs"][0]["result"] == "failure"
    assert "log_path" not in result["check_runs"][0]
    assert result["statuses"] == []
    assert result["unavailable"] == ["statuses: GitHub request failed (exit 1)"]
    assert not list(tmp_path.iterdir())


def test_keeps_statuses_when_check_lookup_returns_no_pages(monkeypatch, tmp_path):
    api_fixture(monkeypatch, {
        CHECKS: [],
        STATUS: [{"sha": HEAD, "statuses": [{"context": "build", "state": "success"}]}],
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    assert result["check_runs"] == []
    status, = result["statuses"]
    assert status["context"] == "build"
    assert result["unavailable"] == ["check_runs: no response pages"]


def test_keeps_checks_from_a_page_with_a_malformed_record(monkeypatch, tmp_path):
    api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": [check(1, conclusion="success"), "missing record"]}],
        STATUS: [{"sha": HEAD, "statuses": []}],
        WORKFLOWS: [{"workflow_runs": []}],
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    record, = result["check_runs"]
    assert record["check_id"] == 1
    assert result["unavailable"] == ["check_runs: dropped a malformed record"]


def test_keeps_checks_when_workflow_lookup_fails(monkeypatch, tmp_path):
    api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": [check(1, conclusion="success")]}],
        STATUS: [{"sha": HEAD, "statuses": []}],
        WORKFLOWS: ValueError("GitHub request failed (exit 1)"),
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    record, = result["check_runs"]
    assert record["check_id"] == 1
    assert record["workflow"] is None
    assert result["unavailable"] == ["workflow_runs: GitHub request failed (exit 1)"]


def test_keeps_valid_statuses_when_another_status_has_no_context(monkeypatch, tmp_path):
    api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": []}],
        STATUS: [{"sha": HEAD, "statuses": [
            {"state": "failure"}, {"context": "build", "state": "success"},
        ]}],
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    status, = result["statuses"]
    assert status["context"] == "build"
    assert result["unavailable"] == ["statuses: dropped a result missing its context or state"]


def test_keeps_the_failed_check_when_its_job_log_cannot_be_read(monkeypatch, tmp_path):
    api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": [check(1)]}],
        STATUS: [{"sha": HEAD, "statuses": []}],
        WORKFLOWS: [{"workflow_runs": []}],
        JOB_LOG: ValueError("GitHub request failed (exit 1)"),
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    record, = result["check_runs"]
    assert record["check_id"] == 1
    assert record["result"] == "failure"
    assert "log_path" not in record
    assert result["unavailable"] == ["job 12 log: GitHub request failed (exit 1)"]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("app, conclusion, expects_log", [
    ("github-actions", "timed_out", True),
    ("github-actions", "startup_failure", True),
    ("github-actions", "action_required", True),
    ("github-actions", "success", False),
    ("circleci", "failure", False),
])
def test_collects_job_logs_only_for_failed_actions_checks(
    monkeypatch, tmp_path, app, conclusion, expects_log,
):
    requests = api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": [check(1, conclusion=conclusion, app=app)]}],
        STATUS: [{"sha": HEAD, "statuses": []}],
        WORKFLOWS: [{"workflow_runs": []}],
        JOB_LOG: "unit job did not complete successfully\n",
    })

    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    record, = result["check_runs"]
    log_requests = [request for request in requests if request[0] == JOB_LOG]
    if expects_log:
        assert log_requests == [(JOB_LOG, False)]
        assert Path(record["log_path"]).read_text() == "unit job did not complete successfully\n"
    else:
        assert log_requests == []
        assert "log_path" not in record


def test_collects_only_coverage_from_the_pinned_workflow_run(monkeypatch, tmp_path):
    buffer = io.BytesIO()
    with ZipFile(buffer, mode="w") as archive:
        archive.writestr("workspace/coverage/lcov.info", "SF:src/unit.ts\nDA:1,1\nend_of_record\n")
        archive.writestr("../unrelated", "ignored")
    empty_report = io.BytesIO()
    with ZipFile(empty_report, mode="w") as archive:
        archive.writestr("workspace/coverage/lcov.info", " \n\t")
    api_fixture(monkeypatch, {
        CHECKS: [{"check_runs": [check(1)]}],
        STATUS: [{"sha": HEAD, "statuses": []}],
        WORKFLOWS: [{"workflow_runs": [
            {"id": 11, "head_sha": HEAD, "check_suite_id": 23, "path": ".github/workflows/unit.yml"},
            {"id": 99, "head_sha": OTHER_HEAD, "check_suite_id": 24, "path": ".github/workflows/unit.yml"},
        ]}],
        JOB_LOG: "unit test failed\n",
        f"{ROOT}/actions/runs/11/artifacts?per_page=100": [{"artifacts": [
            {"id": 31, "name": "coverage-core", "size_in_bytes": len(buffer.getvalue())},
            {"id": 32, "name": "coverage-old", "expired": True, "size_in_bytes": 231},
            {"id": 33, "name": "documentation-preview"},
            {"id": "34", "name": "coverage-invalid-identity", "size_in_bytes": 231},
            {"id": 35, "name": "coverage-missing-size"},
            {"id": 36, "name": "coverage-empty", "size_in_bytes": len(empty_report.getvalue())},
            {"id": 37, "name": "coverage-oversize", "size_in_bytes": CI_EVIDENCE.MAX_COVERAGE_BYTES + 1},
        ]}],
    })
    archives = {
        f"{ROOT}/actions/artifacts/31/zip": buffer.getvalue(),
        f"{ROOT}/actions/artifacts/36/zip": empty_report.getvalue(),
    }
    downloads = []

    def download(endpoint, destination):
        downloads.append(endpoint)
        destination.write_bytes(archives[endpoint])

    monkeypatch.setattr(CI_EVIDENCE, "download_zip", download, raising=False)
    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    assert sorted(downloads) == sorted(archives)
    report, = result["coverage_reports"]
    assert report["head_sha"] == HEAD
    assert report["run_id"] == 11
    assert report["member"] == "workspace/coverage/lcov.info"
    assert Path(report["path"]).read_text() == "SF:src/unit.ts\nDA:1,1\nend_of_record\n"
    assert [path.resolve() for path in tmp_path.glob("*.lcov")] == [Path(report["path"])]
    assert not (tmp_path.parent / "unrelated").exists()
    assert sorted(result["unavailable"]) == [
        "run 11 coverage artifact coverage-empty: empty LCOV report",
        "run 11 coverage artifact coverage-invalid-identity: artifact identity or size missing",
        "run 11 coverage artifact coverage-missing-size: artifact identity or size missing",
        "run 11 coverage artifact coverage-old: artifact expired",
        "run 11 coverage artifact coverage-oversize: artifact size outside coverage limit",
    ]


def test_recollecting_pinned_coverage_preserves_previously_saved_manifest_paths(monkeypatch, tmp_path):
    reports = {
        "core/lcov.info": "SF:src/core.ts\nDA:1,1\nend_of_record\n",
        "web/lcov.info": "SF:src/web.ts\nDA:4,2\nend_of_record\n",
    }
    archive = io.BytesIO()
    previous = []
    with ZipFile(archive, mode="w") as zipped:
        for index, (member, contents) in enumerate(reports.items(), 1):
            zipped.writestr(member, contents)
            path = tmp_path / f"{HEAD}-run-11-artifact-31-{index}.lcov"
            path.write_text(contents)
            previous.append({"member": member, "path": str(path)})
    previous_manifest = tmp_path / "previous-ci.json"
    previous_manifest.write_text(json.dumps({"coverage_reports": previous}))

    def download(endpoint, destination):
        assert endpoint == f"{ROOT}/actions/artifacts/31/zip"
        destination.write_bytes(archive.getvalue())

    monkeypatch.setattr(CI_EVIDENCE, "download_zip", download)
    run = {"id": 11, "path": ".github/workflows/unit.yml"}
    artifact = {"id": 31, "name": "coverage"}
    first = CI_EVIDENCE.download_coverage(ROOT, HEAD, run, artifact, tmp_path)
    second = CI_EVIDENCE.download_coverage(ROOT, HEAD, run, artifact, tmp_path)

    for receipt in (json.loads(previous_manifest.read_text())["coverage_reports"], first, second):
        assert {row["member"]: Path(row["path"]).read_text() for row in receipt} == reports


@pytest.mark.parametrize("size", [1, CI_EVIDENCE.MAX_COVERAGE_BYTES])
def test_accepts_coverage_artifact_size_at_each_limit(size):
    CI_EVIDENCE.validate_coverage_artifact({"id": 31, "size_in_bytes": size})


def test_rejects_coverage_artifact_with_zero_size():
    with pytest.raises(ValueError, match="artifact size outside coverage limit"):
        CI_EVIDENCE.validate_coverage_artifact({"id": 31, "size_in_bytes": 0})
