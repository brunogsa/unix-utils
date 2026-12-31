import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import perf_check_support

from perf_check_support import (
    AGENTS_CLI_DIR,
    CHECK_SCRIPT,
    new_fixture,
    row_cell,
    run_check_in_process as run_check,
    table_row,
    write_skill,
)
from python_cli import fresh_package


TOTAL = "Combined instruction load"
AGENTS = "Canonical agent count"
CONTRACT = "Agent-authoring contract failures"
SKILLS = "Model-invocable skill count"
GLOBAL = "CLAUDE.md [Instruction] count"
STANDARDS = "*-standards [Instruction] total"
DECLARED = "*-standards declared instructions-budget total"


def instructions(count):
    return "".join(f"- [Instruction] Verify case {number}.\n" for number in range(count))


def skill(fixture, name, count=1, metadata="", body=""):
    return write_skill(
        fixture, name,
        f'---\nname: {name}\ndescription: "Verify cases."\n{metadata}---\n\n'
        + instructions(count) + body,
    )


def agent(home, name):
    directory = home / "agents" if (home / "agents").is_dir() else home / ".claude" / "agents"
    path = directory / f"{name}.md"
    path.write_text(
        f'---\nname: {name}\ndescription: "Verify cases."\nmodel: sonnet\neffort: medium\n---\n\n'
        "## Objective\nVerify cases.\n\n## Inputs\nCases.\n\n"
        "## Sources and tools\nLocal files.\n\n## Procedure\nVerify each case.\n\n"
        "## Boundaries\nRead only.\n\n## Report format\nResults.\n",
        encoding="utf-8",
    )
    return path


def measured(report, label):
    return row_cell(table_row(report, label), 2)


PRINCIPLES = "Principle count"
AUTHORED = "Skill count"
MANUAL = "disable-model-invocation: true\n"
COMPONENTS = (GLOBAL, STANDARDS, AGENTS, SKILLS)


@dataclass(frozen=True, kw_only=True)
class InventoryCounts:
    global_rules: int = 1
    common: tuple[int, ...] = (1,)
    roles: int = 1
    automatic: int = 1
    manual: int = 0
    principles: int = 0


def inventory(tmp_path, home, counts):
    fixture = new_fixture(tmp_path, instructions(counts.global_rules))
    names = ("code", "test", "debug", "task", "doc", "commit", "logging", "code-comment", "proof")
    for name, count in zip(names, counts.common):
        skill(fixture, f"{name}-standards", count, f"instructions-budget: {count}\n" + MANUAL)
    for number in range(counts.roles):
        agent(home, f"reviewer-{number}")
    for number in range(counts.automatic):
        skill(fixture, f"review-{number}")
    for number in range(counts.manual):
        skill(fixture, f"manual-{number}", metadata=MANUAL)
    for number in range(counts.principles):
        skill(fixture, f"principle-{number}", count=5)
    return fixture


@pytest.mark.parametrize(
    "counts,expected_total",
    [((36, 196, 30, 88), 350), ((37, 196, 31, 89), 353), ((39, 196, 31, 90), 356)],
)
def test_historical_and_current_inventories_fit_the_temporary_component_and_combined_limits(
    tmp_path, fake_home, counts, expected_total,
):
    global_rules, _, roles, automatic = counts
    counts_at_shared_limit = InventoryCounts(
        global_rules=global_rules, common=(54, 55, 14, 14, 14, 13, 13, 10, 9),
        roles=roles, automatic=automatic,
    )
    fixture = inventory(tmp_path, fake_home, counts_at_shared_limit)

    result = run_check(fixture, fake_home)

    assert tuple(measured(result.stdout, label) for label in COMPONENTS) == tuple(map(str, counts))
    for label, limit in zip(COMPONENTS, (64, 200, 31, 90), strict=True):
        assert row_cell(table_row(result.stdout, label), 3) == str(limit)
        assert row_cell(table_row(result.stdout, label), 4) == "OK"
    assert result.returncode == 0
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | {expected_total} | 512 | OK |"


@pytest.mark.parametrize(
    "automatic,expected",
    [
        pytest.param(79, (255, "OK", "OK", 0), id="79-255-OK-OK-0"),
        pytest.param(80, (256, "OK", "OK", 0), id="80-256-OK-OK-0"),
        pytest.param(81, (257, "OK", "OK", 0), id="81-257-OK-OK-0"),
        pytest.param(335, (511, "OVER", "OK", 1), id="335-511-OVER-OK-1"),
        pytest.param(336, (512, "OVER", "OK", 1), id="336-512-OVER-OK-1"),
        pytest.param(337, (513, "OVER", "OVER", 1), id="337-513-OVER-OVER-1"),
    ],
)
def test_combined_load_stays_capped_at_512_while_components_are_checked_separately(
    tmp_path, fake_home, automatic, expected,
):
    expected_total, skill_status, total_status, exit_code = expected
    counts = InventoryCounts(
        global_rules=32, common=(32, 32, 16, 8, 8, 8, 8, 8, 8),
        roles=16, automatic=automatic,
    )
    fixture = inventory(tmp_path, fake_home, counts)

    result = run_check(fixture, fake_home)

    assert table_row(result.stdout, SKILLS) == f"| {SKILLS} | {automatic} | 90 | {skill_status} |"
    assert result.returncode == exit_code
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | {expected_total} | 512 | {total_status} |"


@pytest.mark.parametrize("offset", [-1, 0, 1])
@pytest.mark.parametrize("component", [GLOBAL, STANDARDS, AGENTS])
def test_global_rules_shared_standards_and_roles_each_move_the_combined_load_across_512(
    tmp_path, fake_home, component, offset,
):
    counts = InventoryCounts(
        global_rules=64 + (offset if component == GLOBAL else 0),
        common=(54, 55, 18 + (offset if component == STANDARDS else 0), 14, 14, 13, 13, 10, 9),
        roles=31 + (offset if component == AGENTS else 0),
        automatic=217,
    )
    fixture = inventory(tmp_path, fake_home, counts)

    result = run_check(fixture, fake_home)

    status = "OVER" if offset > 0 else "OK"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | {512 + offset} | 512 | {status} |"
    assert row_cell(table_row(result.stdout, component), 4) == status
    assert table_row(result.stdout, SKILLS) == f"| {SKILLS} | 217 | 90 | OVER |"
    assert result.returncode == 1


@pytest.mark.parametrize("offset", [-1, 0, 1])
@pytest.mark.parametrize(
    "cap",
    [
        pytest.param((GLOBAL, 64, "global_rules"), id="global"),
        pytest.param((AGENTS, 31, "roles"), id="agents"),
        pytest.param((SKILLS, 90, "automatic"), id="automatic"),
        pytest.param((AUTHORED, 128, "manual"), id="authored"),
        pytest.param((PRINCIPLES, 16, "principles"), id="principles"),
    ],
)
def test_inventory_components_report_their_own_temporary_limits_even_below_the_combined_limit(
    tmp_path, fake_home, cap, offset,
):
    label, limit, field = cap
    count = limit + offset
    other_authored = 2 if label == AUTHORED else 0
    counts = InventoryCounts(**{field: count - other_authored})
    fixture = inventory(tmp_path, fake_home, counts)

    result = run_check(fixture, fake_home)

    row = table_row(result.stdout, label)
    assert row_cell(row, 2) == str(count)
    assert row_cell(row, 3) == str(limit)
    assert row_cell(row, 4) == ("OVER" if offset > 0 else "OK")
    assert row_cell(table_row(result.stdout, TOTAL), 4) == "OK"
    assert result.returncode == int(offset > 0)
    if offset > 0:
        assert any(label in line and "+1" in line for line in result.stdout.splitlines())


def test_counts_one_discoverable_reviewer_skill_without_adding_its_instructions_twice(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    skill(fixture, "code-standards", 2, "instructions-budget: 2\n")
    before = run_check(fixture, fake_home)

    skill(fixture, "reviewer-standards", 3, "instructions-budget: 3\nuser-invocable: false\n")
    after = run_check(fixture, fake_home)

    assert measured(before.stdout, SKILLS) == "1"
    assert measured(after.stdout, SKILLS) == "2"
    assert measured(before.stdout, STANDARDS) == measured(after.stdout, STANDARDS) == "2"
    assert table_row(before.stdout, TOTAL) == f"| {TOTAL} | 4 | 512 | OK |"
    assert table_row(after.stdout, TOTAL) == f"| {TOTAL} | 5 | 512 | OK |"
    assert before.returncode == after.returncode == 0


def test_shared_standards_count_instructions_with_existing_specialized_exclusions(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    counts = {
        "logging-standards": 2,
        "code-comment-standards": 3,
        "script-standards": 7,
        "hook-standards": 6,
        "reviewer-standards": 8,
        "skill-standards": 11,
        "agent-standards": 13,
        "agents-md-standards": 16,
        "doc-sections-standards": 19,
        "slack-standards": 5,
    }
    for name, count in counts.items():
        skill(fixture, name, count, f"instructions-budget: {count}\ndisable-model-invocation: true\n")

    result = run_check(fixture, fake_home)

    assert measured(result.stdout, STANDARDS) == "5"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | 6 | 512 | OK |"
    assert result.returncode == 0


def test_only_explicit_model_invocation_disable_in_frontmatter_excludes_authored_skills(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    skill(fixture, "ordinary")
    skill(fixture, "user-hidden", metadata="user-invocable: false\n")
    skill(fixture, "model-enabled", metadata="disable-model-invocation: false\n")
    skill(fixture, "disabled", metadata="disable-model-invocation: true\nuser-invocable: true\n")
    skill(fixture, "body-mention", body="\ndisable-model-invocation: true\n")
    skill(fixture, "code-standards", metadata="instructions-budget: 1\n")
    skill(fixture, "script-standards", metadata="instructions-budget: 1\n")
    skill(fixture, "hook-standards", count=6, metadata="instructions-budget: 6\n")
    skill(fixture, "synced/bucket/upstream")

    result = run_check(fixture, fake_home)

    assert measured(result.stdout, SKILLS) == "7"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | 9 | 512 | OK |"
    assert result.returncode == 0


def test_agent_aliases_and_other_files_leave_the_canonical_agent_count_unchanged(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    canonical = agent(fake_home, "reviewer")
    canonical.with_name("alias.md").symlink_to(canonical)
    canonical.with_name("README.txt").write_text("Agent directory information.\n", encoding="utf-8")

    result = run_check(fixture, fake_home)

    assert measured(result.stdout, AGENTS) == "1"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | 2 | 512 | OK |"

def test_manual_and_automatic_common_rules_count_once_alongside_one_shared_role(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    skill(fixture, "code-standards", 2, "instructions-budget: 2\n")
    skill(fixture, "test-standards", 3, "instructions-budget: 3\n" + MANUAL)
    skill(fixture, "principle-review", count=15)
    skill(fixture, "synced/bucket/upstream")
    skill(fixture, "manual", metadata=MANUAL)
    skill(fixture, "principle-manual", metadata=MANUAL)
    canonical = agent(fake_home, "reviewer")
    generated = fake_home / ".codex" / "agents"
    generated.mkdir(parents=True)
    (generated / "reviewer.toml").write_text('name = "reviewer"\n')
    canonical.with_name("alias.md").symlink_to(canonical)

    result = run_check(fixture, fake_home)

    assert [measured(result.stdout, label) for label in COMPONENTS] == ["1", "5", "1", "2"]
    assert measured(result.stdout, PRINCIPLES) == "2"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | 9 | 512 | OK |"
    assert result.returncode == 0


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "checkout" / "configs" / "agents-cli"
    (root / "agents").mkdir(parents=True)
    (root / "skills").mkdir()
    (root / "AGENTS.md").write_text(instructions(2))
    (root / "CLAUDE.md").symlink_to("AGENTS.md")
    for name in ("code", "test", "debug", "task", "doc", "commit", "logging", "code-comment", "proof",
                 "skill", "agent", "agents-md", "doc-sections", "slack", "script", "hook", "reviewer"):
        skill(root, f"{name}-standards", 1, "instructions-budget: 1\n" + MANUAL)
    for name in ("Explore", "general-purpose"):
        source = AGENTS_CLI_DIR / "agents" / f"{name}.md"
        (root / "agents" / source.name).write_bytes(source.read_bytes())
    agent(root, "reviewer")
    return root


def run_without_site_packages(target, home):
    script = perf_check_support.SCRIPTS / "check.py"
    return subprocess.run(
        [sys.executable, "-ES", str(script), str(target)],
        env={**os.environ, "HOME": str(home)},
        capture_output=True,
        text=True,
    )


def run_in_process_without_pyyaml(target, home):
    with fresh_package("perf_check"), pytest.MonkeyPatch.context() as scope:
        scope.setitem(sys.modules, "yaml", None)
        return run_check(target, home)


@pytest.mark.parametrize("check", [run_without_site_packages, run_in_process_without_pyyaml])
def test_project_audit_measures_load_without_pyyaml(tmp_path, fake_home, check):
    fixture = new_fixture(tmp_path, instructions(2))
    skill(fixture, "review")

    result = check(fixture, fake_home)

    assert result.returncode == 0, result
    assert measured(result.stdout, TOTAL) == "3", result


@pytest.mark.parametrize("check", [run_without_site_packages, run_in_process_without_pyyaml])
def test_full_audit_names_missing_yaml_dependency_without_a_traceback(checkout, fake_home, check):
    result = check(checkout, fake_home)

    output = result.stdout + result.stderr
    traceback_lines = sum("Traceback" in line for line in output.splitlines())
    names_dependency = any(
        "yaml" in line and any(word in line for word in ("missing", "install", "require", "unavailable", "not found"))
        for line in output.lower().splitlines()
    )
    assert result.returncode == 1, result
    assert traceback_lines == 0, output
    assert names_dependency, result
    assert "All budgets met" not in output


def test_checkout_counts_its_own_roles_and_global_symlink_once(checkout, fake_home):
    agent(fake_home, "installed")
    (checkout / "agents" / "alias.md").symlink_to("reviewer.md")
    generated = checkout / ".generated" / "codex" / "agents"
    generated.mkdir(parents=True)
    (generated / "reviewer.toml").write_text('name = "reviewer"\n')
    skill(checkout, "synced/bucket/upstream")

    result = run_check(checkout, fake_home)

    assert [measured(result.stdout, label) for label in COMPONENTS] == ["2", "9", "3", "0"]
    assert measured(result.stdout, TOTAL) == "14"
    assert measured(result.stdout, CONTRACT) == "0 of 3"
    assert result.returncode == 0


@pytest.mark.parametrize("missing", ["Explore", "general-purpose"])
def test_partial_agent_inventory_names_the_missing_required_role(checkout, fake_home, missing):
    (checkout / "agents" / f"{missing}.md").unlink()

    result = run_check(checkout, fake_home)

    assert result.returncode == 1
    assert missing in result.stdout + result.stderr


@pytest.mark.parametrize("redirect", ["directory", "role"])
def test_checkout_rejects_external_agent_sources_before_contract_reporting(checkout, fake_home, redirect):
    directory = checkout / "agents"
    outside = checkout.parent / "outside"
    if redirect == "directory":
        directory.rename(outside)
        directory.symlink_to(outside, target_is_directory=True)
    else:
        outside.mkdir()
        role = directory / "Explore.md"
        role.rename(outside / role.name)
        role.symlink_to(outside / role.name)
    external_role = outside / "Explore.md"
    external_role.write_text(external_role.read_text().replace("name: Explore", "name: private-role"))

    result = run_check(checkout, fake_home)

    output = result.stdout + result.stderr
    assert result.returncode == 1
    assert "agents" in output.lower()
    assert "private-role" not in output
    assert not table_row(result.stdout, CONTRACT)
    assert not table_row(result.stdout, AGENTS)


def test_installed_audit_follows_inventory_links_and_requires_every_standard(checkout, fake_home, monkeypatch):
    installed = fake_home / ".claude"
    (installed / "CLAUDE.md").symlink_to(checkout / "AGENTS.md")
    for name in ("agents", "skills"):
        (installed / name).rmdir()
        (installed / name).symlink_to(checkout / name, target_is_directory=True)
    (checkout / "skills" / "proof-standards" / "SKILL.md").unlink()
    run = subprocess.run
    suite_calls = []

    def run_with_fake_suite(command, **kwargs):
        if Path(command[0]).name == "run-tests.py":
            suite_calls.append(command)
            output = "xdist: 1 workers, 1 items\npytest: 1 passed, 0 failed, 0 skipped, 0 errors\n"
            return subprocess.CompletedProcess(command, 0, output)
        return run(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", run_with_fake_suite)
    result = perf_check_support.run_python_cli(CHECK_SCRIPT, env={**os.environ, "HOME": str(fake_home)})

    assert len(suite_calls) == 1
    assert result.returncode == 1
    assert "proof-standards" in result.stdout + result.stderr


@pytest.mark.parametrize("codex_only,expected", [
    (False, (f"| {AGENTS} | 31 | 31 | OK |", "42", 0)),
    (True, (f"| {AGENTS} | 32 | 31 | OVER |", "43", 1)),
])
def test_shared_roles_count_once_and_codex_only_roles_can_exceed_the_agent_limit(
    checkout, fake_home, codex_only, expected,
):
    expected_row, expected_total, exit_code = expected
    for number in range(28):
        agent(checkout, f"reviewer-{number}")
    directory = checkout / "codex" / "agents"
    directory.mkdir(parents=True)
    (directory / "reviewer.toml").write_text('name = "reviewer"\ndescription = "Review cases."\n')
    (directory / "alias.toml").symlink_to("reviewer.toml")
    if codex_only:
        (directory / "second-opinion.toml").write_text(
            'name = "second-opinion"\ndescription = "Review findings."\ndeveloper_instructions = "Review cases."\n'
        )

    result = run_check(checkout, fake_home)

    assert table_row(result.stdout, AGENTS) == expected_row
    assert measured(result.stdout, TOTAL) == expected_total
    assert measured(result.stdout, CONTRACT) == "0 of 31"
    assert result.returncode == exit_code


@pytest.mark.parametrize("invalid_role,failures,exit_code", [
    (False, "0 of 3", 0),
    (True, "1 of 3", 1),
])
def test_checkout_validates_canonical_roles_even_when_installed_and_checkout_checkers_fail(
    checkout, fake_home, invalid_role, failures, exit_code,
):
    installed = fake_home / ".claude" / "scripts" / "check-agent-contract.py"
    installed.unlink()
    installed.symlink_to("/usr/bin/false")
    (checkout / "scripts").mkdir()
    (checkout / "scripts" / installed.name).symlink_to("/usr/bin/false")
    if invalid_role:
        (checkout / "agents" / "reviewer.md").write_text("Missing required metadata.\n")

    result = run_check(checkout, fake_home)

    assert measured(result.stdout, CONTRACT) == failures
    assert result.returncode == exit_code
    if invalid_role:
        assert "== reviewer.md" in result.stdout


def test_full_audit_reports_a_failed_agent_contract_checker(checkout, fake_home, monkeypatch):
    run_helper = perf_check_support.run_helper_cli

    def fail_contract_check(command, **kwargs):
        if Path(command[0]).name == "check-agent-contract.py":
            return subprocess.CompletedProcess(command, 2, b"", None)
        return run_helper(command, **kwargs)

    monkeypatch.setattr(perf_check_support, "run_helper_cli", fail_contract_check)

    result = run_check(checkout, fake_home)

    assert result.returncode == 1
    assert "Agent contract check failed" in result.stdout
    assert "All budgets met" not in result.stdout


@pytest.mark.parametrize("content", [
    pytest.param("Review cases.\n", id="plain-prose"),
    pytest.param("---\ndescription: Review cases.\n" + MANUAL + "---\n", id="missing-name"),
    pytest.param("---\nname: triage-cases\n" + MANUAL + "---\n", id="missing-description"),
    pytest.param("---\nname: null\ndescription: Review cases.\n" + MANUAL + "---\n", id="null-name"),
    pytest.param("---\nname: triage-cases\ndescription: null\n" + MANUAL + "---\n", id="null-description"),
    pytest.param("---\nname: triage-cases\ndescription: false\n" + MANUAL + "---\n", id="boolean-description"),
    pytest.param("  \n\t", id="blank-skill"),
    pytest.param("---\n---\nVerify cases.\n", id="empty-frontmatter"),
    pytest.param(
        "---\nname: triage-cases\ndescription: [\n" + MANUAL + "---\nVerify cases.\n",
        id="malformed-description-before-manual-invocation",
    ),
    pytest.param(
        "---\nname: triage-cases\ndescription: Review cases.\n\n# Review cases\n" + MANUAL,
        id="unclosed-frontmatter",
    ),
    pytest.param(
        "---\nname: triage-cases\ndescription: Review cases.\ndisable-model-invocation: sometimes\n---\nVerify cases.\n",
        id="invalid-invocation",
    ),
    pytest.param(
        "---\nname: triage-cases\ndescription: Review cases.\n" + MANUAL
        + "disable-model-invocation: false\n---\nVerify cases.\n",
        id="duplicate-invocation",
    ),
])
def test_full_audits_name_unverifiable_skills_and_withhold_invocation_and_load_totals(
    checkout, fake_home, content,
):
    write_skill(checkout, "triage-cases", content)

    result = run_check(checkout, fake_home)

    assert result.returncode == 1
    output = result.stdout + result.stderr
    assert any("triage-cases" in line and any(reason in line.lower() for reason in (
        "empty", "blank", "invalid", "unclosed", "duplicate", "missing", "malformed",
    )) for line in output.splitlines())
    assert measured(result.stdout, SKILLS) == "N/A"
    assert measured(result.stdout, TOTAL) == "N/A"
    assert "All budgets met" not in result.stdout


@pytest.mark.parametrize("directory_and_name,description,invocation", [
    pytest.param(("triage-cases", "review-cases"), "Review cases.", MANUAL, id="directory-mismatch"),
    pytest.param(("triage_cases", "triage_cases"), "Review cases.", MANUAL, id="invalid-slug"),
    pytest.param(("a" * 65, "a" * 65), "Review cases.", MANUAL, id="65-character-name"),
    pytest.param(("triage-cases", "triage-cases"), "a" * 251, MANUAL, id="251-character-description"),
    pytest.param(("triage-cases", "triage-cases"), "Review cases.", MANUAL + "  extra\n", id="continued-flag"),
])
def test_invalid_manual_skills_withhold_discovery_and_combined_load(
    checkout, fake_home, directory_and_name, description, invocation,
):
    directory, name = directory_and_name
    content = f"---\nname: {name}\ndescription: {description}\n{invocation}---\nVerify cases.\n"
    write_skill(checkout, directory, content)

    result = run_check(checkout, fake_home)

    assert result.returncode == 1
    assert directory in result.stdout + result.stderr
    assert measured(result.stdout, SKILLS) == "N/A"
    assert measured(result.stdout, TOTAL) == "N/A"


def test_yaml_errors_identify_the_skill_without_printing_private_metadata(checkout, fake_home):
    write_skill(checkout, "triage-cases", "---\nname: triage-cases\ndescription: [private-case-marker\n---\n")

    result = run_check(checkout, fake_home)

    output = result.stdout + result.stderr
    assert result.returncode == 1
    assert "triage-cases" in output
    assert "private-case-marker" not in output


@pytest.mark.parametrize("declaration,expected_sum,exit_code", [
    ("", "N/A", 1),
    ("instructions-budget: 7\n", "15", 0),
    ("instructions-budget: 193\n", "201", 1),
])
def test_only_a_top_level_budget_counts_when_the_description_quotes_a_budget(
    checkout, fake_home, declaration, expected_sum, exit_code,
):
    write_skill(checkout, "code-standards", (
        "---\nname: code-standards\ndescription: |-\n  instructions-budget: 1\n"
        + declaration + MANUAL + "---\n" + instructions(1)
    ))

    result = run_check(checkout, fake_home)

    assert measured(result.stdout, DECLARED) == expected_sum
    assert result.returncode == exit_code
    if not declaration:
        assert "code-standards has a missing or invalid instructions-budget" in result.stdout
    elif exit_code:
        assert "- Common declared instructions-budget sum measured 201 over limit 200 (+1)" in result.stdout


def test_missing_description_withholds_the_sum_without_advising_a_duplicate_budget(checkout, fake_home):
    header = "---\nname: code-standards\ninstructions-budget: 7\n---\n"
    write_skill(checkout, "code-standards", header + instructions(1))

    result = run_check(checkout, fake_home)

    output = result.stdout + result.stderr
    assert result.returncode == 1
    assert any("code-standards" in line and "description" in line for line in output.splitlines())
    assert measured(result.stdout, DECLARED) == "N/A"
    assert "missing or invalid instructions-budget" not in output
    assert "no `instructions-budget` declared" not in output
    assert "Add `instructions-budget" not in output


@pytest.mark.parametrize("declaration", [
    pytest.param("", id="missing-budget"),
    pytest.param("instructions-budget: 1 extra\n", id="malformed-budget"),
])
def test_full_audits_withhold_the_declared_sum_when_a_common_budget_is_unverifiable(
    checkout, fake_home, declaration,
):
    skill(checkout, "code-standards", metadata=declaration + MANUAL)

    result = run_check(checkout, fake_home)

    assert result.returncode == 1
    output = result.stdout + result.stderr
    assert any("code-standards" in line and "instructions-budget" in line for line in output.splitlines())
    assert not measured(result.stdout, DECLARED).isdigit()
    assert "All budgets met" not in result.stdout


@pytest.mark.parametrize("source", ["CLAUDE.md", "test-standards"])
@pytest.mark.parametrize("counts,expected", [
    pytest.param((4, 25), ("OK", 0), id="at-limit"),
    pytest.param((5, 31), ("OVER", 1), id="over-limit"),
])
def test_each_file_allows_at_most_sixteen_percent_critical_rules_before_rounding(
    tmp_path, fake_home, source, counts, expected,
):
    critical, marked = counts
    status, exit_code = expected
    critical_rule = (
        "- [Instruction] CRITICAL: Verify the result.\n"
        "  - [Why] Errors can propagate.\n"
    )
    rules = critical_rule * critical + instructions(marked - critical)
    if source == "CLAUDE.md":
        fixture = new_fixture(tmp_path, rules)
    else:
        fixture = new_fixture(tmp_path, instructions(1))
        skill(fixture, source, count=0, metadata="instructions-budget: 32\n", body=rules)

    result = run_check(fixture, fake_home)

    assert row_cell(table_row(result.stdout, f"{source} CRITICAL ratio"), 4) == status
    assert result.returncode == exit_code


def test_unrelated_projects_can_lack_personal_guidance_and_roles(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, "")
    (fixture / "CLAUDE.md").unlink()
    skill(fixture, "review")
    (fake_home / ".claude" / "agents").rmdir()

    result = run_check(fixture, fake_home)

    assert result.returncode == 0


@pytest.mark.parametrize("fault,source", [
    ("missing", "CLAUDE.md"),
    ("omitted", "proof-standards"),
    ("empty", "agents"),
    ("partial", "SKILL.md"),
    ("malformed", "code-standards"),
    ("weakened", "code-standards"),
    ("redefined", "unknown-standards"),
])
def test_full_audits_identify_each_unverifiable_input_and_fail(checkout, fake_home, fault, source):
    standard = checkout / "skills" / "code-standards" / "SKILL.md"
    if fault == "missing":
        (checkout / "CLAUDE.md").unlink()
        (checkout / "AGENTS.md").unlink()
    elif fault == "omitted":
        proof = checkout / "skills" / "proof-standards"
        (proof / "SKILL.md").unlink()
        proof.rmdir()
    elif fault == "empty":
        for role in (checkout / "agents").iterdir():
            role.unlink()
    elif fault == "partial":
        (checkout / "skills" / "unfinished").mkdir()
    elif fault == "malformed":
        standard.write_text(standard.read_text().replace("instructions-budget: 1", "instructions-budget: no"))
    elif fault == "weakened":
        skill(checkout, "code-standards", 3, "instructions-budget: 2\n")
    else:
        skill(checkout, "unknown-standards", 2, "instructions-budget: 2\n")

    result = run_check(checkout, fake_home)

    assert result.returncode == 1
    output = result.stdout + result.stderr
    if fault == "weakened":
        assert "- code-standards: 3 [Instruction] (>2 budget)" in output
    assert any(source in line and any(reason in line.lower() for reason in (
        "missing", "empty", "failed", "invalid", "unclassified", "over", "not found", "required",
    )) for line in output.splitlines())
    assert "All budgets met" not in result.stdout
