"""Blackbox tests for check-agent-contract.py.

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/scripts/tests/\
check-agent-contract.test.py
"""

import importlib
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

CHECKER = Path(__file__).resolve().parents[1] / "check-agent-contract.py"
MAX_DESC_CHARS = 250
EM_DASH = chr(0x2014)
SAMPLE_DESCRIPTION = "Sample agent used for fixture testing."
CANONICAL_SECTIONS = (
    ("## Objective", "Search the codebase for a pattern and report every match."),
    ("## Inputs", "- The search query string."),
    ("## Sources and tools", "- Grep and Glob for search; Read for confirming matches."),
    ("## Procedure", "1. Run the search across the given scope."),
    ("## Boundaries", "- Never modify any file found during the search."),
    ("## Report format", "- **Matches**: file:line pairs found, or none."),
)
SHADOW_SECTIONS = (("## Shadows", "Shadows the built-in sample agent, overriding maxTurns: 64."),)
TIER_KEYS = {"model": "sonnet", "effort": "high"}


@dataclass
class Result:
    code: int
    out: str
    err: str


@pytest.fixture
def run_checker(child_process_env):
    env = child_process_env({"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C.UTF-8"})

    def run(*args, child_process=False):
        args = tuple(map(str, args))
        if child_process:
            completed = subprocess.run(
                [sys.executable, str(CHECKER), *args],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
        else:
            completed = run_python_cli(CHECKER, *args, env=env)
        return Result(completed.returncode, completed.stdout, completed.stderr)

    return run


def agent_text(name, *, description=SAMPLE_DESCRIPTION, omitted_keys=(), extra=(), sections=CANONICAL_SECTIONS):
    lines = ["---", f"name: {name}"]
    if description is not None:
        lines.append(f"description: {description}")
    lines += [f"{key}: {value}" for key, value in TIER_KEYS.items() if key not in omitted_keys]
    lines += [*extra, "---", ""]
    for heading, content in sections:
        lines += [heading, "", content, ""]
    return "\n".join(lines)


def shadow_text(name, description=SAMPLE_DESCRIPTION, sections=SHADOW_SECTIONS):
    return agent_text(name, description=description, omitted_keys=("model", "effort"), sections=sections)


def write_agent(directory, filename, text):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / filename).write_text(text, encoding="utf-8")


def report(filename, *reasons):
    return "".join([f"== {filename}\n", *(f"  - {reason}\n" for reason in reasons)])


def swapped(sections, first, second):
    reordered = list(sections)
    reordered[first], reordered[second] = reordered[second], reordered[first]
    return tuple(reordered)


class TestPassingAgents:
    def test_accepts_all_six_headings_in_order_with_content(self, tmp_path, run_checker):
        write_agent(tmp_path, "sample-agent.md", agent_text("sample-agent"))
        result = run_checker(tmp_path, child_process=True)
        assert (result.code, result.out) == (0, "")

    def test_accepts_a_shadow_file_with_only_a_filled_shadows_heading_and_no_model_or_effort(self, tmp_path, run_checker):
        write_agent(tmp_path, "sample-shadow.md", shadow_text("sample-shadow"))
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (0, "")

    def test_accepts_quoted_name_and_description_values(self, tmp_path, run_checker):
        text = agent_text("quoted-agent").replace("name: quoted-agent", 'name: "quoted-agent"')
        text = text.replace(f"description: {SAMPLE_DESCRIPTION}", f'description: "{SAMPLE_DESCRIPTION}"')
        write_agent(tmp_path, "quoted-agent.md", text)
        assert run_checker(tmp_path).code == 0

    def test_accepts_a_heading_followed_by_trailing_whitespace(self, tmp_path, run_checker):
        text = agent_text("trailing-agent").replace("## Objective\n", "## Objective   \t\n")
        write_agent(tmp_path, "trailing-agent.md", text)
        assert run_checker(tmp_path).code == 0

    def test_ignores_files_that_are_not_markdown_or_are_hidden(self, tmp_path, run_checker):
        write_agent(tmp_path, "sample-agent.md", agent_text("sample-agent"))
        write_agent(tmp_path, "notes.txt", "not an agent\n")
        write_agent(tmp_path, ".draft-agent.md", "no frontmatter at all\n")
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (0, "")

    def test_accepts_an_empty_agents_directory(self, tmp_path, run_checker):
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (0, "")

    def test_accepts_a_description_of_exactly_the_character_budget(self, tmp_path, run_checker):
        write_agent(tmp_path, "at-cap-agent.md", agent_text("at-cap-agent", description="d" * MAX_DESC_CHARS))
        assert run_checker(tmp_path).code == 0

    def test_counts_a_multibyte_em_dash_as_one_character_of_the_budget(self, tmp_path, run_checker):
        description = "d" * (MAX_DESC_CHARS - 1) + EM_DASH
        write_agent(tmp_path, "em-dash-agent.md", agent_text("em-dash-agent", description=description))
        assert run_checker(tmp_path).code == 0

    def test_exempts_a_shadow_files_description_from_the_budget(self, tmp_path, run_checker):
        write_agent(tmp_path, "long-shadow.md", shadow_text("long-shadow", description="d" * (MAX_DESC_CHARS + 40)))
        assert run_checker(tmp_path).code == 0

    @pytest.mark.parametrize("name", ["markdown-standards-fixer", "comment-format-fixer"])
    def test_exempts_agents_whose_callers_must_read_an_ask_first_guard_from_the_budget(self, tmp_path, name, run_checker):
        write_agent(tmp_path, f"{name}.md", agent_text(name, description="d" * (MAX_DESC_CHARS + 40)))
        assert run_checker(tmp_path).code == 0

    def test_accepts_a_non_empty_allowed_subagents_list_when_agent_is_not_disallowed(self, tmp_path, run_checker):
        extra = ("disallowedTools: Workflow", "allowedSubagents: Explore, custom-advisor")
        write_agent(tmp_path, "carve-out-agent.md", agent_text("carve-out-agent", extra=extra))
        assert run_checker(tmp_path).code == 0

    def test_ignores_heading_text_inside_a_tilde_fence_before_the_real_headings(self, tmp_path, run_checker):
        sections = (("## Objective", "~~~\n## Objective\n~~~\nSearch."), *CANONICAL_SECTIONS[1:])
        write_agent(tmp_path, "fenced-agent.md", agent_text("fenced-agent", sections=sections))
        assert run_checker(tmp_path).code == 0


class TestHeadingViolations:
    def test_reports_a_heading_that_appears_only_inside_a_fenced_code_block_as_missing(self, tmp_path, run_checker):
        sections = (*CANONICAL_SECTIONS[:4], ("## Boundaries", "```\n## Report format\n- x\n```\nDone."))
        write_agent(tmp_path, "fenced-heading-agent.md", agent_text("fenced-heading-agent", sections=sections))
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (1, report("fenced-heading-agent.md", "missing required heading: ## Report format"))

    def test_reports_every_missing_heading_in_canonical_order(self, tmp_path, run_checker):
        write_agent(tmp_path, "short-agent.md", agent_text("short-agent", sections=CANONICAL_SECTIONS[:1]))
        missing = [f"missing required heading: {heading}" for heading, _ in CANONICAL_SECTIONS[1:]]
        assert run_checker(tmp_path).out == report("short-agent.md", *missing)

    def test_reports_a_heading_with_only_blank_lines_before_the_next_heading(self, tmp_path, run_checker):
        sections = (CANONICAL_SECTIONS[0], ("## Inputs", "   \t"), *CANONICAL_SECTIONS[2:])
        write_agent(tmp_path, "empty-agent.md", agent_text("empty-agent", sections=sections))
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (1, report("empty-agent.md", 'heading "## Inputs" has no content beneath it'))

    def test_reports_an_empty_last_heading_at_the_end_of_the_file(self, tmp_path, run_checker):
        sections = (*CANONICAL_SECTIONS[:5], ("## Report format", ""))
        write_agent(tmp_path, "empty-tail-agent.md", agent_text("empty-tail-agent", sections=sections))
        assert run_checker(tmp_path).out == report("empty-tail-agent.md", 'heading "## Report format" has no content beneath it')

    def test_reports_all_six_headings_present_but_out_of_canonical_order(self, tmp_path, run_checker):
        write_agent(tmp_path, "order-agent.md", agent_text("order-agent", sections=swapped(CANONICAL_SECTIONS, 1, 2)))
        result = run_checker(tmp_path)
        expected = report("order-agent.md", "required headings are present but out of canonical order")
        assert (result.code, result.out) == (1, expected)

    def test_reports_a_duplicated_heading(self, tmp_path, run_checker):
        sections = (*CANONICAL_SECTIONS[:2], CANONICAL_SECTIONS[1], *CANONICAL_SECTIONS[2:])
        write_agent(tmp_path, "dup-agent.md", agent_text("dup-agent", sections=sections))
        assert run_checker(tmp_path).out == report("dup-agent.md", "duplicate heading: ## Inputs")

    def test_reports_missing_and_duplicated_headings_together_in_canonical_order(self, tmp_path, run_checker):
        sections = (CANONICAL_SECTIONS[0], CANONICAL_SECTIONS[0], *CANONICAL_SECTIONS[2:])
        write_agent(tmp_path, "mixed-agent.md", agent_text("mixed-agent", sections=sections))
        expected = report("mixed-agent.md", "duplicate heading: ## Objective", "missing required heading: ## Inputs")
        assert run_checker(tmp_path).out == expected

    def test_reports_an_h3_objective_as_the_missing_h2_objective(self, tmp_path, run_checker):
        sections = (("### Objective", "Search."), *CANONICAL_SECTIONS[1:])
        write_agent(tmp_path, "h3-agent.md", agent_text("h3-agent", sections=sections))
        assert run_checker(tmp_path).out == report("h3-agent.md", "missing required heading: ## Objective")

    def test_reports_two_shadows_headings(self, tmp_path, run_checker):
        write_agent(tmp_path, "twice-shadow.md", shadow_text("twice-shadow", sections=SHADOW_SECTIONS * 2))
        assert run_checker(tmp_path).out == report("twice-shadow.md", "multiple ## Shadows headings found")

    def test_reports_a_shadows_heading_with_no_content(self, tmp_path, run_checker):
        write_agent(tmp_path, "bare-shadow.md", shadow_text("bare-shadow", sections=(("## Shadows", ""),)))
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (1, report("bare-shadow.md", "## Shadows heading has no content"))


class TestFrontmatterViolations:
    def test_reports_a_name_that_does_not_match_the_filename(self, tmp_path, run_checker):
        write_agent(tmp_path, "real-agent.md", agent_text("other-agent"))
        result = run_checker(tmp_path)
        expected = report("real-agent.md", 'frontmatter name ("other-agent") does not match filename ("real-agent")')
        assert (result.code, result.out) == (1, expected)

    @pytest.mark.parametrize("description", [None, '""'], ids=["absent", "empty-quotes"])
    def test_reports_a_missing_or_empty_description(self, tmp_path, description, run_checker):
        write_agent(tmp_path, "quiet-agent.md", agent_text("quiet-agent", description=description))
        assert run_checker(tmp_path).out == report("quiet-agent.md", "frontmatter description is missing or empty")

    def test_reports_a_non_shadow_file_without_a_model_key(self, tmp_path, run_checker):
        write_agent(tmp_path, "modelless-agent.md", agent_text("modelless-agent", omitted_keys=("model",)))
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (1, report("modelless-agent.md", "frontmatter model: key is missing"))

    def test_reports_a_non_shadow_file_without_an_effort_key(self, tmp_path, run_checker):
        write_agent(tmp_path, "effortless-agent.md", agent_text("effortless-agent", omitted_keys=("effort",)))
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (1, report("effortless-agent.md", "frontmatter effort: key is missing"))

    def test_reports_a_non_shadow_description_one_character_over_the_budget(self, tmp_path, run_checker):
        write_agent(tmp_path, "long-agent.md", agent_text("long-agent", description="d" * (MAX_DESC_CHARS + 1)))
        result = run_checker(tmp_path)
        expected = report("long-agent.md", f"frontmatter description is {MAX_DESC_CHARS + 1} chars, over the {MAX_DESC_CHARS}-char budget")
        assert (result.code, result.out) == (1, expected)

    @pytest.mark.parametrize("value", ["", "   ", " , ,"], ids=["empty", "whitespace", "blank-items"])
    def test_reports_an_allowed_subagents_key_with_no_listed_agent(self, tmp_path, value, run_checker):
        extra = ("disallowedTools: Workflow", f"allowedSubagents:{value}")
        write_agent(tmp_path, "empty-list-agent.md", agent_text("empty-list-agent", extra=extra))
        result = run_checker(tmp_path)
        expected = report("empty-list-agent.md", "frontmatter allowedSubagents: is present but has an empty list")
        assert (result.code, result.out) == (1, expected)

    def test_reports_allowed_subagents_declared_alongside_a_disallowed_agent_tool(self, tmp_path, run_checker):
        extra = ("disallowedTools: Workflow, Agent", "allowedSubagents: Explore")
        write_agent(tmp_path, "contradicting-agent.md", agent_text("contradicting-agent", extra=extra))
        reason = (
            "frontmatter allowedSubagents: is declared alongside a disallowedTools: list containing Agent"
            " -- the carve-out can never fire because the guard denies every Agent dispatch before"
            " allowedSubagents is ever consulted"
        )
        result = run_checker(tmp_path)
        assert (result.code, result.out) == (1, report("contradicting-agent.md", reason))

    def test_reads_every_line_as_body_when_the_first_line_opens_no_frontmatter(self, tmp_path, run_checker):
        write_agent(tmp_path, "bare-agent.md", "\n" + agent_text("bare-agent"))
        expected = report(
            "bare-agent.md",
            'frontmatter name ("") does not match filename ("bare-agent")',
            "frontmatter description is missing or empty",
            "frontmatter model: key is missing",
            "frontmatter effort: key is missing",
        )
        assert run_checker(tmp_path).out == expected

    def test_lists_frontmatter_reasons_before_heading_reasons(self, tmp_path, run_checker):
        text = agent_text("mixed-agent", omitted_keys=("model",), sections=CANONICAL_SECTIONS[:5])
        write_agent(tmp_path, "mixed-agent.md", text)
        expected = report("mixed-agent.md", "frontmatter model: key is missing", "missing required heading: ## Report format")
        assert run_checker(tmp_path).out == expected


class TestDirectoryReport:
    def test_reports_each_failing_file_under_its_own_header_in_filename_order(self, tmp_path, run_checker):
        write_agent(tmp_path, "b-agent.md", agent_text("b-agent", omitted_keys=("effort",)))
        write_agent(tmp_path, "a-agent.md", agent_text("a-agent", omitted_keys=("model",)))
        write_agent(tmp_path, "c-agent.md", agent_text("c-agent"))
        result = run_checker(tmp_path, child_process=True)
        expected = report("a-agent.md", "frontmatter model: key is missing") + report("b-agent.md", "frontmatter effort: key is missing")
        assert (result.code, result.out) == (1, expected)


class TestUsageErrors:
    def test_prints_its_usage_and_exit_codes_on_help(self, run_checker):
        result = run_checker("--help", child_process=True)
        assert (result.code, result.out.partition("\n")[0], "exit:" in result.out, result.err) == (
            0,
            "check-agent-contract.py - validate agent files against the agent-authoring contract",
            True,
            "",
        )

    @pytest.mark.parametrize("args", [(), ("one", "two")], ids=["no-argument", "two-arguments"])
    def test_rejects_any_argument_count_other_than_one_directory(self, args, run_checker):
        result = run_checker(*args, child_process=True)
        assert (result.code, result.out, result.err) == (2, "", "usage: check-agent-contract.py <agents-directory>\n")

    def test_rejects_a_directory_that_does_not_exist(self, tmp_path, run_checker):
        missing = tmp_path / "nowhere"
        result = run_checker(missing, child_process=True)
        assert (result.code, result.out, result.err) == (2, "", f"error: directory not found: {missing}\n")
