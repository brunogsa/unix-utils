import json

from jira_support import run_jira, run_jira_in_process

MARKDOWN = "## Rollout\n\nShip **today**.\n"
ADF = {"type": "doc", "version": 1, "content": [
    {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Rollout"}]},
    {"type": "paragraph", "content": [
        {"type": "text", "text": "Ship "},
        {"type": "text", "text": "today", "marks": [{"type": "strong"}]},
        {"type": "text", "text": "."},
    ]},
]}
HTML_500 = "<html><body><h1>500 Internal Server Error</h1></body></html>"
CREATED = '{"id":"10042","key":"PROJ-8","self":"https://acme.atlassian.net/rest/api/3/issue/10042"}'


def _markdown_file(tmp_path):
    path = tmp_path / "rollout.md"
    path.write_text(MARKDOWN, encoding="utf-8")
    return path


class TestMdToAdf:
    def test_converts_a_markdown_file_to_one_line_of_adf_json(self, env, tmp_path):
        result = run_jira(env, "md-to-adf", str(_markdown_file(tmp_path)))

        assert result.returncode == 0
        assert result.stdout == json.dumps(ADF) + "\n"

    def test_converts_markdown_read_from_stdin_with_a_dash(self, env):
        result = run_jira(env, "md-to-adf", "-", stdin=MARKDOWN)

        assert result.returncode == 0
        assert json.loads(result.stdout) == ADF

    def test_names_a_missing_markdown_file_and_exits_one(self, env, tmp_path):
        missing = tmp_path / "missing.md"

        result = run_jira_in_process(env, "md-to-adf", str(missing))

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == f"Markdown file not found: {missing}\n"

    def test_prints_usage_without_a_source(self, env):
        result = run_jira_in_process(env, "md-to-adf")

        assert result.returncode == 1
        assert result.stderr == "Usage: md-to-adf <markdown-file> | -\n"


class TestCreateJiraIssueFromMd:
    def test_creates_the_issue_with_the_markdown_as_its_adf_description_beside_the_extra_fields(self, env, jira, tmp_path):
        jira.reply("POST", "/rest/api/3/issue", 201, CREATED)

        result = run_jira(
            env, "create-jira-issue-from-md", "PROJ", "Task", "Roll out retries",
            str(_markdown_file(tmp_path)), '{"labels":["team-a"]}',
        )

        assert result.returncode == 0
        assert result.stdout == CREATED
        assert jira.bodies("POST", "/rest/api/3/issue") == [{"fields": {
            "project": {"key": "PROJ"}, "issuetype": {"name": "Task"}, "summary": "Roll out retries",
            "labels": ["team-a"], "description": ADF,
        }}]

    def test_sends_nothing_and_exits_one_when_the_markdown_file_is_missing(self, env, jira, tmp_path):
        missing = tmp_path / "missing.md"

        result = run_jira_in_process(env, "create-jira-issue-from-md", "PROJ", "Task", "Roll out retries", str(missing))

        assert result.returncode == 1
        assert result.stderr == f"Markdown file not found: {missing}\n"
        assert jira.requests == []

    def test_exits_one_with_the_status_and_prints_no_issue_when_the_create_fails_with_an_html_page(
        self, env, jira, tmp_path,
    ):
        jira.reply("POST", "/rest/api/3/issue", 500, HTML_500)

        result = run_jira_in_process(env, "create-jira-issue-from-md", "PROJ", "Task", "Roll out retries", str(_markdown_file(tmp_path)))

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_usage_without_a_markdown_file(self, env):
        result = run_jira_in_process(env, "create-jira-issue-from-md", "PROJ", "Task", "Roll out retries")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: create-jira-issue-from-md <project> <type> <summary> <md-file> [extra-fields-json]\n"
        )


class TestUpdateJiraIssueFromMd:
    def test_updates_the_description_from_markdown_and_reports_success(self, env, jira, tmp_path):
        jira.reply("PUT", "/rest/api/3/issue/PROJ-123", 204, "")

        result = run_jira(env, "update-jira-issue-from-md", "PROJ-123", str(_markdown_file(tmp_path)))

        assert result.returncode == 0
        assert result.stdout == "Issue PROJ-123 updated successfully\n"
        assert jira.bodies("PUT", "/rest/api/3/issue/PROJ-123") == [{"fields": {"description": ADF}}]

    def test_prints_usage_without_a_markdown_file(self, env):
        result = run_jira_in_process(env, "update-jira-issue-from-md", "PROJ-123")

        assert result.returncode == 1
        assert result.stderr == "Usage: update-jira-issue-from-md <issue-key> <md-file> [extra-fields-json]\n"
