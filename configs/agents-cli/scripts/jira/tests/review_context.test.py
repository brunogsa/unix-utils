import pytest
from jira_support import run_jira, run_jira_in_process

ISSUE_PATH = "/rest/api/3/issue/PROJ-123?fields=summary,description,parent&expand=renderedFields"
HELP = (
    "Usage: fetch-jira-review-context <jira-url|issue-key>\n"
    "\n"
    "Examples:\n"
    "  fetch-jira-review-context https://company.atlassian.net/browse/PROJ-123\n"
    "  fetch-jira-review-context PROJ-123\n"
)
KEY_ERROR = "Expected format: PROJ-123 or https://company.atlassian.net/browse/PROJ-123\n"
RENDERED_DESCRIPTION = (
    '<h2><a name="Goal"></a>Goal</h2>\n\n'
    "<p>Retry &amp; log each   charge.</p>\n\n"
    "<p>Steps:<br/>\none</p>\n\n"
    "<ul>\n"
    "\t<li>First &lt;step&gt;</li>\n"
    "\t<li>Second &quot;fast&quot;&nbsp;path</li>\n"
    "</ul>"
)


@pytest.mark.parametrize("args", [[], [""], ["--help"], ["-h"]], ids=["none", "empty", "--help", "-h"])
def test_prints_usage_to_stdout_with_exit_zero_without_an_issue(env, jira, args):
    result = run_jira_in_process(env, "fetch-jira-review-context", *args)

    assert result.returncode == 0
    assert result.stdout == HELP
    assert jira.requests == []


def test_renders_the_card_with_its_parent_and_the_description_converted_to_markdown(env, jira):
    jira.reply("GET", ISSUE_PATH, 200, {
        "key": "PROJ-123",
        "fields": {"summary": "Retry failed charges", "parent": {"key": "PROJ-100", "fields": {"summary": "Payments reliability"}}},
        "renderedFields": {"description": RENDERED_DESCRIPTION},
    })

    result = run_jira(env, "fetch-jira-review-context", "PROJ-123")

    assert result.returncode == 0
    assert result.stdout == (
        "## Jira Card: PROJ-123 - Retry failed charges\n"
        "\n"
        "**Parent**: PROJ-100 - Payments reliability\n"
        "\n"
        "### Description\n"
        "\n"
        "## Goal\n"
        "\n"
        "Retry & log each   charge.\n"
        "\n"
        "Steps:\n"
        "\n"
        "one\n"
        "\n"
        "- First <step>\n"
        "\n"
        '- Second "fast" path\n'
    )


def test_takes_the_key_from_a_browse_url_and_renders_only_the_title_without_parent_or_description(env, jira):
    jira.reply("GET", ISSUE_PATH, 200, {"key": "PROJ-123", "fields": {"summary": "Retry failed charges"}})

    result = run_jira_in_process(env, "fetch-jira-review-context", "https://acme.atlassian.net/browse/PROJ-123?focusedCommentId=5")

    assert result.returncode == 0
    assert result.stdout == "## Jira Card: PROJ-123 - Retry failed charges\n\n"


def test_rejects_a_lowercase_key_with_the_expected_format(env, jira):
    result = run_jira_in_process(env, "fetch-jira-review-context", "proj-123")

    assert result.returncode == 1
    assert result.stderr == "Error: Could not parse issue key from: proj-123\n" + KEY_ERROR
    assert jira.requests == []


def test_rejects_a_url_without_an_issue_key_with_the_expected_format(env, jira):
    url = "https://acme.atlassian.net/jira/software/projects/PROJ/boards/7"

    result = run_jira_in_process(env, "fetch-jira-review-context", url)

    assert result.returncode == 1
    assert result.stderr == f"Error: Could not parse issue key from: {url}\n" + KEY_ERROR
    assert jira.requests == []


def test_stops_before_any_request_when_the_token_is_unset(env, jira):
    env.pop("JIRA_API_TOKEN")

    result = run_jira(env, "fetch-jira-review-context", "PROJ-123")

    assert result.returncode == 1
    assert result.stderr.startswith("Error: JIRA_API_TOKEN environment variable is not set.\n")
    assert jira.requests == []


def test_exits_one_with_the_jira_message_for_a_missing_issue(env):
    result = run_jira_in_process(env, "fetch-jira-review-context", "PROJ-123")

    assert result.returncode == 1
    assert result.stdout == ""
    assert "Issue does not exist" in result.stderr


def test_exits_one_with_the_status_and_prints_no_card_when_jira_answers_with_an_html_page(env, jira):
    jira.reply("GET", ISSUE_PATH, 500, "<html><body><h1>500 Internal Server Error</h1></body></html>")

    result = run_jira_in_process(env, "fetch-jira-review-context", "PROJ-123")

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Jira API returned HTTP 500\n"


def test_exits_one_naming_the_key_when_jira_returns_an_issue_without_fields(env, jira):
    jira.reply("GET", ISSUE_PATH, 200, {"id": "10042", "key": "PROJ-123"})

    result = run_jira_in_process(env, "fetch-jira-review-context", "PROJ-123")

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Jira returned an unreadable issue for PROJ-123\n"
