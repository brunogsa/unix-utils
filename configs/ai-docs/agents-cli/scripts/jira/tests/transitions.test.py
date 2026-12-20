from jira_support import run_jira, run_jira_in_process

TRANSITIONS_PATH = "/rest/api/3/issue/PROJ-123/transitions"
HTML_500 = "<html><body><h1>500 Internal Server Error</h1></body></html>"


class TestGetJiraTransitions:
    def test_prints_each_available_transition_as_id_and_name_on_its_own_line(self, env, jira):
        jira.reply("GET", TRANSITIONS_PATH, 200, {"transitions": [
            {"id": "11", "name": "To Do"}, {"id": "31", "name": "Done"},
        ]})

        result = run_jira(env, "get-jira-transitions", "PROJ-123")

        assert result.returncode == 0
        assert result.stdout == "11: To Do\n31: Done\n"

    def test_exits_one_with_the_jira_message_for_a_missing_issue(self, env):
        result = run_jira_in_process(env, "get-jira-transitions", "PROJ-123")

        assert result.returncode == 1
        assert result.stdout == ""
        assert "Issue does not exist" in result.stderr

    def test_prints_usage_without_an_issue_key(self, env):
        result = run_jira_in_process(env, "get-jira-transitions")

        assert result.returncode == 1
        assert result.stderr == "Usage: get-jira-transitions <issue-key>\n"


class TestTransitionJiraIssue:
    def test_posts_the_transition_id_as_a_string_and_reports_success_on_its_own_line(self, env, jira):
        jira.reply("POST", TRANSITIONS_PATH, 204, "")

        result = run_jira(env, "transition-jira-issue", "PROJ-123", "31")

        assert result.returncode == 0
        assert result.stdout == "Issue PROJ-123 transitioned successfully\n"
        assert jira.bodies("POST", TRANSITIONS_PATH) == [{"transition": {"id": "31"}}]

    def test_prints_the_jira_error_and_no_success_line_for_an_unavailable_transition(self, env, jira):
        body = {"errorMessages": ["Transition id '99' is not valid for this issue."], "errors": {}}
        jira.reply("POST", TRANSITIONS_PATH, 400, body)

        result = run_jira_in_process(env, "transition-jira-issue", "PROJ-123", "99")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == (
            "Error: Jira API returned error messages:\nTransition id '99' is not valid for this issue.\n"
        )

    def test_exits_one_with_the_status_and_no_success_line_when_jira_answers_with_an_html_page(self, env, jira):
        jira.reply("POST", TRANSITIONS_PATH, 500, HTML_500)

        result = run_jira_in_process(env, "transition-jira-issue", "PROJ-123", "31")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_two_usage_lines_without_a_transition_id(self, env):
        result = run_jira_in_process(env, "transition-jira-issue", "PROJ-123")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: transition-jira-issue <issue-key> <transition-id>\n"
            "Get transition IDs using: get-jira-transitions <issue-key>\n"
        )
