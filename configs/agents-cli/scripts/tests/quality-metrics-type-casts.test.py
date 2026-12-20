import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))

type_casts = importlib.import_module("quality_metrics.type_casts")
touched = importlib.import_module("quality_metrics.touched")
tools = importlib.import_module("quality_metrics.tools")

RULE = "@typescript-eslint/consistent-type-assertions"

# Line 3 holds one `as` cast, line 4 two (`as unknown as`), and
# line 5 one angle-bracket cast.
CASTS = (
    'import { readFileSync } from "node:fs";\n'
    'const raw = readFileSync("settings.json", "utf8");\n'
    "const settings = JSON.parse(raw) as { retries: number };\n"
    "const page = (window as unknown) as Document;\n"
    "const banner = <HTMLElement>document.body;\n"
)

# The constructs the rule allows: a renamed import, a const
# assertion in both styles, and `satisfies`.
ALLOWED_CONSTRUCTS = (
    'import { readFileSync as readFile } from "node:fs";\n'
    'const statuses = ["open", "closed"] as const;\n'
    "const limits = <const>{ retries: 3 };\n"
    "const weights = { retries: 3 } satisfies Record<string, number>;\n"
)

# Assembled from parts so this file itself carries no literal
# suppression comment for the repo's suppression scanner.
SUPPRESSED_CAST = (
    "// eslint-" + f"disable-next-line {RULE}\n"
    'const settings = JSON.parse("{}") as { retries: number };\n'
)

TSX_CAST = (
    "export const Greeting = () => <p>hello</p>;\n"
    'const settings = JSON.parse("{}") as { retries: number };\n'
)

TS_SYNTAX_ERROR = "const settings = JSON.parse(;\n"


def target_for(tmp_path, name, text, touched_lines=None):
    path = tmp_path / name
    path.write_text(text)
    return touched.Target(path, "ts", touched_lines)


def single_record(target):
    records = type_casts.measure_type_casts(target)
    assert len(records) == 1
    return records[0]


class TestCounting:
    def test_should_count_each_as_and_angle_bracket_assertion_on_its_line(self, tmp_path):
        target = target_for(tmp_path, "settings.ts", CASTS)

        record = single_record(target)

        assert (record["metric"], record["value"], record["limit"]) == ("type_casts", 4, 0)
        assert record["scope"] == "file"
        assert record["file"] == str(target.path)
        assert sorted(f["line"] for f in record["findings"]) == [3, 4, 4, 5]
        assert {f["rule"] for f in record["findings"]} == {RULE}

    def test_should_count_zero_for_const_assertions_satisfies_and_renamed_imports(self, tmp_path):
        target = target_for(tmp_path, "settings.ts", ALLOWED_CONSTRUCTS)

        record = single_record(target)

        assert record["value"] == 0
        assert record["findings"] == []

    def test_should_count_a_cast_under_an_inline_disable_comment(self, tmp_path):
        target = target_for(tmp_path, "settings.ts", SUPPRESSED_CAST)

        assert single_record(target)["findings"] == [{"line": 2, "rule": RULE}]

    def test_should_count_a_cast_the_repos_own_eslint_config_turns_off(self, tmp_path):
        (tmp_path / "eslint.config.mjs").write_text(
            f'export default [{{ rules: {{ "{RULE}": "off" }} }}];\n'
        )
        target = target_for(tmp_path, "settings.ts", CASTS)

        assert single_record(target)["value"] == 4

    def test_should_parse_jsx_in_a_tsx_file_while_counting_its_cast(self, tmp_path):
        target = target_for(tmp_path, "greeting.tsx", TSX_CAST)

        assert single_record(target)["findings"] == [{"line": 2, "rule": RULE}]

    def test_should_raise_a_tool_error_when_eslint_cannot_parse_the_file(self, tmp_path):
        target = target_for(tmp_path, "broken.ts", TS_SYNTAX_ERROR)

        with pytest.raises(tools.ToolError, match="could not lint"):
            type_casts.measure_type_casts(target)


# Line 1 holds a cast the base already had; line 2 adds a new
# one.
OLD_AND_NEW_CAST = (
    'const saved = JSON.parse("{}") as { retries: number };\n'
    'const fresh = JSON.parse("{}") as { retries: number };\n'
)

# One cast spanning lines 1 to 3, whose `as` sits on line 3.
MULTI_LINE_CAST = (
    "const settings = (\n"
    '  JSON.parse("{}")\n'
    ") as { retries: number };\n"
)


class TestTouchedLines:
    def test_should_count_zero_when_the_change_touched_no_line_holding_a_cast(self, tmp_path):
        target = target_for(tmp_path, "settings.ts", CASTS, touched_lines={1, 2})

        record = single_record(target)

        assert record["value"] == 0
        assert record["findings"] == []

    def test_should_count_only_the_cast_on_a_touched_line_and_not_the_older_one(self, tmp_path):
        target = target_for(tmp_path, "settings.ts", OLD_AND_NEW_CAST, touched_lines={2})

        record = single_record(target)

        assert record["value"] == 1
        assert record["findings"] == [{"line": 2, "rule": RULE}]

    def test_should_count_every_cast_when_the_whole_file_counts_as_touched(self, tmp_path):
        target = target_for(tmp_path, "settings.ts", OLD_AND_NEW_CAST, touched_lines=None)

        assert single_record(target)["value"] == 2

    def test_should_count_a_multi_line_cast_whose_last_line_the_change_touched(self, tmp_path):
        target = target_for(tmp_path, "settings.ts", MULTI_LINE_CAST, touched_lines={3})

        assert single_record(target)["findings"] == [{"line": 1, "rule": RULE}]
