import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support

PERSIST_TITLE = "should persist the agreement when the payload validates"
DLQ_TITLE = "should DLQ the message when the downstream returns 5xx"
CONFLICT_TITLE = "should report the lines conflict when repeated lines differ in %s"


def row(title, suite, group, ac_tokens, task_tokens):
    return f"{title}\t{suite} > {group} > {title}\t{ac_tokens}\t{task_tokens}"


PERSIST_ROW = row(PERSIST_TITLE, "AgreementSyncUseCase", "happy", "UTAC-1", "T3")
DLQ_ROW = row(DLQ_TITLE, "AgreementSyncUseCase", "failure", "UTAC-4", "T5")


def write_plan(tmp_path, name, design_body):
    path = tmp_path / f"{name}.md"
    path.write_text(f"# Plan\n\n## Test Design\n\n{design_body}\n", encoding="utf-8")
    return path


def annotations(tmp_path, design_body, name):
    plan = write_plan(tmp_path, name, design_body)
    return support.run_cli(tmp_path, "extract-design-tests.py", "--annotations", plan)


def rows(result):
    return result.stdout.rstrip("\n")


class TestAnnotations:
    def test_should_print_the_bare_title_breadcrumb_ac_tokens_and_task_tokens_for_an_annotated_test(self, tmp_path):
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Happy cases
  it("{PERSIST_TITLE}");   // UTAC-1 T3
}});
```""", "single-annotation")

        assert rows(result) == PERSIST_ROW

    def test_should_space_join_multiple_ac_and_task_tokens_when_an_annotation_cites_several_of_each(self, tmp_path):
        title = "should persist the agreement under either governing AC"
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Happy cases
  it("{title}");   // UTAC-1 UTAC-2 T3 T4
}});
```""", "multi-token")

        assert rows(result) == row(title, "AgreementSyncUseCase", "happy", "UTAC-1 UTAC-2", "T3 T4")

    def test_should_keep_every_digit_of_a_two_digit_task_token(self, tmp_path):
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Happy cases
  it("{PERSIST_TITLE}");   // UTAC-1 T12
}});
```""", "two-digit-task")

        assert rows(result) == row(PERSIST_TITLE, "AgreementSyncUseCase", "happy", "UTAC-1", "T12")

    def test_should_ignore_the_on_demand_tag_when_extracting_ac_and_task_tokens(self, tmp_path):
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Failure scenarios
  it("{DLQ_TITLE}");     // UTAC-4 T5 [on-demand]
}});
```""", "on-demand-tag")

        assert rows(result) == DLQ_ROW

    def test_should_print_empty_ac_and_task_columns_for_every_row_of_an_unannotated_list_form_plan(self, tmp_path):
        result = annotations(tmp_path, """\
```
describe("check-thing", () => {
  // Happy cases
  it("should accept a valid path");
  // Failure scenarios
  it("should reject a missing path");
});
```""", "list-form")

        assert rows(result) == (
            "should accept a valid path\tcheck-thing > happy > should accept a valid path\t\t\n"
            "should reject a missing path\tcheck-thing > failure > should reject a missing path\t\t"
        )

    def test_should_extract_the_row_from_a_test_written_with_a_second_options_argument(self, tmp_path):
        title = "should reject the collection without a priceable item"
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Failure scenarios
  it("{title}", {{ expectFailure: true }});   // UTAC-2 T4
}});
```""", "two-arg-it")

        assert rows(result) == row(title, "AgreementSyncUseCase", "failure", "UTAC-2", "T4")

    def test_should_print_no_designed_test_row_for_a_prose_ac_direct_coder_review_marker(self, tmp_path):
        title = "should print the retry reminder when the session resumes"
        result = annotations(tmp_path, f"""\
```
describe("ReminderHook", () => {{
  // Happy cases
  it("{title}");   // UTAC-1 T2
  // UTAC-2 - prose, verified by direct-coder diff review, no test
}});
```""", "prose-marker")

        assert rows(result) == row(title, "ReminderHook", "happy", "UTAC-1", "T2")


class TestParameterizedTests:
    def test_should_keep_the_placeholder_in_a_single_line_parameterized_title(self, tmp_path):
        title = "should reject the agreement when %s is blank"
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Failure scenarios
  it.each(["modeloNegocio", "tipoContrato"])("{title}"); // UTAC-10 T4
}});
```""", "it-each-single-line")

        assert rows(result) == row(title, "AgreementSyncUseCase", "failure", "UTAC-10", "T4")

    def test_should_extract_a_parameterized_title_that_sits_on_the_line_after_its_cases(self, tmp_path):
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Failure scenarios
  it.each(["price", "discount", "targetUser"])(
    "{CONFLICT_TITLE}"); // UTAC-26 T4
}});
```""", "it-each-two-line")

        assert rows(result) == row(CONFLICT_TITLE, "AgreementSyncUseCase", "failure", "UTAC-26", "T4")

    def test_should_keep_extracting_a_plain_test_that_follows_a_two_line_parameterized_one(self, tmp_path):
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Failure scenarios
  it.each(["price", "discount"])(
    "{CONFLICT_TITLE}"); // UTAC-26 T4
  it("{DLQ_TITLE}");     // UTAC-4 T5
}});
```""", "it-after-it-each")

        assert rows(result) == (
            row(CONFLICT_TITLE, "AgreementSyncUseCase", "failure", "UTAC-26", "T4") + "\n" + DLQ_ROW
        )

    def test_should_extract_a_parameterized_title_written_without_a_cases_list(self, tmp_path):
        title = "should not record the sync when the use case rethrows: %s"
        result = annotations(tmp_path, f"""\
```
describe("SchoolSyncConsumer", () => {{
  // Failure scenarios
  it.each("{title}"); // UTAC-3 T3
}});
```""", "it-each-no-cases")

        assert rows(result) == row(title, "SchoolSyncConsumer", "failure", "UTAC-3", "T3")


class TestFences:
    def test_should_keep_reading_tests_after_a_fenced_line_that_starts_with_a_heading_marker(self, tmp_path):
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Happy cases
  it("{PERSIST_TITLE}");   // UTAC-1 T3
  ## not a real heading, just sample doc text quoted in the fence
  // Failure scenarios
  it("{DLQ_TITLE}");     // UTAC-4 T5
}});
```""", "fenced-heading-marker")

        assert rows(result) == f"{PERSIST_ROW}\n{DLQ_ROW}"

    def test_should_keep_reading_tests_after_a_mermaid_sample_inside_a_four_backtick_fence(self, tmp_path):
        result = annotations(tmp_path, f"""\
````
describe("AgreementSyncUseCase", () => {{
  // Happy cases
  it("{PERSIST_TITLE}");   // UTAC-1 T3
```mermaid
  ## not a real heading, just sample doc text quoted in the fence
  // Failure scenarios
  it("{DLQ_TITLE}");     // UTAC-4 T5
}});
````""", "longer-backtick-fence")

        assert rows(result) == f"{PERSIST_ROW}\n{DLQ_ROW}"

    def test_should_keep_reading_tests_after_a_three_tilde_sample_inside_a_four_tilde_fence(self, tmp_path):
        result = annotations(tmp_path, f"""\
~~~~
describe("AgreementSyncUseCase", () => {{
  // Happy cases
  it("{PERSIST_TITLE}");   // UTAC-1 T3
~~~
  ## not a real heading, just sample doc text quoted in the fence
  // Failure scenarios
  it("{DLQ_TITLE}");     // UTAC-4 T5
}});
~~~~""", "longer-tilde-fence")

        assert rows(result) == f"{PERSIST_ROW}\n{DLQ_ROW}"

    def test_should_keep_reading_tests_after_a_mermaid_info_string_line_inside_a_three_backtick_fence(self, tmp_path):
        result = annotations(tmp_path, f"""\
```
describe("AgreementSyncUseCase", () => {{
  // Happy cases
  it("{PERSIST_TITLE}");   // UTAC-1 T3
```mermaid
  ## not a real heading, just sample doc text quoted in the fence
  // Failure scenarios
  it("{DLQ_TITLE}");     // UTAC-4 T5
}});
```""", "info-string-line")

        assert rows(result) == f"{PERSIST_ROW}\n{DLQ_ROW}"

    def test_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof(self, tmp_path):
        result = annotations(tmp_path, """\
```
describe("fixture", () => {
  it("should accept a valid path");""", "unclosed-backtick")

        assert result.returncode == 2

    def test_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof(self, tmp_path):
        result = annotations(tmp_path, """\
~~~
describe("fixture", () => {
  it("should accept a valid path");""", "unclosed-tilde")

        assert result.returncode == 2
