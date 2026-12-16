import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comment_checker_support import AGGREGATOR, SHEBANG, checker as checker, lines, read


def test_report_the_over_cap_line_of_a_line_comment(checker):
    file = checker.put(
        "settings.jsonc", lines("{", f"  // {AGGREGATOR}", '  "billedUnits": 1', "}")
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_report_the_over_cap_line_of_a_block_comment(checker):
    file = checker.put(
        "block.jsonc", lines("{", f"  /* {AGGREGATOR} */", '  "billedUnits": 1', "}")
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_read_no_comment_out_of_a_url_held_in_a_string_value(checker):
    file = checker.put(
        "url.jsonc",
        lines(
            "{",
            '  "aggregatorEndpoint": "http://example.com/collapse/records/into/one/billed/unit"',
            "}",
        ),
    )
    assert "WIDTH" not in checker.check(file).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_string_value(checker):
    file = checker.put(
        "url-exit.jsonc",
        lines(
            "{",
            '  "aggregatorEndpoint": "http://example.com/collapse/records/into/one/billed/unit"',
            "}",
        ),
    )
    assert checker.check(file).status == 0


def raw_string_file(checker):
    return checker.put(
        "raw.go",
        lines(
            "package billing",
            "",
            "var trimPathList = `${PATH//:/ } one entry per word, padded past the cap`",
        ),
    )


def test_report_the_over_cap_line_of_a_line_comment_in_go(checker):
    file = checker.put(
        "aggregate.go",
        lines("package billing", "", f"// {AGGREGATOR}", "const BilledUnits = 1"),
    )
    assert "WIDTH 3:" in checker.check(file).out


def test_report_the_over_cap_line_of_a_block_comment_in_go(checker):
    file = checker.put(
        "block.go",
        lines("package billing", "", f"/* {AGGREGATOR} */", "const BilledUnits = 1"),
    )
    assert "WIDTH 3:" in checker.check(file).out


def test_read_no_comment_out_of_a_url_held_in_an_interpreted_string(checker):
    file = checker.put(
        "url.go",
        lines(
            "package billing",
            "",
            'var aggregatorEndpoint = "http://example.com/collapse/records/into/one"',
        ),
    )
    assert "WIDTH" not in checker.check(file).out


def test_exit_0_on_a_file_whose_only_long_line_is_an_interpreted_string(checker):
    file = checker.put(
        "url-exit.go",
        lines(
            "package billing",
            "",
            'var aggregatorEndpoint = "http://example.com/collapse/records/into/one"',
        ),
    )
    assert checker.check(file).status == 0


def test_still_report_the_comment_that_follows_a_rune_literal_holding_a_slash(checker):
    file = checker.put(
        "rune.go",
        lines(
            "package billing",
            "",
            "const pathSeparator = '/'",
            "",
            f"// {AGGREGATOR}",
            "const BilledUnits = 1",
        ),
    )
    assert "WIDTH 5:" in checker.check(file).out


def test_read_no_comment_out_of_a_shell_substitution_held_in_a_raw_string(checker):
    assert "WIDTH" not in checker.check(raw_string_file(checker)).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_raw_string(checker):
    assert checker.check(raw_string_file(checker)).status == 0


def block_scalar_file(checker):
    return checker.put(
        "script.yaml", lines("script: |", f"  # {AGGREGATOR}", "  echo hi")
    )


def quoted_scalar_file(checker, name, quote):
    return checker.put(
        name,
        lines(
            "billing:",
            f"  summary: {quote}collapse the records # into a single billed unit now{quote}",
        ),
    )


def test_report_the_over_cap_line_of_a_line_comment_in_yaml(checker):
    file = checker.put(
        "billing.yaml", lines("billing:", f"  # {AGGREGATOR}", "  units: 1")
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_read_no_comment_out_of_a_block_scalar_body(checker):
    assert "WIDTH" not in checker.check(block_scalar_file(checker)).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_block_scalar_body(checker):
    assert checker.check(block_scalar_file(checker)).status == 0


def test_resume_reporting_once_the_block_scalar_body_dedents(checker):
    file = checker.put(
        "steps.yml",
        lines(
            "steps:",
            "  - run: |-",
            f"      # {AGGREGATOR}",
            "    name: step one",
            f"# {AGGREGATOR}",
        ),
    )
    output = checker.check(file).out
    assert "WIDTH 5:" in output
    assert "WIDTH 3" not in output


def test_read_no_comment_out_of_a_double_quoted_scalar(checker):
    file = quoted_scalar_file(checker, "double.yaml", '"')
    assert "WIDTH" not in checker.check(file).out


def test_read_no_comment_out_of_a_single_quoted_scalar(checker):
    file = quoted_scalar_file(checker, "single.yml", "'")
    assert "WIDTH" not in checker.check(file).out


def test_read_no_comment_out_of_a_hash_inside_a_plain_word(checker):
    file = checker.put(
        "color.yaml",
        lines(
            "theme:",
            "  color: red#ff0000 padded out well past the sixty-four char cap here",
        ),
    )
    assert "WIDTH" not in checker.check(file).out


def regex_file(checker):
    return checker.put(
        "match.awk",
        lines('$0 ~ /a#b/ { print "collapse the records into a single billed unit" }'),
    )


def test_report_the_over_cap_line_of_a_line_comment_in_awk(checker):
    file = checker.put(
        "tally.awk", lines("BEGIN {", f"  # {AGGREGATOR}", "  n = 1", "}")
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_read_no_comment_out_of_a_regex_literal_after_a_match_operator(checker):
    assert "WIDTH" not in checker.check(regex_file(checker)).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_regex_literal(checker):
    assert checker.check(regex_file(checker)).status == 0


def test_read_no_comment_out_of_a_regex_literal_opening_a_line(checker):
    file = checker.put(
        "pattern.awk",
        lines('/a#b/ { print "collapse the many records into a single billed unit" }'),
    )
    assert "WIDTH" not in checker.check(file).out


def test_still_report_the_comment_that_follows_a_division(checker):
    file = checker.put(
        "ratio.awk",
        lines(
            "{ print total / 2 }  # collapse the records into one billed unit / tally"
        ),
    )
    assert "WIDTH 1:" in checker.check(file).out


def test_read_no_comment_out_of_a_double_quoted_string(checker):
    file = checker.put(
        "sep.awk",
        lines(
            'BEGIN { sep = "#"; print "collapse the records into a single billed unit" }'
        ),
    )
    assert "WIDTH" not in checker.check(file).out


def heredoc_file(checker):
    return checker.put(
        "instance.tf",
        lines(
            'resource "aws_instance" "web" {',
            "  user_data = <<-EOF",
            f"    # {AGGREGATOR}",
            "    echo hi",
            "  EOF",
            "}",
        ),
    )


def test_report_the_over_cap_line_of_a_hash_line_comment(checker):
    file = checker.put(
        "hash.tf",
        lines(
            'resource "aws_instance" "web" {', f"  # {AGGREGATOR}", "  count = 1", "}"
        ),
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_report_the_over_cap_line_of_a_slash_line_comment(checker):
    file = checker.put(
        "slash.tf",
        lines(
            'resource "aws_instance" "web" {', f"  // {AGGREGATOR}", "  count = 1", "}"
        ),
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_report_the_over_cap_line_of_a_block_comment_in_terraform(checker):
    file = checker.put(
        "block.tfvars",
        lines("locals = {", f"  /* {AGGREGATOR} */", "  count = 1", "}"),
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_read_no_comment_out_of_an_indented_heredoc_body(checker):
    assert "WIDTH" not in checker.check(heredoc_file(checker)).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_heredoc_body(checker):
    assert checker.check(heredoc_file(checker)).status == 0


def test_resume_reporting_once_the_heredoc_terminator_is_reached(checker):
    file = checker.put(
        "resume.tf",
        lines(
            'resource "aws_instance" "web" {',
            "  user_data = <<EOF",
            f"# {AGGREGATOR}",
            "EOF",
            f"  # {AGGREGATOR}",
            "}",
        ),
    )
    output = checker.check(file).out
    assert "WIDTH 5:" in output
    assert "WIDTH 3" not in output


def test_read_no_comment_out_of_an_interpolated_string(checker):
    file = checker.put(
        "url.tf",
        lines(
            "locals = {",
            '  endpoint = "http://example.com/collapse/records/${var.name}/one#unit"',
            "}",
        ),
    )
    assert "WIDTH" not in checker.check(file).out


def test_read_no_comment_out_of_a_string_holding_an_escaped_quote(checker):
    file = checker.put(
        "escape.tf",
        lines(
            "locals = {",
            '  message = "a quoted \\" tail padded past the cap # not a comment"',
            "}",
        ),
    )
    assert "WIDTH" not in checker.check(file).out


LIMITS_URL = "https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/cloudwatch_limits_cwl.html"
DIMENSIONS_URL = (
    "https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/"
    "FilterAndPatternSyntaxForMetricFilters.html#logs-metric-filters-dimensions"
)


def slash_citation(checker):
    return checker.put(
        "citation.ts",
        lines(
            "// The filter takes at most 3 dimensions:",
            f"// {DIMENSIONS_URL}",
            "//",
            "// The key id is used, never the key value.",
            "const keyField = 2;",
        ),
    )


def test_report_nothing_on_terraform_comments_citing_aws_docs_on_their_own_lines(
    checker,
):
    file = checker.put(
        "alarms.tf",
        lines(
            "# A log group takes at most 100 filters, not adjustable:",
            f"# {LIMITS_URL}",
            "#",
            "# AWS may disable a filter whose dimensions reach 1000 different",
            "# name/value pairs; Route is the resource-path template, not the",
            "# raw path, so its values stay bounded by the API's routes:",
            f"# {DIMENSIONS_URL}",
            'resource "x" "y" {',
            "  a = 1",
            "",
            "  # The filter takes at most 3 dimensions, which is why method",
            "  # and path travel as the single route field:",
            f"  # {DIMENSIONS_URL}",
            "  #",
            "  # The key id is used, never the key value: the log must not",
            "  # expose the secret.",
            "  b = 2",
            "}",
        ),
    )
    result = checker.check(file)
    assert result.out == ""
    assert result.status == 0


def test_exempt_a_slash_comment_line_holding_only_a_url_from_the_width_cap(checker):
    assert "WIDTH" not in checker.check(slash_citation(checker)).out


def test_accept_a_paragraph_whose_last_line_is_only_a_url_as_ending_a_sentence(checker):
    assert "SENTENCE-BREAK" not in checker.check(slash_citation(checker)).out


def test_still_report_the_width_of_a_line_mixing_prose_with_an_over_long_url(checker):
    file = checker.put(
        "mixed.tf", lines(f"# See {LIMITS_URL} for the limits.", "locals {}")
    )
    assert "WIDTH 1:" in checker.check(file).out


def test_still_report_the_width_of_a_lone_over_long_token_that_is_not_a_url(checker):
    file = checker.put(
        "path.tf",
        lines(
            "# /var/log/integrator/core/alarms/api-gateway/metric-filters.json",
            "locals {}",
        ),
    )
    assert "WIDTH 1:" in checker.check(file).out


def test_count_a_line_holding_only_a_url_toward_the_paragraph_length(checker):
    file = checker.put(
        "paragraph.tf",
        lines(
            "# A log group takes at most 100 filters,",
            "# and AWS does not raise that limit,",
            "# so each alarm reuses one shared filter",
            "# per client instead of adding its own,",
            f"# {LIMITS_URL}",
            "locals {}",
        ),
    )
    assert "PARAGRAPH 1-5:5" in checker.check(file).out


def test_leave_a_line_holding_only_a_url_untouched_when_fix_re_wraps_the_bullet_above_it(
    checker,
):
    file = checker.put(
        "bullet.tf",
        lines(
            "# - The filter takes at most three dimensions, which is why method and path travel together:",
            f"# {DIMENSIONS_URL}",
            "locals {}",
        ),
    )
    checker.fix(file)
    assert f"# {DIMENSIONS_URL}" in read(file).split("\n"), read(file)


def long_string_file(checker, name, open, close):
    return checker.put(
        name, lines("local sql = " + open, f"select -- {AGGREGATOR}", close)
    )


def test_report_the_over_cap_line_of_a_line_comment_in_lua(checker):
    file = checker.put(
        "tally.lua",
        lines("function tally()", f"  -- {AGGREGATOR}", "  return 1", "end"),
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_report_the_over_cap_body_line_of_a_long_bracket_comment(checker):
    file = checker.put("doc.lua", lines("--[[", AGGREGATOR, "]]", "return 1"))
    assert "WIDTH 2:" in checker.check(file).out


def test_keep_a_leveled_long_bracket_comment_open_across_a_shorter_close(checker):
    file = checker.put(
        "leveled.lua", lines("--[=[", "]]", AGGREGATOR, "]=]", "return 1")
    )
    assert "WIDTH 3:" in checker.check(file).out


def test_read_no_comment_out_of_a_long_string_body(checker):
    file = long_string_file(checker, "query.lua", "[[", "]]")
    assert "WIDTH" not in checker.check(file).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_long_string_body(checker):
    file = long_string_file(checker, "clean.lua", "[[", "]]")
    assert checker.check(file).status == 0


def test_read_no_comment_out_of_a_leveled_long_string_body(checker):
    file = long_string_file(checker, "leveled-string.lua", "[==[", "]==]")
    assert "WIDTH" not in checker.check(file).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_leveled_long_string_body(checker):
    file = long_string_file(checker, "leveled-clean.lua", "[==[", "]==]")
    assert checker.check(file).status == 0


def test_resolve_an_extensionless_file_by_its_lua_shebang(checker):
    file = checker.put(
        "tally", lines("#!/usr/bin/env lua", f"-- {AGGREGATOR}", "return 1")
    )
    assert "WIDTH 2:" in checker.check(file).out


def quoted_file(checker, name, quote):
    return checker.put(
        name,
        lines(".billing::after {", f"  content: {quote}/* {AGGREGATOR}{quote};", "}"),
    )


def over_cap_rule(checker):
    return checker.put(
        "billing.css",
        lines(".billing {", f"  /* {AGGREGATOR} */", "  color: red;", "}"),
    )


def test_report_the_over_cap_line_of_a_block_comment_in_css(checker):
    assert "WIDTH 2:" in checker.check(over_cap_rule(checker)).out


def test_report_the_over_cap_body_line_of_a_multi_line_block_comment(checker):
    file = checker.put(
        "doc.css", lines("/*", AGGREGATOR, "*/", ".billing { color: red; }")
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_read_no_comment_out_of_a_double_quoted_string_in_css(checker):
    assert "WIDTH" not in checker.check(quoted_file(checker, "double.css", '"')).out


def test_exit_0_on_a_file_whose_only_long_line_is_a_double_quoted_string(checker):
    assert checker.check(quoted_file(checker, "double-clean.css", '"')).status == 0


def test_read_no_comment_out_of_a_single_quoted_string(checker):
    assert "WIDTH" not in checker.check(quoted_file(checker, "single.css", "'")).out


def test_repair_an_over_cap_block_comment_line_by_re_wrapping_it(checker):
    file = over_cap_rule(checker)
    checker.fix(file)
    assert checker.check(file).status == 0


def test_re_wrap_a_block_comment_without_a_stray_leading_space(checker):
    file = over_cap_rule(checker)
    checker.fix(file)
    assert "\n   " not in read(file)


def test_report_the_over_cap_line_of_a_comment(checker):
    file = checker.put(
        "page.html",
        lines("<body>", f"  <!-- {AGGREGATOR} -->", "  <p>hi</p>", "</body>"),
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_report_the_over_cap_body_line_of_a_multi_line_comment(checker):
    file = checker.put("doc.htm", lines("<!--", AGGREGATOR, "-->", "<p>hi</p>"))
    assert "WIDTH 2:" in checker.check(file).out


def test_still_report_a_comment_that_follows_an_apostrophe_in_text_content(checker):
    file = checker.put("prose.html", lines("<p>don't</p>", f"<!-- {AGGREGATOR} -->"))
    assert "WIDTH 2:" in checker.check(file).out


PROSE = [
    "The aggregator collapses records.",
    "It bills one unit per response.",
    "A retry never bills twice.",
]
MORE_PROSE = [
    "Refunds post to the same ledger.",
    "A refund keeps its original tax.",
    "Partial refunds split the tax.",
]


def empty_line_body(checker, name, open, close, tail):
    return checker.put(name, lines(*open, *PROSE, "", *MORE_PROSE, *close, *tail))


def test_reset_the_paragraph_run_in_a_go_block_comment(checker):
    file = empty_line_body(
        checker, "blank.go", ["package main", "", "/*"], ["*/"], ["func main() {}"]
    )
    assert "PARAGRAPH" not in checker.check(file).out


def test_reset_the_paragraph_run_in_a_jsonc_block_comment(checker):
    file = empty_line_body(checker, "blank.jsonc", ["/*"], ["*/"], ["{}"])
    assert "PARAGRAPH" not in checker.check(file).out


def test_reset_the_paragraph_run_in_a_terraform_block_comment(checker):
    file = empty_line_body(checker, "blank.tf", ["/*"], ["*/"], ['variable "a" {}'])
    assert "PARAGRAPH" not in checker.check(file).out


def test_reset_the_paragraph_run_in_a_lua_long_comment(checker):
    file = empty_line_body(checker, "blank.lua", ["--[["], ["]]"], ["local x = 1"])
    assert "PARAGRAPH" not in checker.check(file).out


def test_still_report_a_go_block_comment_run_of_five_prose_lines(checker):
    file = checker.put(
        "five.go",
        lines(
            "package main", "", "/*", *PROSE, *MORE_PROSE[0:2], "*/", "func main() {}"
        ),
    )
    assert "PARAGRAPH" in checker.check(file).out


def url_css(checker, url):
    return checker.put(
        "url.css",
        lines(
            ".a {",
            "  /* a short real comment */",
            f"  background: {url};",
            "  color: red;",
            "}",
            ".b {",
            "  /* second short comment */",
            "  color: blue;",
            "}",
        ),
    )


def test_open_no_comment_at_a_slash_star_inside_an_unquoted_url(checker):
    assert checker.check(url_css(checker, "url(img/a/*b.png)")).status == 0


def test_open_no_comment_at_a_slash_star_inside_a_spaced_uppercase_url(checker):
    assert checker.check(url_css(checker, "URL( img/a/*b.png)")).status == 0


def test_still_read_a_real_comment_after_the_unquoted_url_closes(checker):
    file = checker.put(
        "after.css", lines(".a { background: url(a/*b.png); }", f"/* {AGGREGATOR} */")
    )
    assert "WIDTH 2:" in checker.check(file).out


def test_not_charge_the_closer_to_the_paragraph_run(checker):
    file = checker.put(
        "toggle.lua",
        lines("--[[", *PROSE, "It never bills a hold.", "--]]", "local x = 1"),
    )
    assert checker.check(file).status == 0


def test_not_charge_a_leveled_closer_to_the_paragraph_run(checker):
    file = checker.put(
        "leveled-toggle.lua",
        lines("--[==[", *PROSE, "It never bills a hold.", "--]==]", "local x = 1"),
    )
    assert checker.check(file).status == 0


FOUR_PROSE = [*PROSE, "Refunds post to the same ledger."]
FIVE_PROSE = [*FOUR_PROSE, "A refund keeps its original tax."]
BASH = "#!/usr/bin/env bash"


def hashed(rows):
    return [f"# {row}" for row in rows]


def test_not_count_the_shebang_toward_a_four_line_paragraph_run(checker):
    file = checker.put("shebang.sh", lines(BASH, *hashed(FOUR_PROSE)))
    assert "PARAGRAPH" not in checker.check(file).out


def test_accept_the_same_four_prose_lines_with_no_shebang(checker):
    file = checker.put("no-shebang.sh", lines(*hashed(FOUR_PROSE)))
    assert "PARAGRAPH" not in checker.check(file).out


def test_accept_the_same_four_prose_lines_after_a_shebang_and_a_blank_line(checker):
    file = checker.put("shebang-blank.sh", lines(BASH, "", *hashed(FOUR_PROSE)))
    assert "PARAGRAPH" not in checker.check(file).out


def test_still_report_a_five_line_paragraph_run_after_a_shebang_from_line_2(checker):
    file = checker.put("shebang-five.sh", lines(BASH, *hashed(FIVE_PROSE)))
    assert "PARAGRAPH 2-6:5" in checker.check(file).out


block = ["", "# it's one", "# two", "z=1"]


def test_not_flag_a_spaced_comment_block_after_a_nested_substitution_with_quotes(
    checker,
):
    file = checker.put("nested-subst.sh", lines('a "$(r "x \'")"', "b $'y'", *block))
    assert "CODE-GAP" not in checker.check(file).out


def test_not_flag_it_after_a_nested_backtick_substitution(checker):
    file = checker.put("nested-backtick.sh", lines('a "`r "x \'"`"', "b $'y'", *block))
    assert "CODE-GAP" not in checker.check(file).out


def test_still_flag_a_comment_block_glued_under_code(checker):
    file = checker.put("glued.sh", lines('a "$(r "x")"', "# one", "# two", "z=1"))
    assert "CODE-GAP 2" in checker.check(file).out


def test_not_crash_on_an_unterminated_substitution(checker):
    file = checker.put("unterminated.sh", lines('a "$(r "x', "# one"))
    assert checker.check(file).status != 2


def test_reset_the_paragraph_run_in_a_typescript_block_comment(checker):
    file = checker.put(
        "blank.ts", lines("/*", *PROSE, "", *MORE_PROSE, "*/", "export const a = 1;")
    )
    assert "PARAGRAPH" not in checker.check(file).out


def test_still_report_six_consecutive_prose_lines_in_a_typescript_block_comment(
    checker,
):
    file = checker.put(
        "six.ts", lines("/*", *PROSE, *MORE_PROSE, "*/", "export const a = 1;")
    )
    assert "PARAGRAPH 2-7:6" in checker.check(file).out


def test_report_the_over_cap_line_of_a_module_docstring(checker):
    file = checker.put(
        "module.py",
        lines(
            SHEBANG,
            '"""Bill one unit per response.',
            "",
            AGGREGATOR,
            '"""',
            "import os",
        ),
    )
    assert checker.check(file).out == f"== {file}\nWIDTH 4:87"


def test_report_the_over_cap_line_of_a_raw_string_class_docstring(checker):
    file = checker.put(
        "klass.py", lines("class Aggregator:", f'    r"""{AGGREGATOR}"""', "    pass")
    )
    assert checker.check(file).out == f"== {file}\nWIDTH 2:98"


def test_report_the_over_cap_docstring_of_an_async_function_whose_header_spans_lines(
    checker,
):
    file = checker.put(
        "func.py",
        lines(
            "async def collapse(",
            "    records,",
            ") -> int:",
            f"    '''{AGGREGATOR}'''",
            "    return len(records)",
        ),
    )
    assert checker.check(file).out == f"== {file}\nWIDTH 4:97"


def test_re_wrap_an_over_cap_one_line_docstring_under_fix_keeping_every_word(checker):
    file = checker.put(
        "fixed.py",
        lines("def collapse(records):", f'    """{AGGREGATOR}"""', "    return 1"),
    )
    result = checker.fix(file)
    assert read(file) == lines(
        "def collapse(records):",
        '    """The aggregator collapses the many records one response',
        '    emits into a single billed unit."""',
        "    return 1",
    )
    assert result.out == ""


def test_leave_an_over_cap_docstring_line_that_opens_with_byte_identical_under_fix(
    checker,
):
    original = lines(
        "def run():",
        '    """Run the example.',
        "",
        f"    # {AGGREGATOR}",
        '    """',
        "    return 1",
    )
    file = checker.put("hash.py", original)
    checker.fix(file)
    assert read(file) == original


def test_pass_the_docstring_lines_that_fit_the_cap_while_reporting_the_one_that_does_not(
    checker,
):
    file = checker.put(
        "mixed.py",
        lines(
            '"""Bill one unit per response."""',
            "",
            "",
            "def collapse(records):",
            f'    """{AGGREGATOR}',
            "",
            "    A retry never bills twice.",
            '    """',
            "    return len(records)",
        ),
    )
    assert checker.check(file).out == f"== {file}\nWIDTH 5:94"


DOCS_URL = (
    "https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/"
    "FilterAndPatternSyntaxForMetricFilters.html#logs-metric-filters-dimensions"
)


def test_exempt_a_docstring_line_holding_only_a_url_from_the_width_cap(checker):
    file = checker.put(
        "cited.py",
        lines(
            "def collapse(records):",
            '    """The filter takes at most 3 dimensions:',
            "",
            f"    {DOCS_URL}",
            '    """',
            "    return 1",
        ),
    )
    assert "WIDTH" not in checker.check(file).out


def test_still_report_a_docstring_line_mixing_prose_with_an_over_long_url(checker):
    file = checker.put(
        "mixed-url.py",
        lines(
            "def collapse(records):",
            f'    """See {DOCS_URL} for the limits."""',
            "    return 1",
        ),
    )
    assert "WIDTH 2:" in checker.check(file).out


NOT_DOCSTRINGS = [
    ["assigned to a variable", [f'    template = """{AGGREGATOR}"""']],
    [
        "passed as a call argument",
        ["    print(", f'        """{AGGREGATOR}"""', "    )"],
    ],
    ["opening an if block", ["    if records:", f'        """{AGGREGATOR}"""']],
    [
        "standing later in a function body",
        ["    records.sort()", f'    """{AGGREGATOR}"""'],
    ],
]


@pytest.mark.parametrize(
    "body",
    [body for _, body in NOT_DOCSTRINGS],
    ids=[where for where, _ in NOT_DOCSTRINGS],
)
def test_long_string_is_exempt_but_real_docstring_is_measured(checker, body):
    file = checker.put(
        "strings.py",
        lines(
            "def collapse(records):", f'    """{AGGREGATOR}"""', *body, "    return 1"
        ),
    )
    assert checker.check(file).out == f"== {file}\nWIDTH 2:97"
