from jira_support import run_jira, run_jira_in_process

SEARCH_PATH = "/rest/api/3/search/jql"
CREATE_PATH = "/rest/api/3/issue"
DEFAULT_QUERY_FIELDS = ["key", "summary", "issuetype", "project", "resolutiondate", "parent", "status"]
JQL_ERROR = {"errorMessages": ["Error in the JQL Query: Expecting ')' before the end of the query."], "errors": {}}
LABELS_ERROR = {"errorMessages": ["Field 'labels' cannot be set. It is not on the appropriate screen."], "errors": {}}
LABELS_ERROR_LINES = (
    "Error: Jira API returned error messages:\n"
    "Field 'labels' cannot be set. It is not on the appropriate screen.\n"
)
HTML_500 = "<html><body><h1>500 Internal Server Error</h1></body></html>"
CREATED = '{"id":"10042","key":"PROJ-8","self":"https://acme.atlassian.net/rest/api/3/issue/10042"}'


class TestQueryJira:
    def test_posts_the_jql_with_100_results_and_the_default_fields_and_prints_the_response(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[{"key":"PROJ-1"}]}')

        result = run_jira(env, "query-jira", "assignee = currentUser() AND status = Done")

        assert result.returncode == 0
        assert result.stdout == '{"issues":[{"key":"PROJ-1"}]}'
        assert jira.bodies("POST", SEARCH_PATH) == [
            {"jql": "assignee = currentUser() AND status = Done", "maxResults": 100, "fields": DEFAULT_QUERY_FIELDS}
        ]

    def test_splits_custom_fields_on_commas_and_sends_the_given_result_limit(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[]}')

        run_jira_in_process(env, "query-jira", "project = PROJ", "25", "key,summary,labels")

        assert jira.bodies("POST", SEARCH_PATH) == [
            {"jql": "project = PROJ", "maxResults": 25, "fields": ["key", "summary", "labels"]}
        ]

    def test_prints_the_jql_error_and_exits_one_when_jira_rejects_the_query(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 400, JQL_ERROR)

        result = run_jira_in_process(env, "query-jira", "project = (PROJ")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == (
            "Error: Jira API returned error messages:\n"
            "Error in the JQL Query: Expecting ')' before the end of the query.\n"
        )

    def test_exits_one_with_the_status_and_prints_no_results_when_the_search_fails_with_an_html_page(
        self, env, jira,
    ):
        jira.reply("POST", SEARCH_PATH, 500, HTML_500)

        result = run_jira_in_process(env, "query-jira", "project = PROJ")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_usage_and_sends_nothing_without_a_jql(self, env, jira):
        result = run_jira_in_process(env, "query-jira")

        assert result.returncode == 1
        assert result.stderr == (
            'Usage: query-jira "JQL query" [maxResults] [fields]\n'
            'Example: query-jira "assignee = currentUser() AND status = Done" 50\n'
        )
        assert jira.requests == []

    def test_refuses_a_result_limit_that_is_not_json_and_sends_nothing(self, env, jira):
        result = run_jira_in_process(env, "query-jira", "project = PROJ", "lots")

        assert result.returncode == 1
        assert result.stderr == "Error: maxResults must be JSON; got: lots\n"
        assert jira.requests == []


class TestGetJiraIssue:
    def test_requests_the_default_fields_and_prints_the_issue_json(self, env, jira):
        path = "/rest/api/3/issue/PROJ-123?fields=key,summary,status,issuetype,project"
        jira.reply("GET", path, 200, '{"key":"PROJ-123","fields":{"summary":"Retry failed charges"}}')

        result = run_jira(env, "get-jira-issue", "PROJ-123")

        assert result.returncode == 0
        assert result.stdout == '{"key":"PROJ-123","fields":{"summary":"Retry failed charges"}}'

    def test_requests_only_the_fields_given(self, env, jira):
        path = "/rest/api/3/issue/PROJ-123?fields=summary,labels"
        jira.reply("GET", path, 200, '{"key":"PROJ-123"}')

        result = run_jira_in_process(env, "get-jira-issue", "PROJ-123", "summary,labels")

        assert result.stdout == '{"key":"PROJ-123"}'

    def test_prints_the_not_found_message_and_exits_one_for_a_missing_issue(self, env):
        result = run_jira_in_process(env, "get-jira-issue", "PROJ-404")

        assert result.returncode == 1
        assert result.stdout == ""
        assert "Issue does not exist or you do not have permission to see it." in result.stderr

    def test_percent_encodes_an_issue_key_so_it_cannot_add_path_segments_or_query_parameters(self, env, jira):
        jira.reply("GET", "/rest/api/3/issue/PROJ-1%2F..%2Fmyself%3Fx%3D1?fields=key,summary,status,issuetype,project", 200, "{}")

        result = run_jira(env, "get-jira-issue", "PROJ-1/../myself?x=1")

        assert result.returncode == 0
        assert len(jira.requests) == 1

    def test_exits_one_with_the_status_and_prints_no_issue_when_jira_answers_with_an_html_page(self, env, jira):
        jira.reply("GET", "/rest/api/3/issue/PROJ-123?fields=key,summary,status,issuetype,project", 500, HTML_500)

        result = run_jira_in_process(env, "get-jira-issue", "PROJ-123")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_usage_without_an_issue_key(self, env):
        result = run_jira_in_process(env, "get-jira-issue")

        assert result.returncode == 1
        assert result.stderr == "Usage: get-jira-issue <issue-key> [fields]\n"


class TestCreateJiraIssue:
    def test_merges_the_extra_fields_after_project_type_and_summary_and_prints_the_response(self, env, jira):
        jira.reply("POST", CREATE_PATH, 201, CREATED)
        extra = '{"labels":["team-a"],"parent":{"key":"PROJ-100"}}'

        result = run_jira(env, "create-jira-issue", "PROJ", "Story", "Checkout retries", extra)

        assert result.returncode == 0
        assert result.stdout == CREATED
        assert jira.bodies("POST", CREATE_PATH) == [{"fields": {
            "project": {"key": "PROJ"}, "issuetype": {"name": "Story"}, "summary": "Checkout retries",
            "labels": ["team-a"], "parent": {"key": "PROJ-100"},
        }}]

    def test_sends_only_project_type_and_summary_without_extra_fields(self, env, jira):
        jira.reply("POST", CREATE_PATH, 201, CREATED)

        run_jira_in_process(env, "create-jira-issue", "PROJ", "Task", "Rotate the API keys")

        assert jira.bodies("POST", CREATE_PATH) == [{"fields": {
            "project": {"key": "PROJ"}, "issuetype": {"name": "Task"}, "summary": "Rotate the API keys",
        }}]

    def test_prints_three_usage_lines_without_a_summary(self, env, jira):
        result = run_jira_in_process(env, "create-jira-issue", "PROJ", "Task")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: create-jira-issue <project> <issue-type> <summary> [json-fields]\n"
            'Example: create-jira-issue PROJ Story "My new story"\n'
            "Example: create-jira-issue PROJ Task \"My task\" '{\"labels\":[\"team-a\"]}'\n"
        )
        assert jira.requests == []

    def test_refuses_extra_fields_that_are_not_a_json_object_and_sends_nothing(self, env, jira):
        result = run_jira_in_process(env, "create-jira-issue", "PROJ", "Task", "Rotate the API keys", '["team-a"]')

        assert result.returncode == 1
        assert result.stderr == 'Error: json-fields must be a JSON object; got: ["team-a"]\n'
        assert jira.requests == []

    def test_exits_one_with_the_status_and_prints_no_issue_when_the_create_fails_with_an_html_page(self, env, jira):
        jira.reply("POST", CREATE_PATH, 500, HTML_500)

        result = run_jira_in_process(env, "create-jira-issue", "PROJ", "Task", "Rotate the API keys")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"


class TestUpdateJiraIssue:
    def test_puts_the_fields_and_reports_success_on_its_own_line(self, env, jira):
        jira.reply("PUT", "/rest/api/3/issue/PROJ-123", 204, "")

        result = run_jira(env, "update-jira-issue", "PROJ-123", '{"summary":"Updated summary"}')

        assert result.returncode == 0
        assert result.stdout == "Issue PROJ-123 updated successfully\n"
        assert jira.bodies("PUT", "/rest/api/3/issue/PROJ-123") == [{"fields": {"summary": "Updated summary"}}]

    def test_prints_the_jira_error_and_no_success_line_when_the_update_is_rejected(self, env, jira):
        jira.reply("PUT", "/rest/api/3/issue/PROJ-123", 400, LABELS_ERROR)

        result = run_jira_in_process(env, "update-jira-issue", "PROJ-123", '{"labels":["kit1:1"]}')

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == LABELS_ERROR_LINES

    def test_prints_two_usage_lines_without_fields(self, env):
        result = run_jira_in_process(env, "update-jira-issue", "PROJ-123")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: update-jira-issue <issue-key> <json-fields>\n"
            "Example: update-jira-issue PROJ-123 '{\"summary\":\"Updated summary\"}'\n"
        )

    def test_refuses_fields_that_are_not_json_and_sends_nothing(self, env, jira):
        result = run_jira_in_process(env, "update-jira-issue", "PROJ-123", "{summary: oops")

        assert result.returncode == 1
        assert result.stderr == "Error: json-fields must be JSON; got: {summary: oops\n"
        assert jira.requests == []


class TestUpsertJiraIssue:
    def test_searches_by_exact_summary_with_its_quotes_escaped(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[]}')
        jira.reply("POST", CREATE_PATH, 201, CREATED)

        run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", 'Fix "login" redirect')

        assert jira.bodies("POST", SEARCH_PATH) == [{
            "jql": 'project = PROJ AND summary ~ "\\"Fix \\"login\\" redirect\\"" AND issuetype = "Story"',
            "maxResults": 1,
            "fields": ["key", "summary"],
        }]

    def test_updates_the_matching_issue_and_prints_the_success_line_then_its_key(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[{"key":"PROJ-7","fields":{"summary":"Checkout retries"}}]}')
        jira.reply("PUT", "/rest/api/3/issue/PROJ-7", 204, "")

        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries", '{"labels":["team-a"]}')

        assert result.returncode == 0
        assert result.stdout == "Issue PROJ-7 updated successfully\nPROJ-7\n"
        assert result.stderr == "Found existing issue: PROJ-7, updating...\n"
        assert jira.bodies("PUT", "/rest/api/3/issue/PROJ-7") == [{"fields": {"labels": ["team-a"]}}]

    def test_creates_an_issue_when_none_matches_and_prints_the_new_key(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[]}')
        jira.reply("POST", CREATE_PATH, 201, CREATED)

        result = run_jira(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries")

        assert result.returncode == 0
        assert result.stdout == "PROJ-8\n"
        assert result.stderr == "No existing issue found, creating new...\nCreated: PROJ-8\n"

    def test_exits_one_with_the_update_error_and_prints_no_key_when_jira_rejects_the_update(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[{"key":"PROJ-7"}]}')
        jira.reply("PUT", "/rest/api/3/issue/PROJ-7", 400, LABELS_ERROR)

        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries", '{"labels":["kit1:1"]}')

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Found existing issue: PROJ-7, updating...\n" + LABELS_ERROR_LINES

    def test_exits_one_with_the_create_error_and_prints_no_key_when_jira_rejects_the_create(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[]}')
        jira.reply("POST", CREATE_PATH, 400, LABELS_ERROR)

        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries", '{"labels":["kit1:1"]}')

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "No existing issue found, creating new...\n" + LABELS_ERROR_LINES

    def test_exits_one_with_the_status_when_the_update_fails_with_an_html_page(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[{"key":"PROJ-7"}]}')
        jira.reply("PUT", "/rest/api/3/issue/PROJ-7", 500, HTML_500)

        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries", '{"labels":["team-a"]}')

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Found existing issue: PROJ-7, updating...\nError: Jira API returned HTTP 500\n"

    def test_exits_one_with_the_status_when_the_create_fails_with_an_html_page(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 200, '{"issues":[]}')
        jira.reply("POST", CREATE_PATH, 500, HTML_500)

        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "No existing issue found, creating new...\nError: Jira API returned HTTP 500\n"

    def test_creates_nothing_and_exits_one_with_the_jql_error_when_jira_rejects_the_search(self, env, jira):
        jira.reply("POST", SEARCH_PATH, 400, JQL_ERROR)

        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == (
            "Error: Jira API returned error messages:\n"
            "Error in the JQL Query: Expecting ')' before the end of the query.\n"
        )
        assert jira.bodies("POST", CREATE_PATH) == []

    def test_creates_nothing_and_exits_one_with_the_status_when_the_search_fails_with_an_html_page(
        self, env, jira,
    ):
        jira.reply("POST", SEARCH_PATH, 500, HTML_500)

        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story", "Checkout retries")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"
        assert jira.bodies("POST", CREATE_PATH) == []

    def test_prints_usage_without_a_summary(self, env):
        result = run_jira_in_process(env, "upsert-jira-issue", "PROJ", "Story")

        assert result.returncode == 1
        assert result.stderr == "Usage: upsert-jira-issue <project> <issue-type> <summary> [json-fields]\n"


class TestDeleteJiraIssue:
    def test_deletes_the_issue_and_reports_success_on_its_own_line(self, env, jira):
        jira.reply("DELETE", "/rest/api/3/issue/PROJ-123", 204, "")

        result = run_jira(env, "delete-jira-issue", "PROJ-123")

        assert result.returncode == 0
        assert result.stdout == "Issue PROJ-123 deleted successfully\n"
        assert [r["path"] for r in jira.requests] == ["/rest/api/3/issue/PROJ-123"]

    def test_asks_jira_to_delete_subtasks_too_with_the_subtasks_flag(self, env, jira):
        jira.reply("DELETE", "/rest/api/3/issue/PROJ-123?deleteSubtasks=true", 204, "")

        result = run_jira_in_process(env, "delete-jira-issue", "PROJ-123", "--delete-subtasks")

        assert result.stdout == "Issue PROJ-123 deleted successfully\n"
        assert [r["path"] for r in jira.requests] == ["/rest/api/3/issue/PROJ-123?deleteSubtasks=true"]

    def test_prints_the_jira_error_and_no_success_line_when_the_delete_is_refused(self, env, jira):
        body = {"errorMessages": ["The issue has subtasks; pass deleteSubtasks=true."], "errors": {}}
        jira.reply("DELETE", "/rest/api/3/issue/PROJ-123", 400, body)

        result = run_jira_in_process(env, "delete-jira-issue", "PROJ-123")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == (
            "Error: Jira API returned error messages:\nThe issue has subtasks; pass deleteSubtasks=true.\n"
        )

    def test_exits_one_with_the_status_and_no_success_line_when_the_delete_fails_with_an_html_page(self, env, jira):
        jira.reply("DELETE", "/rest/api/3/issue/PROJ-123", 500, HTML_500)

        result = run_jira_in_process(env, "delete-jira-issue", "PROJ-123")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_two_usage_lines_without_an_issue_key(self, env):
        result = run_jira_in_process(env, "delete-jira-issue")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: delete-jira-issue <issue-key> [--delete-subtasks]\nExample: delete-jira-issue PROJ-123\n"
        )
