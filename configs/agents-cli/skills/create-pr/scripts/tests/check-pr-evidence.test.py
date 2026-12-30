import importlib
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parent.parent / "check-pr-evidence.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
COMMAND = [sys.executable, str(SCRIPT)]

COVERAGE_LINE = "12 tests added, covering 5 acceptance criteria."
FENCE = "\x60\x60\x60"


@dataclass
class Run:
    code: int
    out: str
    err: str

    def out_hits(self, text):
        return sum(text in line for line in self.out.splitlines())

    def err_starts(self, text):
        return sum(line.startswith(text) for line in self.err.splitlines())


@pytest.fixture
def check_env(tmp_path, child_process_env):
    home = tmp_path / "home"
    home.mkdir()

    def environment(locale="en_US.UTF-8"):
        return child_process_env({"PATH": os.environ.get("PATH", ""), "HOME": str(home), "LANG": locale, "LC_ALL": locale})

    return environment


@pytest.fixture
def check(check_env):
    def run(*args):
        result = run_python_cli(SCRIPT, *args, env=check_env())
        return Run(result.returncode, result.stdout, result.stderr)

    return run


@pytest.fixture
def check_process(check_env):
    def run(*args, locale="en_US.UTF-8"):
        result = subprocess.run([*COMMAND, *map(str, args)], capture_output=True, encoding="utf-8", env=check_env(locale))
        return Run(result.returncode, result.stdout, result.stderr)

    return run


@pytest.fixture
def write(tmp_path):
    def write_file(name, text):
        path = tmp_path / name
        path.write_text(text + "\n", encoding="utf-8")
        return path

    return write_file


def evidences(*parts):
    return "## Evidences\n\n" + "\n\n".join(parts)


def risk_block(summary, details="<details>"):
    return f"{details}\n<summary>{summary}</summary>\n\nThe change rewrites how stored invoice totals are rounded.\n\n</details>"


def scenario_block(number, flow, check_text):
    return (
        f'<a id="scenario-{number}"></a>\n<details>\n<summary>Scenario {number} - {flow}: {check_text}</summary>\n\n'
        f"2026-11-20T10:0{number}:00-03:00, stage.erp.example.com\n\n{FENCE}text\n{check_text} -> ok\n{FENCE}\n\n</details>"
    )


def scenarios(*blocks):
    """Joins blocks with no newline between them: the Bash
    suite's command substitutions stripped each block's trailing
    newlines, so the next anchor shares a line with the previous
    `</details>`."""
    return "".join(scenario_block(*block) for block in blocks)


GROUPED_FIVE = (
    (1, "Invoice rounding", "seed an invoice"),
    (2, "Invoice rounding", "round its total"),
    (3, "Invoice rounding", "read the stored total"),
    (4, "CSV export", "export the CSV"),
    (5, "CSV export", "read the CSV header"),
)
FLOW_ORDER = "Invoice rounding,CSV export"

RUN_EVIDENCE = (
    "# Evidence\n\n2026-11-20T10:00:00-03:00, stage.erp.example.com\n\n"
    f"{FENCE}text\nround_total(1058.335) -> 1058.34\nstored_total -> 1058.34\n{FENCE}"
)
PASTED_RUN = (
    f"{FENCE}text\nround_total(1058.335) -> 1058.34\nstored_total -> 1058.34\n{FENCE}"
)
LINT_OUTPUT_BLOCK = f"<details>\n<summary>lint output</summary>\n\n{FENCE}text\neslint . -> 0 problems\n{FENCE}\n\n</details>"


PTBR_EVIDENCE_SECTION = """## Evidências

### Testes automatizados

<details>
<summary>Resultados por arquivo</summary>

#### Preexistentes

##### [checkout.spec.ts](https://github.com/owner/repo/blob/abc1234/checkout.spec.ts)

Commit: `0123456789abcdef0123456789abcdef01234567`

- `rejects an expired quote` (Nível 2, encontrado no código)

#### Novos ou alterados

- Nenhum.

</details>

### Evidências manuais

- Nenhum.

### Lacunas de verificação

#### Antes do merge

- Recusa pelo provedor · Nível 2 (inspeção de código) / Nível 6 (execução em QA) · Enviar a cotação vencida ao provedor em QA.

### Nível de risco

**Categoria de entrega** Backend e integrações · Nível 2 (inspeção de código) / Nível 6 (execução com o provedor real)

**Falta para o nível exigido** Falta executar o fluxo com o provedor real.

<details>
<summary>Risco: Médio</summary>

Uma resposta fora do prazo pode atrasar a finalização da compra. Reverter a versão restaura o fluxo anterior. Falta medir a resposta real.

</details>

### Guia de review

<details>
<summary>Arquivos recomendados</summary>

- [checkout.ts:42](https://github.com/owner/repo/blob/abc1234/checkout.ts#L42) Este arquivo coordena a finalização da compra após consultar o provedor. O PR retoma a finalização quando a primeira consulta excede o prazo e a tentativa seguinte recebe uma resposta.

</details>
"""


def ptbr_evidence_section():
    return PTBR_EVIDENCE_SECTION


def test_should_pass_a_scenario_whose_block_pastes_a_fenced_response_body(check, write):
    body = write("happy-fenced-artifact.md", evidences(
        COVERAGE_LINE,
        '<a id="scenario-1"></a>\n<details>\n<summary>Scenario 1 - kit-less collection against Oracle EBS on stage</summary>\n\n'
        "Ran a kit-less collection against Oracle EBS on stage, 2026-09-18 14:02 UTC.\n\n"
        f'`POST /v1/collections` → `201 Created`:\n\n{FENCE}json\n{{ "collectionId": 88421, "totalItems": 3 }}\n{FENCE}\n\n</details>',
    ))
    assert check(body).code == 0


def test_should_pass_a_scenario_whose_only_artifact_is_a_screenshot(check, write):
    body = write("happy-image-artifact.md", evidences(
        '<a id="scenario-1"></a>\n<details>\n<summary>Scenario 1 - invoice drawer on stage</summary>\n\n'
        "Opened the invoice drawer on stage, 2026-09-18, and read back the rendered total.\n\n"
        "![invoice drawer showing R$ 1.058,33](https://user-images.githubusercontent.com/1/drawer.png)\n\n</details>",
    ))
    assert check(body).code == 0


def test_should_fail_and_name_a_scenario_whose_only_fence_is_a_mermaid_diagram_since_a_diagram_is_not_evidence_of_a_run(check, write):
    body = write("mermaid-is-not-evidence.md", evidences(
        '<a id="scenario-1"></a>\n<details>\n<summary>Scenario 1 - sync flow walked on stage</summary>\n\n'
        "Walked the sync flow on stage, 2026-09-18, and confirmed each hop.\n\n"
        f"{FENCE}mermaid\ngraph LR\n  A[collection] --> B[Oracle EBS]\n{FENCE}\n\n</details>",
    ))
    run = check(body)
    assert run.code == 3
    assert run.out_hits("scenario 1") == 1


def test_should_fail_and_name_a_scenario_that_narrates_findings_in_prose_bullets_with_no_pasted_artifact(check, write):
    body = write("regression-narrated-findings.md", evidences(
        '<a id="scenario-1"></a>\n<details>\n<summary>Scenario 1 - kit-less collection shapes against Oracle EBS and SGE</summary>\n\n'
        "Ran four kit-less-collection shapes against Oracle EBS and three against SGE\n"
        "directly on stage, 2026-09-18, reading back each ERP response.\n\n"
        "- Oracle EBS accepted all four shapes and returned the professor lines.\n"
        "- SGE rejected the kit-less shape and returned a validation error.\n"
        "- No duplicate agreements were created by either ERP.\n\n</details>",
    ))
    run = check(body)
    assert run.code == 3
    assert run.out_hits("scenario 1") == 1


def test_should_fail_and_name_the_target_of_a_scenario_link_that_points_at_no_anchor(check, write):
    body = write("dangling-scenario-link.md", "## Acceptance criteria\n\n> Covered by [manual tests](#scenario-2).\n\n" + evidences(
        '<a id="scenario-1"></a>\n<details>\n<summary>Scenario 1 - kit-less collection against Oracle EBS on stage</summary>\n\n'
        f"Ran it on stage, 2026-09-18.\n\n{FENCE}text\n201 Created\n{FENCE}\n\n</details>",
    ))
    run = check(body)
    assert run.code == 3
    assert run.out_hits("scenario 2") == 1


def test_should_warn_with_exit_2_when_a_scenario_carries_an_artifact_but_no_date_anywhere_in_its_block(check, write):
    body = write("artifact-without-date.md", evidences(
        '<a id="scenario-1"></a>\n<details>\n<summary>Scenario 1 - kit-less collection against Oracle EBS on stage</summary>\n\n'
        f'`POST /v1/collections` → `201 Created`:\n\n{FENCE}json\n{{ "collectionId": 88421 }}\n{FENCE}\n\n</details>',
    ))
    assert check(body).code == 2


def test_should_pass_a_fully_automated_body_whose_evidences_carries_only_the_counted_tests_line(check, write):
    body = write("fully-automated.md", evidences("12 tests added, covering the 5 acceptance criteria in the appendix."))
    assert check(body).code == 0


def test_should_exit_1_with_nothing_on_stdout_when_the_file_does_not_exist(check_process, tmp_path):
    run = check_process(tmp_path / "does-not-exist.md")
    assert run.code == 1
    assert run.out == ""


def test_should_exit_1_when_called_with_no_argument(check):
    assert check().code == 1


@pytest.mark.parametrize(
    ("option", "message"),
    [
        ("--risk", "error: --risk needs a tier"),
        ("--evidence-file", "error: --evidence-file needs a path"),
        ("--flow-order", "error: --flow-order needs a comma-separated flow list"),
        ("--ci-badges", "error: --ci-badges needs a path"),
    ],
)
def test_should_exit_1_and_name_the_missing_value_when_an_option_is_the_last_argument(check, write, option, message):
    body = write("usage-no-value.md", evidences(COVERAGE_LINE))
    run = check(body, option)
    assert run.code == 1
    assert run.err_starts(message) == 1


@pytest.mark.parametrize(
    ("option", "missing", "message"),
    [
        ("--evidence-file", "no-such-evidence.md", "error: evidence file not found"),
        ("--ci-badges", "no-such-badges.txt", "error: CI badges file not found"),
    ],
)
def test_should_exit_1_and_say_so_when_an_option_names_a_file_that_does_not_exist(check, write, option, missing, message):
    body = write("usage-missing.md", evidences(COVERAGE_LINE))
    run = check(option, body.parent / missing, body)
    assert run.code == 1
    assert run.err_starts(message) == 1


def test_should_exit_1_and_name_the_rejected_tier_when_risk_is_not_low_medium_high_or_unknown(check, write):
    body = write("usage-risk-bogus.md", evidences(COVERAGE_LINE))
    run = check("--risk", "Bogus", body)
    assert run.code == 1
    assert run.err_starts("error: --risk takes Low, Medium, High or Unknown, got: Bogus") == 1


def test_should_print_the_usage_with_every_option_on_stdout_and_exit_0_when_asked_for_help(check_process):
    run = check_process("--help")
    assert run.code == 0
    assert "Usage:" in run.out
    for option in ("--risk <Low|Medium|High|Unknown>", "--evidence-file <path>", "--flow-order <flow,flow,...>", "--ci-badges <path>"):
        assert option in run.out


def test_should_print_the_usage_on_stderr_after_a_usage_error(check_process):
    run = check_process()
    assert run.err_starts("error: missing <file> argument") == 1
    assert "Usage:" in run.err


def test_should_pass_a_collapsed_risk_block_whose_summary_shows_the_stored_tier(check, write):
    body = write("risk-collapsed.md", evidences(risk_block("Risk: Medium"), COVERAGE_LINE))
    assert check("--risk", "Medium", body).code == 0


@pytest.mark.parametrize("locale", ["en_US.UTF-8", "C"])
def test_should_accept_the_pt_br_label_of_the_stored_risk_tier_under_a_utf8_or_c_locale(check_process, write, locale):
    body = write("risk-pt-br-label.md", evidences(risk_block("Risk: Médio")))
    assert check_process("--risk", "Medium", body, locale=locale).code == 0


def test_should_fail_when_the_description_has_no_risk_section(check, write):
    body = write("risk-missing.md", evidences(COVERAGE_LINE))
    assert check("--risk", "Medium", body).code == 3


def test_should_fail_when_the_risk_section_starts_expanded(check, write):
    body = write("risk-expanded.md", evidences(risk_block("Risk: Medium", details="<details open>")))
    assert check("--risk", "Medium", body).code == 3


def test_should_fail_when_the_risk_section_shows_a_tier_other_than_the_stored_one(check, write):
    body = write("risk-other-tier.md", evidences(risk_block("Risk: Low")))
    assert check("--risk", "Medium", body).code == 3


def test_should_fail_when_the_risk_section_gives_no_reason(check, write):
    body = write("risk-no-reasons.md", evidences("<details>\n<summary>Risk: Medium</summary>\n\n</details>"))
    assert check("--risk", "Medium", body).code == 3


def test_should_fail_when_the_risk_block_sits_under_context_and_evidences_holds_only_the_coverage_line(check, write):
    body = write("risk-under-context.md", f"## Context\n\n{risk_block('Risk: Medium')}\n\n" + evidences(COVERAGE_LINE))
    assert check("--risk", "Medium", body).code == 3


def test_should_fail_when_the_coverage_line_comes_before_the_risk_block_under_evidences(check, write):
    body = write("risk-after-coverage-line.md", evidences(COVERAGE_LINE, risk_block("Risk: Medium")))
    assert check("--risk", "Medium", body).code == 3


def test_should_pass_a_pt_br_evidence_section_with_a_risk_level_heading_that_the_shared_evidence_checker_accepts(check, write):
    body = write("ptbr-shared-section.md", ptbr_evidence_section())
    assert check("--risk", "Medium", body).code == 0


def test_unknown_risk_accepts_a_draft_labeled_nao_avaliado(check, write):
    body = write("draft.md", ptbr_evidence_section().replace("Risco: Médio", "Risco: Não avaliado"))

    assert check("--risk", "Unknown", body).code == 0


def test_unknown_risk_rejects_a_draft_labeled_alto(check, write):
    body = write("draft.md", ptbr_evidence_section().replace("Risco: Médio", "Risco: Alto"))

    run = check("--risk", "Unknown", body)

    assert run.code == 3
    assert run.out_hits(f"  {body}: expected collapsed Risco: Não avaliado") == 1


def test_should_report_the_shared_evidence_checkers_finding_as_bad_structure_when_the_pt_br_risk_tier_differs(check, write):
    body = write("ptbr-shared-section-other-tier.md", ptbr_evidence_section())
    run = check("--risk", "Low", body)
    assert run.code == 3
    assert run.out_hits(f"  {body}: expected collapsed Risco: Baixo") == 1


def test_should_pass_when_the_runs_verbatim_output_sits_in_a_collapsed_block_under_evidences(check, write):
    evidence_file = write("proof_invoice-rounding.md", RUN_EVIDENCE)
    body = write("evidence-collapsed.md", evidences(
        COVERAGE_LINE,
        "<details>\n<summary>Verification run - round its total</summary>\n\n"
        f"2026-11-20T10:00:00-03:00, stage.erp.example.com\n\n{PASTED_RUN}\n\n</details>",
    ))
    assert check("--evidence-file", evidence_file, body).code == 0


def test_should_fail_when_the_runs_output_sits_in_an_expanded_block(check, write):
    evidence_file = write("proof_invoice-rounding.md", RUN_EVIDENCE)
    body = write("evidence-expanded.md", evidences(
        f"<details open>\n<summary>Verification run - round its total</summary>\n\n{PASTED_RUN}\n\n</details>",
    ))
    assert check("--evidence-file", evidence_file, body).code == 3


def test_should_fail_when_the_block_paraphrases_the_run_instead_of_pasting_its_output(check, write):
    evidence_file = write("proof_invoice-rounding.md", RUN_EVIDENCE)
    body = write("evidence-paraphrased.md", evidences(
        f"<details>\n<summary>Verification run - round its total</summary>\n\n{FENCE}text\nrounded to 1058.34\n{FENCE}\n\n</details>",
    ))
    assert check("--evidence-file", evidence_file, body).code == 3


def test_should_fail_when_the_run_sits_outside_the_evidences_section(check, write):
    evidence_file = write("proof_invoice-rounding.md", RUN_EVIDENCE)
    body = write("evidence-outside-evidences.md", (
        f"## Context\n\n<details>\n<summary>Verification run - round its total</summary>\n\n{PASTED_RUN}\n\n</details>\n\n"
        + evidences(COVERAGE_LINE)
    ))
    assert check("--evidence-file", evidence_file, body).code == 3


def test_should_fail_and_say_there_is_no_run_to_copy_when_the_evidence_file_holds_only_a_diagram(check, write):
    evidence_file = write("proof_invoice-rounding.md", f"# Evidence\n\n{FENCE}mermaid\ngraph TD; A-->B\n{FENCE}")
    body = write("evidence-diagram-only.md", evidences(
        COVERAGE_LINE,
        f"<details>\n<summary>Verification run - round its total</summary>\n\n{FENCE}text\nround_total(1058.335) -> 1058.34\n{FENCE}\n\n</details>",
    ))
    run = check("--evidence-file", evidence_file, body)
    assert run.code == 3
    assert run.out_hits("HOLDS NO FENCED RUN") == 1


def test_should_fail_when_the_pasted_blocks_first_line_only_ends_with_the_evidence_runs_first_line(check, write):
    evidence_file = write("proof_edited-first-line.md", (
        f"# Evidence\n\n{FENCE}text\nstored_total -> 1058.34\nround_total(1058.335) -> 1058.34\n{FENCE}"
    ))
    body = write("evidence-first-line-edited.md", evidences(
        "<details>\n<summary>Verification run - round its total</summary>\n\n"
        f"{FENCE}text\nold stored_total -> 1058.34\nround_total(1058.335) -> 1058.34\n{FENCE}\n\n</details>",
    ))
    assert check("--evidence-file", evidence_file, body).code == 3


def test_should_pass_and_count_5_collapsed_scenarios_past_the_old_cap_of_3_grouped_riskiest_flow_first(check, write):
    body = write("grouped-riskiest-first.md", evidences(risk_block("Risk: High"), COVERAGE_LINE, scenarios(*GROUPED_FIVE)))
    run = check("--risk", "High", "--flow-order", FLOW_ORDER, body)
    assert run.code == 0
    assert run.out_hits("5 manual scenarios") == 1


@pytest.mark.parametrize("tier", ["Low", "Medium"])
def test_should_show_the_same_5_scenarios_when_the_pr_rates_low_or_medium(check, write, tier):
    body = write(f"grouped-tier-{tier}.md", evidences(risk_block(f"Risk: {tier}"), COVERAGE_LINE, scenarios(*GROUPED_FIVE)))
    assert check("--risk", tier, "--flow-order", FLOW_ORDER, body).code == 0


def test_should_fail_and_name_the_out_of_order_flow_when_the_lower_risk_flows_group_comes_first(check, write):
    lowest_first = (*GROUPED_FIVE[3:], *GROUPED_FIVE[:3])
    body = write("grouped-lowest-first.md", evidences(COVERAGE_LINE, scenarios(*lowest_first)))
    run = check("--flow-order", FLOW_ORDER, body)
    assert run.code == 3
    assert run.out_hits("OUT OF ORDER") == 1


def test_should_fail_when_a_flows_entries_are_split_by_another_flows(check, write):
    body = write("scattered-flow.md", evidences(COVERAGE_LINE, scenarios(
        (1, "Invoice rounding", "seed an invoice"),
        (2, "CSV export", "export the CSV"),
        (3, "Invoice rounding", "round its total"),
    )))
    assert check("--flow-order", FLOW_ORDER, body).code == 3


def test_should_fail_when_the_same_check_is_shown_twice(check, write):
    body = write("repeated-check.md", evidences(COVERAGE_LINE, scenarios(
        (1, "Invoice rounding", "round its total"),
        (2, "Invoice rounding", "round its total"),
    )))
    assert check("--flow-order", "Invoice rounding", body).code == 3


def test_should_fail_when_a_group_comes_before_the_automated_coverage_line(check, write):
    body = write("group-before-coverage-line.md", evidences(scenarios((1, "Invoice rounding", "seed an invoice")) + "\n" + COVERAGE_LINE))
    assert check("--flow-order", "Invoice rounding", body).code == 3


def test_should_fail_a_group_above_the_coverage_line_even_when_a_context_paragraph_sits_above_evidences(check, write):
    body = write("context-paragraph-before-evidences.md", (
        "## Context\n\nRounds invoice totals half-up before storing them.\n\n"
        + evidences(scenarios((1, "Invoice rounding", "seed an invoice")) + "\n" + COVERAGE_LINE)
    ))
    assert check("--flow-order", "Invoice rounding", body).code == 3


def test_should_fail_and_name_a_scenario_flow_missing_from_the_flow_order(check, write):
    body = write("unlisted-flow.md", evidences(COVERAGE_LINE, scenarios((1, "Unlisted flow", "x"))))
    run = check("--flow-order", "Invoice rounding", body)
    assert run.code == 3
    assert run.out_hits('FLOW NOT IN THE ORDER GIVEN - "Unlisted flow"') == 1


def test_should_fail_and_flag_an_empty_flow_when_a_scenario_summary_names_no_flow_before_a_colon(check, write):
    body = write("summary-without-flow.md", evidences(
        COVERAGE_LINE,
        '<a id="scenario-1"></a>\n<details>\n<summary>Scenario 1 - export the CSV</summary>\n\n'
        f"2026-11-20T10:01:00-03:00, stage.erp.example.com\n\n{FENCE}text\nexport the CSV -> ok\n{FENCE}\n\n</details>",
    ))
    run = check("--flow-order", "Invoice rounding", body)
    assert run.code == 3
    assert run.out_hits('FLOW NOT IN THE ORDER GIVEN - ""') == 1


def test_should_fail_and_name_the_checker_when_a_finished_lint_badges_pasted_output_is_still_in_evidences(check, write):
    badges = write("badges.txt", "lint success")
    body = write("pasted-lint-output.md", evidences(COVERAGE_LINE, LINT_OUTPUT_BLOCK))
    run = check("--ci-badges", badges, body)
    assert run.code == 3
    assert run.out_hits("PASTED OUTPUT KEPT AFTER CI BADGE - drop the lint output") == 1


def test_should_treat_a_failure_badge_as_finished_too(check, write):
    badges = write("badges.txt", "lint failure")
    body = write("pasted-lint-output.md", evidences(COVERAGE_LINE, LINT_OUTPUT_BLOCK))
    assert check("--ci-badges", badges, body).code == 3


@pytest.mark.parametrize("conclusion", ["skipped", "cancelled", "timed_out", "neutral"])
def test_should_keep_the_pasted_output_when_the_badge_ended_without_a_verdict(check, write, conclusion):
    badges = write("badges.txt", f"lint {conclusion}")
    body = write("pasted-lint-output.md", evidences(COVERAGE_LINE, LINT_OUTPUT_BLOCK))
    assert check("--ci-badges", badges, body).code == 0


def test_should_pass_once_the_refresh_dropped_the_output_the_badge_replaces(check, write):
    badges = write("badges.txt", "lint success")
    body = write("dropped-lint-output.md", evidences(COVERAGE_LINE))
    assert check("--ci-badges", badges, body).code == 0


def test_should_keep_another_checkers_pasted_output_when_only_a_different_badge_finished(check, write):
    badges = write("badges.txt", "build success")
    body = write("other-checker-kept.md", evidences(COVERAGE_LINE, LINT_OUTPUT_BLOCK))
    assert check("--ci-badges", badges, body).code == 0


def test_should_fail_a_finished_badge_whose_checker_name_holds_a_space_when_its_output_is_still_pasted(check, write):
    badges = write("badges.txt", "Unit tests success")
    body = write("pasted-multi-word-output.md", evidences(
        COVERAGE_LINE,
        f"<details>\n<summary>Unit tests output</summary>\n\n{FENCE}text\n12 passed\n{FENCE}\n\n</details>",
    ))
    assert check("--ci-badges", badges, body).code == 3


SOURCE_SHA = "1111111111111111111111111111111111111111"
LATER_SHA = "2222222222222222222222222222222222222222"


@pytest.mark.parametrize(
    ("badge_sha", "expected_code"),
    [(SOURCE_SHA, 3), (LATER_SHA, 0)],
    ids=["completed badge at the same commit replaces the output", "badge at a later commit keeps the older output"],
)
def test_should_replace_pt_br_checker_output_only_with_a_badge_at_its_execution_commit(check, write, badge_sha, expected_code):
    body = write("pasted-lint-at-commit.md", (
        f"## Evidências\n\n<details>\n<summary>lint output</summary>\n\nCommit: `{SOURCE_SHA}` · Nível 4\n\n</details>"
    ))
    badges = write("badges.txt", f"lint success {badge_sha}")
    assert check("--ci-badges", badges, body).code == expected_code
