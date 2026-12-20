"""A Bash script's top-level code - every statement outside a
function - is measured as one unit named `<main>`, so a change
there can never vanish from the CRAP and size sections."""

import importlib
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_functions_support import measured_functions, violation_summary
from quality_metrics_support import head_of, make_repo, measure_report

crap = importlib.import_module("quality_metrics.crap")
functions = importlib.import_module("quality_metrics.functions")

# Bash declares no coverage metric, so CRAP scores at full
# coverage and equals the complexity shellmetrics reads.
BASH_DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md]
per_unit: [crap, size]
languages:
  bash:
    extensions: [.sh]
    metrics: [crap, size]
"""

TOP_LEVEL_MAIN = "<main>"

# 17 one-line `if` statements give the top level complexity 18,
# above the CRAP limit of 16.
TOP_LEVEL_BRANCHES = 17
TOP_LEVEL_COMPLEXITY = TOP_LEVEL_BRANCHES + 1

# Lines 2-4 hold the function; the top-level `if` statements
# start at line 5.
FIRST_TOP_LEVEL_LINE = 5


def deploy_script(greeting="hello", first_target="deploy_1"):
    lines = ["#!/bin/bash", "greet() {", f'  echo "{greeting} $1"', "}"]
    lines += [
        f'if [ "$1" = "{first_target if number == 1 else f"deploy_{number}"}" ]; '
        f"then echo {number}; fi"
        for number in range(1, TOP_LEVEL_BRANCHES + 1)
    ]
    return "\n".join(lines) + "\n"


def report_after_edit(tmp_path, edited_script):
    repo = make_repo(tmp_path, {"deploy.sh": deploy_script()})
    base = head_of(repo)
    (repo / "deploy.sh").write_text(edited_script)
    declaration_path = tmp_path / "quality-metrics.yaml"
    declaration_path.write_text(BASH_DECLARATION)
    return measure_report(repo, declaration_path, "--per-unit", "--base", base)


class TestTopLevelCrap:
    def test_should_flag_complex_top_level_code_when_only_its_lines_changed(self, tmp_path):
        report = report_after_edit(tmp_path, deploy_script(first_target="deploy_first"))

        assert violation_summary(report) == [
            (TOP_LEVEL_MAIN, "crap", TOP_LEVEL_COMPLEXITY, crap.CRAP_LIMIT)
        ]

    def test_should_report_the_top_level_unit_at_its_first_statement_line(self, tmp_path):
        report = report_after_edit(tmp_path, deploy_script(first_target="deploy_first"))

        assert [
            item["line"] for item in report["measurements"]
            if item["metric"] == "crap"
        ] == [FIRST_TOP_LEVEL_LINE]

    def test_should_leave_the_top_level_unmeasured_when_only_a_function_body_changed(
        self, tmp_path
    ):
        report = report_after_edit(tmp_path, deploy_script(greeting="welcome"))

        assert measured_functions(report, "crap") == ["greet"]


class TestTopLevelSize:
    def test_should_hold_top_level_code_to_the_file_length_limit_only_never_the_function_one(
        self, tmp_path
    ):
        report = report_after_edit(tmp_path, deploy_script(first_target="deploy_first"))

        assert measured_functions(report, "size") == []
        assert [
            item["file"] for item in report["measurements"]
            if item["metric"] == "size" and item["scope"] == "file"
        ] == ["deploy.sh"]


class TestTopLevelCoverage:
    def test_should_read_top_level_coverage_from_top_level_lines_only_never_a_function_between_them(
        self, tmp_path
    ):
        # Top-level line 2 ran and line 6 did not; the
        # function on lines 3-5 ran in full, and must not
        # lift the top level's coverage above one in two.
        script = tmp_path / "release.sh"
        script.write_text(
            "#!/bin/bash\n"
            'if [ -n "$1" ]; then echo start; fi\n'
            "greet() {\n"
            '  echo "hello $1"\n'
            "}\n"
            'if [ -z "$1" ]; then echo stop; fi\n'
        )
        line_hits = {2: 1, 3: 1, 4: 1, 5: 1, 6: 0}

        (top_level,) = [
            measure_ for measure_ in functions.measure_functions(script, "bash")
            if measure_.name == TOP_LEVEL_MAIN
        ]

        assert crap.function_coverage(top_level, line_hits) == 0.5
