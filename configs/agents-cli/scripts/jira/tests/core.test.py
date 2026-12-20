import base64

from jira_support import FAKE_EMAIL, FAKE_TOKEN, FakeJira, closed_port_url, run_jira, run_jira_in_process

URL_LINES = (
    "Error: JIRA_URL environment variable is not set.\n"
    "Set with: export JIRA_URL='https://yourcompany.atlassian.net'\n"
)
EMAIL_LINES = (
    "Error: JIRA_EMAIL environment variable is not set.\n"
    "Set with: export JIRA_EMAIL='your.email@company.com'\n"
)
TOKEN_LINES = (
    "Error: JIRA_API_TOKEN environment variable is not set.\n"
    "Set with: export JIRA_API_TOKEN='your-api-token'\n"
    "Get token at: https://id.atlassian.com/manage-profile/security/api-tokens\n"
)
ISSUE_PATH = "/rest/api/3/issue/PROJ-123"


class TestValidateEnv:
    def test_names_every_unset_variable_with_how_to_set_it(self, env):
        for name in ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
            env.pop(name)

        result = run_jira(env, "jira-validate-env")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == URL_LINES + EMAIL_LINES + TOKEN_LINES

    def test_counts_an_empty_token_as_unset_and_names_only_it(self, env):
        env["JIRA_API_TOKEN"] = ""

        result = run_jira(env, "jira-validate-env")

        assert result.returncode == 1
        assert result.stderr == TOKEN_LINES

    def test_passes_silently_when_all_three_are_set(self, env):
        result = run_jira(env, "jira-validate-env")

        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


class TestApiRequest:
    def test_prints_the_response_body_without_its_trailing_newlines_and_adds_none(self, env, jira):
        jira.reply("GET", ISSUE_PATH, 200, '{"key":"PROJ-123"}\n\n')

        result = run_jira(env, "jira-api-request", "GET", ISSUE_PATH)

        assert result.returncode == 0
        assert result.stdout == '{"key":"PROJ-123"}'

    def test_authenticates_with_basic_auth_from_the_email_and_token_and_json_headers(self, env, jira):
        jira.reply("GET", ISSUE_PATH, 200, "{}")

        run_jira(env, "jira-api-request", "GET", ISSUE_PATH)

        headers = jira.requests[0]["headers"]
        expected_auth = "Basic " + base64.b64encode(f"{FAKE_EMAIL}:{FAKE_TOKEN}".encode()).decode()
        assert headers["Authorization"] == expected_auth
        assert headers["Accept"] == "application/json"
        assert headers["Content-Type"] == "application/json"

    def test_sends_the_json_body_argument_byte_for_byte(self, env, jira):
        jira.reply("POST", "/rest/api/3/issue", 201, '{"key":"PROJ-9"}')
        body = '{"fields": {"summary": "Café menu"}}'

        run_jira(env, "jira-api-request", "POST", "/rest/api/3/issue", body)

        assert jira.requests[0]["body"] == body

    def test_passes_an_http_error_body_through_with_exit_zero_as_curl_did_without_fail(self, env, jira):
        jira.reply("GET", ISSUE_PATH, 400, '{"errorMessages":["Bad request"]}')

        result = run_jira_in_process(env, "jira-api-request", "GET", ISSUE_PATH)

        assert result.returncode == 0
        assert result.stdout == '{"errorMessages":["Bad request"]}'

    def test_does_not_follow_a_redirect_so_the_credentials_never_reach_another_host(self, env, jira):
        other_host = FakeJira().start()
        try:
            other_host.reply("GET", "/stolen", 200, '{"key":"X-1"}')
            jira.redirect("GET", ISSUE_PATH, other_host.url + "/stolen")

            result = run_jira(env, "jira-api-request", "GET", ISSUE_PATH)

            assert other_host.requests == []
            assert (result.returncode, result.stdout) == (0, "")
        finally:
            other_host.stop()

    def test_prints_usage_when_the_endpoint_is_missing(self, env, jira):
        result = run_jira_in_process(env, "jira-api-request", "GET")

        assert result.returncode == 1
        assert result.stderr == "Usage: jira-api-request <method> <endpoint> [json-body]\n"
        assert jira.requests == []

    def test_stops_before_any_request_when_the_url_is_unset(self, env, jira):
        env.pop("JIRA_URL")

        result = run_jira(env, "jira-api-request", "GET", ISSUE_PATH)

        assert result.returncode == 1
        assert result.stderr == URL_LINES
        assert jira.requests == []

    def test_fails_with_the_request_error_prefix_when_jira_refuses_the_connection(self, env):
        env["JIRA_URL"] = closed_port_url()

        result = run_jira_in_process(env, "jira-api-request", "GET", ISSUE_PATH)

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr.startswith("Error: Failed to make Jira API request: ")


class TestCheckError:
    def test_prints_error_messages_and_field_errors_to_stderr_and_nothing_to_stdout(self, env):
        response = '{"errorMessages":["Issue does not exist"],"errors":{"summary":"Field required","priority":5}}'

        result = run_jira(env, "jira-check-error", stdin=response)

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == (
            "Error: Jira API returned error messages:\n"
            "Issue does not exist\n"
            "Error: Jira API returned field errors:\n"
            "summary: Field required\n"
            "priority: 5\n"
        )

    def test_prints_only_the_field_errors_block_when_only_fields_failed(self, env):
        result = run_jira_in_process(env, "jira-check-error", stdin='{"errorMessages":[],"errors":{"duedate":"Due date is required."}}')

        assert result.returncode == 1
        assert result.stderr == "Error: Jira API returned field errors:\nduedate: Due date is required.\n"

    def test_passes_a_clean_response_through_without_its_trailing_newlines(self, env):
        result = run_jira(env, "jira-check-error", stdin='{"key":"PROJ-1","errorMessages":[],"errors":{}}\n\n')

        assert result.returncode == 0
        assert result.stdout == '{"key":"PROJ-1","errorMessages":[],"errors":{}}'

    def test_passes_a_non_json_response_through_as_no_error(self, env):
        result = run_jira_in_process(env, "jira-check-error", stdin="<html>502 Bad Gateway</html>")

        assert result.returncode == 0
        assert result.stdout == "<html>502 Bad Gateway</html>"
