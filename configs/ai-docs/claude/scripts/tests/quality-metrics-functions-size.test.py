import importlib
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_functions_support import (
    PACKAGE_LINE, bash_function_with_statements, go_function_with_lines,
    go_function_with_parameters, measured_functions, violation_summary,
    write_declaration,
)
from quality_metrics_support import head_of, make_repo, measure_report

TYPESCRIPT_DECLARATION = """\
excluded_paths: [dist/]
ignored_extensions: [.md, .txt, .json, .yaml, .yml, .toml]
per_unit: [size]
languages:
  ts:
    extensions: [.ts]
    metrics: [size]
"""

# One line past the 256-line test function limit: lizard counts
# a callback's opening line and its closing `});` with its body.
OVER_TEST_FUNCTION_LIMIT = 257
BODY_STATEMENTS_OVER_LIMIT = OVER_TEST_FUNCTION_LIMIT - 2


def write_typescript_declaration(tmp_path):
    path = tmp_path / "quality-metrics.yaml"
    path.write_text(TYPESCRIPT_DECLARATION)
    return path


def spec_with_callbacks(heads):
    """A spec whose callbacks each open with one of `heads` and
    span 257 lines from their last head line.

    Returns the text and that last head line of each callback,
    which is the line lizard starts the function on.
    """
    lines = []
    start_lines = []
    for head in heads:
        lines += head.split("\n")
        start_lines.append(len(lines))
        lines += [
            f"  expect(total).toBe({number});" for number in range(BODY_STATEMENTS_OVER_LIMIT)
        ]
        lines.append("});")
    return "\n".join(lines) + "\n", start_lines


def measure_spec(tmp_path, text):
    repo = make_repo(tmp_path, {"cart.spec.ts": ""})
    (repo / "cart.spec.ts").write_text(text)
    return measure_report(
        repo, write_typescript_declaration(tmp_path), "--per-unit", "--files", "cart.spec.ts"
    )


class TestSizeOfJestCallbacks:
    def test_should_measure_no_size_for_a_describe_callback_whatever_form_its_call_takes(
        self, tmp_path
    ):
        text, _ = spec_with_callbacks([
            "describe('cart totals', () => {",
            'describe("cart totals", function () {',
            "describe.each(carts)('cart %s', (cart) => {",
            "describe.each([\n  ['empty'],\n  ['full'],\n])('cart %s', (cart) => {",
            "describe.skip('cart totals', () => {",
            "describe.only('cart totals', () => {",
            "describe(\n  'cart totals when the coupon expired before checkout',\n  () => {",
            "describe(\n  'cart totals when the coupon expired before checkout', () => {",
        ])

        report = measure_spec(tmp_path, text)

        assert [
            item["line"] for item in report["measurements"]
            if item["metric"] == "size" and item["scope"] == "function"
        ] == []

    def test_should_still_flag_an_it_a_test_a_hook_and_a_helper_over_256_lines_inside_a_describe(
        self, tmp_path
    ):
        cases, start_lines = spec_with_callbacks([
            "  it('sums every line', () => {",
            "  test('sums every line', async () => {",
            "  it(\n    'sums every line when the coupon expired before checkout',\n    async () => {",
            "  beforeEach(() => {",
            "  const buildCart = () => {",
        ])
        describe_line = "describe('cart totals', () => {\n"

        report = measure_spec(tmp_path, describe_line + cases + "});\n")

        assert sorted(
            (item["line"], item["value"], item["limit"]) for item in report["violations"]
            if item["scope"] == "function"
        ) == [(line + 1, OVER_TEST_FUNCTION_LIMIT, 256) for line in start_lines]

    def test_should_count_a_describe_callback_lines_in_the_spec_file_length(self, tmp_path):
        text, _ = spec_with_callbacks(["describe('cart totals', () => {"])

        report = measure_spec(tmp_path, text)

        assert [
            (item["value"], item["limit"]) for item in report["measurements"]
            if item["scope"] == "file"
        ] == [(OVER_TEST_FUNCTION_LIMIT, 2048)]


class TestSizeLimits:
    def test_should_pass_64_lines_and_5_parameters_and_flag_65_lines_and_6_parameters(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {"report.go": PACKAGE_LINE})
        functions_text = "".join(
            [
                go_function_with_lines("lines_64", 64),
                go_function_with_lines("lines_65", 65),
                go_function_with_parameters("parameters_5", 5),
                go_function_with_parameters("parameters_6", 6),
            ]
        )
        (repo / "report.go").write_text(PACKAGE_LINE + functions_text)
        declaration_path = write_declaration(tmp_path, ["size", "parameters"])

        function_report = measure_report(repo, declaration_path, "--per-unit")

        function_violations = [
            entry for entry in violation_summary(function_report) if entry[0] is not None
        ]
        assert function_violations == [
            ("lines_65", "size", 65, 64),
            ("parameters_6", "parameters", 6, 5),
        ]

    def test_should_pass_256_lines_and_flag_257_lines_in_a_test_file_while_code_keeps_64(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {"report.go": PACKAGE_LINE, "report_test.go": PACKAGE_LINE})
        (repo / "report.go").write_text(PACKAGE_LINE + go_function_with_lines("code_65", 65))
        (repo / "report_test.go").write_text(
            PACKAGE_LINE
            + go_function_with_lines("test_256", 256)
            + go_function_with_lines("test_257", 257)
        )
        declaration_path = write_declaration(tmp_path, ["size"])

        function_report = measure_report(repo, declaration_path, "--per-unit")

        function_violations = [
            entry for entry in violation_summary(function_report) if entry[0] is not None
        ]
        assert function_violations == [
            ("code_65", "size", 65, 64),
            ("test_257", "size", 257, 256),
        ]

    def test_should_pass_a_512_line_file_and_flag_a_513_line_file(self, tmp_path):
        repo = make_repo(tmp_path, {"report.go": PACKAGE_LINE})
        file_at_limit = PACKAGE_LINE + "// header comment\n\n" + "".join(
            f"var at_limit_{number} = {number}\n" for number in range(1, 512)
        )
        file_over_limit = PACKAGE_LINE + "".join(
            f"var over_limit_{number} = {number}\n" for number in range(1, 513)
        )
        (repo / "at_limit.go").write_text(file_at_limit)
        (repo / "over_limit.go").write_text(file_over_limit)
        declaration_path = write_declaration(tmp_path, ["size"])

        file_report = measure_report(repo, declaration_path, "--files", "at_limit.go", "over_limit.go")

        assert [
            (item["file"], item["value"], item["limit"])
            for item in file_report["violations"]
        ] == [("over_limit.go", 513, 512)]
        assert [
            item["value"] for item in file_report["measurements"] if item["file"] == "at_limit.go"
        ] == [512]

    def test_should_pass_a_2048_line_test_file_and_flag_a_2049_line_test_file_but_keep_512_for_code(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {"report.go": PACKAGE_LINE})
        (repo / "at_limit_test.go").write_text(
            PACKAGE_LINE + "".join(f"var at_limit_{n} = {n}\n" for n in range(1, 2048))
        )
        (repo / "over_limit_test.go").write_text(
            PACKAGE_LINE + "".join(f"var over_limit_{n} = {n}\n" for n in range(1, 2049))
        )
        (repo / "code_over_limit.go").write_text(
            PACKAGE_LINE + "".join(f"var code_{n} = {n}\n" for n in range(1, 513))
        )
        declaration_path = write_declaration(tmp_path, ["size"])

        file_report = measure_report(
            repo, declaration_path, "--files",
            "at_limit_test.go", "over_limit_test.go", "code_over_limit.go",
        )

        assert [
            (item["file"], item["value"], item["limit"])
            for item in file_report["violations"]
        ] == [("over_limit_test.go", 2049, 2048), ("code_over_limit.go", 513, 512)]
        assert [
            item["value"] for item in file_report["measurements"] if item["file"] == "at_limit_test.go"
        ] == [2048]

    def test_should_count_html_and_css_size_as_non_blank_non_comment_lines(self, tmp_path):
        repo = make_repo(tmp_path, {"README.txt": "base\n"})
        css_filler = "\n/* one-line comment */\n/* multi-line\n   comment */\n\n"
        html_filler = "\n<!-- one-line comment -->\n<!-- multi-line\n     comment -->\n\n"
        (repo / "at_limit.css").write_text(
            css_filler + "".join(f".rule-{n} {{ color: red; }}\n" for n in range(512))
        )
        (repo / "over_limit.css").write_text(
            css_filler + "".join(f".rule-{n} {{ color: red; }}\n" for n in range(513))
        )
        (repo / "at_limit.html").write_text(
            html_filler + "".join(f"<p>paragraph {n}</p>\n" for n in range(512))
        )
        (repo / "over_limit.html").write_text(
            html_filler + "".join(f"<p>paragraph {n}</p>\n" for n in range(513))
        )
        declaration_path = write_declaration(tmp_path, ["size"])
        names = ["at_limit.css", "over_limit.css", "at_limit.html", "over_limit.html"]

        report = measure_report(repo, declaration_path, "--files", *names)

        assert {item["file"]: item["value"] for item in report["measurements"]} == {
            "at_limit.css": 512,
            "over_limit.css": 513,
            "at_limit.html": 512,
            "over_limit.html": 513,
        }
        assert sorted(item["file"] for item in report["violations"]) == [
            "over_limit.css",
            "over_limit.html",
        ]

    def test_should_not_count_scss_double_slash_comment_lines_but_keep_slashes_in_urls_and_strings(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {"README.txt": "base\n"})
        scss_text = (
            "// first comment\n"
            ".a { color: red; }\n"
            "// second comment\n"
            "// third comment\n"
            ".b { color: blue; } // trailing comment\n"
            '.c { content: "// not a comment"; }\n'
            ".d { background: url(http://x/y.png); }\n"
        )
        (repo / "styles.scss").write_text(scss_text)
        (repo / "plain.css").write_text(
            "// not a comment in css\n.a { color: red; }\n"
        )
        declaration_path = write_declaration(tmp_path, ["size"])
        declaration_path.write_text(
            declaration_path.read_text().replace("[.css]", "[.css, .scss]")
        )

        report = measure_report(
            repo, declaration_path, "--files", "styles.scss", "plain.css"
        )

        assert {item["file"]: item["value"] for item in report["measurements"]} == {
            "styles.scss": 4,
            "plain.css": 2,
        }


class TestBashComplexity:
    def test_should_pin_the_complexity_shellmetrics_reads_for_a_bash_function_holding_a_case_statement(
        self, tmp_path
    ):
        # shellmetrics counts a four-branch case as 3 added
        # paths, so it reads complexity 4 where a hand count
        # of 1 + 4 branches gives 5.
        script = tmp_path / "pick.sh"
        script.write_text(
            'pick() {\n  case "$1" in\n    a) echo a ;;\n    b) echo b ;;\n'
            "    c) echo c ;;\n    *) echo other ;;\n  esac\n}\n"
        )
        functions = importlib.import_module("quality_metrics.functions")

        measures = functions.measure_functions(script, "bash")

        assert {measure_.name: measure_.complexity for measure_ in measures} == {"pick": 4}


class TestBashSize:
    def test_should_count_a_touched_bash_function_in_logical_lines_whatever_braces_its_heredoc_and_strings_hold(
        self, tmp_path
    ):
        repo = make_repo(
            tmp_path,
            {
                "report.sh": bash_function_with_statements("untouched_big", 70)
                + bash_function_with_statements("with_heredoc", 65, with_heredoc=True)
            },
        )
        base = head_of(repo)
        edited_tail = (
            bash_function_with_statements("with_heredoc", 65, with_heredoc=True)
            .replace("total + 29", "total + 290")
        )
        (repo / "report.sh").write_text(
            bash_function_with_statements("untouched_big", 70)
            + edited_tail
            + bash_function_with_statements("statements_64", 64)
        )
        declaration_path = write_declaration(tmp_path, ["size"])

        report = measure_report(repo, declaration_path, "--per-unit", "--base", base)

        assert measured_functions(report, "size") == ["statements_64", "with_heredoc"]
        assert violation_summary(report) == [("with_heredoc", "size", 65, 64)]

    def test_should_count_a_bash_file_in_logical_lines_and_flag_513_but_not_512(self, tmp_path):
        repo = make_repo(tmp_path, {"README.txt": "base\n"})
        header = "#!/bin/bash\n# header comment\n\n"
        (repo / "at_limit.sh").write_text(
            header + "".join(f"value_{number}={number}\n" for number in range(512))
        )
        (repo / "over_limit.sh").write_text(
            header + "".join(f"value_{number}={number}\n" for number in range(513))
        )
        declaration_path = write_declaration(tmp_path, ["size"])

        report = measure_report(repo, declaration_path, "--files", "at_limit.sh", "over_limit.sh")

        assert {item["file"]: item["value"] for item in report["measurements"]} == {
            "at_limit.sh": 512,
            "over_limit.sh": 513,
        }
        assert [item["file"] for item in report["violations"]] == ["over_limit.sh"]
