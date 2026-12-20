import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import GIT_ENV, SCRIPTS_DIR, commit_all, head_of, make_repo
from python_cli import run_python_cli

sys.path.insert(0, str(SCRIPTS_DIR))

from quality_metrics.tool_map import (
    DETECTOR_RULES_PATH,
    LazyToolMap,
    load_detector_rules,
    record_deferred_tool,
)

DETECT_SCRIPT = SCRIPTS_DIR / "detect-repo-metric-tools.py"
SESSION_ID = "session-4f2a9c"

JEST_CONFIG = "module.exports = { collectCoverage: true, coverageThreshold: {} };\n"
JSCPD_CONFIG = '{"threshold": 5}\n'
ESLINT_CONFIG = "module.exports = [];\n"


def run_detector_process(script, *args, cwd, env):
    return subprocess.run(
        [sys.executable, str(script), *args], cwd=cwd, env=env, capture_output=True, text=True,
    )


def detect(repo, map_dir, base_sha, *, runner=run_detector_process):
    result = runner(
        DETECT_SCRIPT, "--repo", str(repo), "--base", base_sha,
        "--session-id", SESSION_ID, "--map-dir", str(map_dir), cwd=repo, env=GIT_ENV,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def read_map(map_dir):
    return json.loads((map_dir / f"quality-metrics_{SESSION_ID}.json").read_text())


def tool_names(entry):
    return sorted({tool["tool"] for tool in entry["tools"]})


def test_should_list_a_jest_coverage_config_read_at_the_base_ref_as_the_repos_coverage_tool(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG, "src/index.js": "module.exports = 1;\n"})

    entry = detect(repo, tmp_path, head_of(repo))

    assert entry["tools"] == [
        {"tool": "jest", "metric": "coverage", "languages": ["js", "ts"]}
    ]


def test_should_declare_the_languages_each_detector_rule_measures():
    rules = load_detector_rules(DETECTOR_RULES_PATH)

    languages_by_tool_and_metric = {(rule["tool"], rule["metric"]): rule["languages"] for rule in rules}

    assert languages_by_tool_and_metric[("pytest-cov", "coverage")] == ["python"]
    assert languages_by_tool_and_metric[("import-linter", "dependency_direction")] == ["python"]
    assert languages_by_tool_and_metric[("jscpd", "code_duplication")] == [
        "js", "ts", "python", "go", "bash", "html", "css", "hcl"
    ]
    assert all(languages for languages in languages_by_tool_and_metric.values())


def test_should_leave_out_a_tool_whose_config_exists_only_on_the_branch_not_at_the_base_ref(tmp_path):
    repo = make_repo(tmp_path, {".jscpd.json": JSCPD_CONFIG})
    base_sha = head_of(repo)
    (repo / "jest.config.js").write_text(JEST_CONFIG)
    commit_all(repo, "branch adds a jest config")

    entry = detect(repo, tmp_path, base_sha, runner=run_python_cli)

    assert tool_names(entry) == ["jscpd"]


def test_should_list_jest_for_a_monorepo_whose_base_ref_keeps_its_jest_config_only_in_a_workspace_folder(tmp_path):
    repo = make_repo(tmp_path, {"core/jest.config.js": JEST_CONFIG, "core/src/index.js": "module.exports = 1;\n"})

    entry = detect(repo, tmp_path, head_of(repo), runner=run_python_cli)

    assert entry["tools"] == [
        {"tool": "jest", "metric": "coverage", "languages": ["js", "ts"]}
    ]


def test_should_list_jest_once_when_the_base_ref_has_both_a_root_and_workspace_jest_configs(tmp_path):
    repo = make_repo(tmp_path, {"packages/api/jest.config.ts": JEST_CONFIG, "jest.config.js": JEST_CONFIG})

    entry = detect(repo, tmp_path, head_of(repo), runner=run_python_cli)

    assert tool_names(entry) == ["jest"]
    assert len(entry["tools"]) == 1


def test_should_leave_out_jest_whose_workspace_config_exists_only_on_the_branch_not_at_the_base_ref(tmp_path):
    repo = make_repo(tmp_path, {".jscpd.json": JSCPD_CONFIG})
    base_sha = head_of(repo)
    (repo / "core").mkdir()
    (repo / "core" / "jest.config.js").write_text(JEST_CONFIG)
    commit_all(repo, "branch adds a workspace jest config")

    entry = detect(repo, tmp_path, base_sha, runner=run_python_cli)

    assert tool_names(entry) == ["jscpd"]


def test_should_ignore_a_jest_config_that_sits_only_inside_node_modules(tmp_path):
    repo = make_repo(tmp_path, {"node_modules/some-package/jest.config.js": JEST_CONFIG})

    entry = detect(repo, tmp_path, head_of(repo), runner=run_python_cli)

    assert entry["tools"] == []


def test_should_not_list_a_non_jest_tool_whose_config_sits_only_in_a_subfolder(tmp_path):
    repo = make_repo(tmp_path, {"core/.jscpd.json": JSCPD_CONFIG, "core/.coveragerc": "[run]\n"})

    entry = detect(repo, tmp_path, head_of(repo), runner=run_python_cli)

    assert entry["tools"] == []


def test_should_list_no_tool_for_a_repo_whose_base_ref_has_only_an_eslint_config(tmp_path):
    repo = make_repo(tmp_path, {"eslint.config.js": ESLINT_CONFIG})

    entry = detect(repo, tmp_path, head_of(repo), runner=run_python_cli)

    assert entry["tools"] == []


def test_should_key_the_tool_map_by_repo_path_and_base_sha_rebuilding_it_when_the_base_sha_changes(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG})
    first_sha = head_of(repo)
    detect(repo, tmp_path, first_sha)
    (repo / ".jscpd.json").write_text(JSCPD_CONFIG)
    commit_all(repo, "add a jscpd config")
    second_sha = head_of(repo)

    detect(repo, tmp_path, second_sha)

    tool_map = read_map(tmp_path)
    repo_path = str(repo.resolve())
    assert sorted(tool_map) == sorted([f"{repo_path}@{first_sha}", f"{repo_path}@{second_sha}"])
    assert tool_names(tool_map[f"{repo_path}@{first_sha}"]) == ["jest"]
    assert tool_names(tool_map[f"{repo_path}@{second_sha}"]) == ["jest", "jscpd"]


def test_should_key_the_tool_map_by_the_same_sha_whether_the_base_is_given_as_a_ref_name_or_a_sha(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG})
    base_sha = head_of(repo)

    detect(repo, tmp_path, "HEAD")
    detect(repo, tmp_path, base_sha)

    assert list(read_map(tmp_path)) == [f"{repo.resolve()}@{base_sha}"]


def test_should_build_the_map_at_the_first_check_that_finds_it_missing_and_read_it_back_at_a_later_check_without_rebuilding(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG})
    base_sha = head_of(repo)
    map_path = tmp_path / f"quality-metrics_{SESSION_ID}.json"
    assert not map_path.exists()

    first_check_entry = detect(repo, tmp_path, base_sha)

    assert tool_names(first_check_entry) == ["jest"]
    assert map_path.exists()
    stored_key = f"{repo.resolve()}@{base_sha}"
    stored_entry = {"tools": [{"tool": "pytest-cov", "metric": "coverage", "config": ".coveragerc"}]}
    map_path.write_text(json.dumps({stored_key: stored_entry}))

    later_check_entry = detect(repo, tmp_path, base_sha)

    assert later_check_entry == stored_entry


def test_should_build_no_tool_map_for_a_run_where_no_check_needs_one(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG})
    rules = load_detector_rules(DETECTOR_RULES_PATH)

    LazyToolMap(repo, head_of(repo), rules, SESSION_ID, tmp_path)

    assert list(tmp_path.glob("quality-metrics_*.json")) == []


def test_should_record_a_deferred_tool_in_the_current_batchs_deferred_list(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG})
    base_sha = head_of(repo)
    detect(repo, tmp_path, base_sha)

    record_deferred_tool(repo, base_sha, "jest", SESSION_ID, tmp_path)

    batch_entry = read_map(tmp_path)[f"{repo.resolve()}@{base_sha}"]
    assert batch_entry["deferred"] == ["jest"]
    assert tool_names(batch_entry) == ["jest"]


def test_should_leave_no_temp_file_behind_when_the_map_write_fails_at_the_rename(tmp_path, monkeypatch):
    def fail_rename(*_):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_rename)

    with pytest.raises(OSError, match="disk full"):
        record_deferred_tool("/repo/under/test", "abc123", "jest", SESSION_ID, tmp_path)

    leftovers = [item.name for item in tmp_path.iterdir() if not item.name.endswith(".lock")]
    assert leftovers == []


def test_should_still_detect_the_repos_tools_and_keep_the_deferral_when_a_tool_is_deferred_before_the_map_is_built(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG})
    base_sha = head_of(repo)
    rules = load_detector_rules(DETECTOR_RULES_PATH)
    record_deferred_tool(repo, base_sha, "jscpd", SESSION_ID, tmp_path)

    entry = LazyToolMap(repo, base_sha, rules, SESSION_ID, tmp_path).entry()

    assert tool_names(entry) == ["jest"]
    assert entry["deferred"] == ["jscpd"]


WRITER_COUNT = 6
DEFERRALS_PER_WRITER = 25
REBUILDS_BY_BUILDER = 25

WRITER_PROGRAM = """
import sys
import time
from pathlib import Path

scripts_dir, go_file, repo, base_sha, session_id, map_dir, writer, count = sys.argv[1:]
sys.path.insert(0, scripts_dir)
from quality_metrics.tool_map import record_deferred_tool

while not Path(go_file).exists():
    time.sleep(0.001)
for number in range(int(count)):
    record_deferred_tool(repo, base_sha, f"tool-{writer}-{number}", session_id, Path(map_dir))
"""

BUILDER_PROGRAM = """
import sys
import time
from pathlib import Path

scripts_dir, go_file, repo, base_sha, session_id, map_dir, rules_path, count = sys.argv[1:]
sys.path.insert(0, scripts_dir)
from quality_metrics.tool_map import build_tool_map_entry, load_detector_rules

rules = load_detector_rules(rules_path)
while not Path(go_file).exists():
    time.sleep(0.001)
for _ in range(int(count)):
    build_tool_map_entry(repo, base_sha, rules, session_id, Path(map_dir))
"""


def start_process(program, *args):
    return subprocess.Popen(
        [sys.executable, "-c", program, str(SCRIPTS_DIR), *map(str, args)],
        env=GIT_ENV, stderr=subprocess.PIPE, text=True,
    )


def count_partial_map_reads_until_done(processes, map_dir):
    partial_reads = 0
    while any(process.poll() is None for process in processes):
        try:
            read_map(map_dir)
        except json.JSONDecodeError:
            partial_reads += 1
    return partial_reads


def deferred_tool_names():
    return [
        f"tool-{writer}-{number}"
        for writer in range(WRITER_COUNT)
        for number in range(DEFERRALS_PER_WRITER)
    ]


def test_should_land_both_concurrent_writers_deferred_entries_and_never_show_a_reader_a_partial_map_file(tmp_path):
    repo = make_repo(tmp_path, {"jest.config.js": JEST_CONFIG})
    base_sha = head_of(repo)
    detect(repo, tmp_path, base_sha)
    go_file = tmp_path / "go"
    shared = [go_file, repo, base_sha, SESSION_ID, tmp_path]
    writers = [
        start_process(WRITER_PROGRAM, *shared, writer, DEFERRALS_PER_WRITER)
        for writer in range(WRITER_COUNT)
    ]
    builder = start_process(BUILDER_PROGRAM, *shared, DETECTOR_RULES_PATH, REBUILDS_BY_BUILDER)
    processes = [*writers, builder]

    go_file.write_text("go")
    partial_reads = count_partial_map_reads_until_done(processes, tmp_path)
    errors = [process.communicate()[1] for process in processes]

    assert errors == [""] * len(processes)
    assert partial_reads == 0
    expected = sorted(deferred_tool_names())
    batch_entry = read_map(tmp_path)[f"{repo.resolve()}@{base_sha}"]
    assert sorted(batch_entry["deferred"]) == expected
    assert tool_names(batch_entry) == ["jest"]

