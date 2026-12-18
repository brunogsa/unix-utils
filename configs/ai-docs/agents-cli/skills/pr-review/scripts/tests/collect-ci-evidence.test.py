import importlib.util
import io
import json
from pathlib import Path
from zipfile import ZipFile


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


def check(check_id, head=HEAD, url=f"https://github.com/{REPO}/actions/runs/11/job/12"):
    return {
        "id": check_id, "head_sha": head, "name": "unit", "conclusion": "failure",
        "app": {"slug": "github-actions"}, "check_suite": {"id": 23}, "details_url": url,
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
        assert Path(record["log_path"]).read_text() == "unit test failed\n"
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


def test_collects_only_coverage_from_the_pinned_workflow_run(monkeypatch, tmp_path):
    buffer = io.BytesIO()
    with ZipFile(buffer, mode="w") as archive:
        archive.writestr("workspace/coverage/lcov.info", "SF:src/unit.ts\nDA:1,1\nend_of_record\n")
        archive.writestr("../unrelated", "ignored")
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
            {"id": 32, "name": "coverage-old", "expired": True},
            {"id": 33, "name": "documentation-preview"},
        ]}],
    })
    downloads = []

    def download(endpoint, destination):
        downloads.append(endpoint)
        destination.write_bytes(buffer.getvalue())

    monkeypatch.setattr(CI_EVIDENCE, "download_zip", download, raising=False)
    result = CI_EVIDENCE.collect(REPO, HEAD, tmp_path)

    assert downloads == [f"{ROOT}/actions/artifacts/31/zip"]
    report, = result["coverage_reports"]
    assert report["head_sha"] == HEAD
    assert report["run_id"] == 11
    assert report["member"] == "workspace/coverage/lcov.info"
    assert Path(report["path"]).read_text() == "SF:src/unit.ts\nDA:1,1\nend_of_record\n"
    assert not (tmp_path.parent / "unrelated").exists()
    assert any("coverage-old" in reason for reason in result["unavailable"])
