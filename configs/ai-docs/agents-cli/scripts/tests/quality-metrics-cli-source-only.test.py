"""`--source-only`, the quality-gate and PR measurement of a
pinned diff: every declared metric runs except mutation, and
coverage and CRAP run only on an imported LCOV report.

A tool that is missing, crashes or times out must fail the
run with a pessimistic record, never pass silently or stop
the run unmeasured.

Usage:
  ./run-tests.py <this file>
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_dependencies_support import (
    DECLARED_LAYERS,
    DOMAIN_ORDER_READING_DB,
    DOMAIN_ORDER_WITHOUT_DB,
    INFRA_DB,
    write_layers,
)
from quality_metrics_duplication_support import COSTING, PRICING
from quality_metrics_support import (
    SCRIPTS_DIR,
    commit_all,
    head_of,
    install_stub_tool,
    make_changed_repo,
    make_repo,
    run_measure_in_process,
    stubbed_env,
)

EXIT_VIOLATION = 1

ONE_PARAMETER_PYTHON = (
    "def apply_discount(total):\n"
    "    return total - total * 0.1\n"
)
SIX_PARAMETER_PYTHON = (
    "def apply_discount(total, rate, coupon, region, season, channel):\n"
    "    return total - total * rate\n"
)

PYTHON_DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md]
per_unit: []
languages:
  python:
    extensions: [.py]
    metrics: [{metrics}]
"""

TWO_LANGUAGE_DECLARATION = PYTHON_DECLARATION + """\
  js:
    extensions: [.js]
    metrics: [dependency_direction]
"""

GARBAGE_OUTPUT_STUB = "#!/bin/sh\necho 'Segmentation fault' >&2\nexit 99\n"

# A well-formed dependency-cruiser report that cruised no
# module, as when it cannot resolve the files it was pointed at.
NOTHING_CRUISED_STUB = (
    "#!/bin/sh\necho '{\"modules\": [], \"summary\": {\"violations\": []}}'\n"
)


def write_declaration(tmp_path, text):
    path = tmp_path / "quality-metrics.yaml"
    path.write_text(text)
    return path


def measure_branch(repo, declaration_path, base, *extra):
    result = run_measure_in_process(
        repo, declaration_path, "--diff", f"{base}...HEAD", "--source-only", *extra,
        env=stubbed_env(),
    )
    return result, json.loads(result.stdout or "{}")


@pytest.mark.parametrize("base_revision", ["full SHA", "HEAD~1"])
def test_should_pin_the_diff_and_measure_touched_source_when_launched_from_a_subdirectory(
    tmp_path, base_revision,
):
    repo, base = make_changed_repo(
        tmp_path, {"src/cart.py": ONE_PARAMETER_PYTHON},
        {"src/cart.py": SIX_PARAMETER_PYTHON}, "add discount parameters",
    )
    launch_dir = repo / "src"
    declaration_path = write_declaration(launch_dir, PYTHON_DECLARATION.format(metrics="parameters"))
    revision = base if base_revision == "full SHA" else base_revision

    result, report = measure_branch(launch_dir, declaration_path.name, revision)

    assert result.returncode == EXIT_VIOLATION, result.stderr
    assert report["report_inputs"]["base"] == base
    assert report["report_inputs"]["head"] == head_of(repo)
    assert report["report_inputs"]["checkout"] == str(repo.resolve())
    assert [(item["metric"], item["file"], item["value"]) for item in report["measurements"]] == [
        ("parameters", "src/cart.py", 6)
    ]


def test_should_report_the_failed_revision_lookup_for_an_unknown_head_commit(tmp_path):
    repo = make_repo(tmp_path, {"src/cart.py": ONE_PARAMETER_PYTHON})
    declaration_path = write_declaration(tmp_path, PYTHON_DECLARATION.format(metrics="parameters"))
    unknown_head = "0" * 40

    result = run_measure_in_process(
        repo, declaration_path, "--diff", f"{head_of(repo)}...{unknown_head}",
        "--source-only", env=stubbed_env(),
    )

    assert result.returncode == 2, result.stderr
    assert f"git rev-parse --verify --end-of-options {unknown_head}^{{commit}} failed:" in result.stderr


@pytest.mark.parametrize("commit_lines", ["a" * 40, "a" * 40 + "\ninvalid"])
def test_should_reject_incomplete_or_invalid_git_revision_output(monkeypatch, commit_lines):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    from quality_metrics import touched

    monkeypatch.setattr(touched, "_git", lambda *args: f"{Path.cwd()}\n{commit_lines}\n")

    assert touched.repo_root_and_pinned_refs(("HEAD", "HEAD")) is None


def test_should_measure_every_declared_metric_of_the_pinned_head_but_coverage_crap_and_mutation_without_lcov(
    tmp_path,
):
    declaration_path = write_declaration(tmp_path, PYTHON_DECLARATION.format(
        metrics="parameters, coverage, crap, code_duplication, dependency_direction",
    ))
    repo = make_repo(tmp_path, {"src/cart.py": ONE_PARAMETER_PYTHON, "src/pricing.py": PRICING})
    base = head_of(repo)
    (repo / "src/cart.py").write_text(SIX_PARAMETER_PYTHON)
    (repo / "src/costing.py").write_text(COSTING)
    commit_all(repo, "add discount parameters and a costing copy of pricing")
    (repo / "src/cart.py").write_text(ONE_PARAMETER_PYTHON)

    result, report = measure_branch(repo, declaration_path, base)

    assert result.returncode == EXIT_VIOLATION, result.stderr
    assert [(item["metric"], item["value"]) for item in report["violations"]] == [("parameters", 6)]
    assert [(item["metric"], item["file"]) for item in report["duplication_candidates"]] == [
        ("code_duplication", "src/costing.py")
    ]
    assert {(item["metric"], item["file"]) for item in report["not_applicable"]} == {
        ("dependency_direction", "src/cart.py"), ("dependency_direction", "src/costing.py"),
    }
    assert report["omitted_measurements"] == ["coverage", "crap", "mutation"]


def test_should_flag_a_domain_to_infra_import_against_the_layer_map_passed_with_layers(tmp_path):
    declaration_path = write_declaration(
        tmp_path, TWO_LANGUAGE_DECLARATION.format(metrics="parameters")
    )
    repo = make_repo(tmp_path, {
        "domain/order.js": DOMAIN_ORDER_WITHOUT_DB, "infra/db.js": INFRA_DB,
    })
    base = head_of(repo)
    (repo / "domain/order.js").write_text(DOMAIN_ORDER_READING_DB)
    commit_all(repo, "let the domain order save through the db")

    result, report = measure_branch(
        repo, declaration_path, base, "--layers", write_layers(tmp_path, DECLARED_LAYERS),
    )

    assert result.returncode == EXIT_VIOLATION, result.stderr
    assert [(item["metric"], item["kind"], item["file"]) for item in report["violations"]] == [
        ("dependency_direction", "layer", "domain/order.js")
    ]
    assert report["holds_commit"] is True


def touch_the_order_module(tmp_path):
    """A JS repo whose branch edits one order module that sits
    in no import cycle; returns the repo and its base."""
    return make_changed_repo(
        tmp_path, {"domain/order.js": DOMAIN_ORDER_WITHOUT_DB, "infra/db.js": INFRA_DB},
        {"domain/order.js": DOMAIN_ORDER_WITHOUT_DB + "\nmodule.exports.RETRY_LIMIT = 3;\n"},
        "add a retry limit to the order",
    )


def test_should_list_dependency_direction_as_measured_clean_for_a_changed_file_in_no_cycle_without_a_layer_map(
    tmp_path,
):
    declaration_path = write_declaration(
        tmp_path, TWO_LANGUAGE_DECLARATION.format(metrics="parameters")
    )
    repo, base = touch_the_order_module(tmp_path)

    result, report = measure_branch(repo, declaration_path, base)

    assert result.returncode == 0, result.stderr
    assert [
        (item["file"], item["value"], item["limit"])
        for item in report["measurements"] if item["metric"] == "dependency_direction"
    ] == [("domain/order.js", 0, 0)]


def test_should_fail_dependency_direction_for_a_changed_file_dependency_cruiser_never_cruised(
    tmp_path, monkeypatch
):
    install_stub_tool(tmp_path, monkeypatch, "depcruise", NOTHING_CRUISED_STUB)
    declaration_path = write_declaration(
        tmp_path, TWO_LANGUAGE_DECLARATION.format(metrics="parameters")
    )
    repo, base = touch_the_order_module(tmp_path)

    result, report = measure_branch(repo, declaration_path, base)

    assert result.returncode == EXIT_VIOLATION, result.stderr
    assert [
        (item["metric"], item["file"], item["pessimistic"]) for item in report["violations"]
    ] == [("dependency_direction", "domain/order.js", True)]


def test_should_fail_with_a_pessimistic_record_for_each_metric_whose_tool_crashed_instead_of_stopping_unmeasured(
    tmp_path, monkeypatch
):
    for tool in ("jscpd", "uvx", "depcruise"):
        install_stub_tool(tmp_path, monkeypatch, tool, GARBAGE_OUTPUT_STUB)
    declaration_path = write_declaration(tmp_path, TWO_LANGUAGE_DECLARATION.format(
        metrics="parameters, code_duplication, unused_code, dead_code",
    ))
    repo = make_repo(tmp_path, {
        "src/cart.py": ONE_PARAMETER_PYTHON, "web/order.js": DOMAIN_ORDER_WITHOUT_DB,
    })
    base = head_of(repo)
    (repo / "src/cart.py").write_text(ONE_PARAMETER_PYTHON + "\n\nRETRIES = 3\n")
    (repo / "web/order.js").write_text(DOMAIN_ORDER_WITHOUT_DB + "\nexport const RETRY_LIMIT = 3;\n")
    commit_all(repo, "touch the cart and the order")

    result, report = measure_branch(repo, declaration_path, base)

    assert result.returncode == EXIT_VIOLATION, result.stderr
    flagged = report["violations"] + report["duplication_candidates"]
    assert {(item["metric"], item["pessimistic"]) for item in flagged} == {
        ("code_duplication", True), ("unused_code", True),
        ("dead_code", True), ("dependency_direction", True),
    }
    assert report["holds_commit"] is False
