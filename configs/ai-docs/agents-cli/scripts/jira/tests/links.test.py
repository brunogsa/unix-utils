from jira_support import run_jira, run_jira_in_process

LINKS_PATH = "/rest/api/3/issue/PROJ-1?fields=issuelinks"
LINK_PATH = "/rest/api/3/issueLink"
BLOCKS = {"name": "Blocks", "inward": "is blocked by", "outward": "blocks"}
HTML_500 = "<html><body><h1>500 Internal Server Error</h1></body></html>"
LINK_TYPE_ERROR ={"errorMessages": ["No issue link type with name 'Blockz' found."], "errors": {}}


class TestGetJiraLinks:
    def test_prints_one_compact_json_line_per_link_with_the_linked_keys(self, env, jira):
        jira.reply("GET", LINKS_PATH, 200, {"key": "PROJ-1", "fields": {"issuelinks": [
            {"id": "10001", "type": BLOCKS, "outwardIssue": {"key": "PROJ-2"}},
            {"id": "10002", "type": BLOCKS, "inwardIssue": {"key": "PROJ-3"}},
        ]}})

        result = run_jira(env, "get-jira-links", "PROJ-1")

        assert result.returncode == 0
        assert result.stdout == (
            '{"id":"10001","type":"Blocks","inward":"is blocked by","outward":"blocks",'
            '"inwardIssue":null,"outwardIssue":"PROJ-2"}\n'
            '{"id":"10002","type":"Blocks","inward":"is blocked by","outward":"blocks",'
            '"inwardIssue":"PROJ-3","outwardIssue":null}\n'
        )

    def test_says_no_links_were_found_when_the_issue_has_none(self, env, jira):
        jira.reply("GET", LINKS_PATH, 200, {"key": "PROJ-1", "fields": {"issuelinks": []}})

        result = run_jira_in_process(env, "get-jira-links", "PROJ-1")

        assert result.returncode == 0
        assert result.stdout == "No links found for PROJ-1\n"

    def test_prints_the_full_response_unchanged_with_the_raw_flag(self, env, jira):
        body = '{"key":"PROJ-1","fields":{"issuelinks":[]}}'
        jira.reply("GET", LINKS_PATH, 200, body)

        result = run_jira_in_process(env, "get-jira-links", "PROJ-1", "--raw")

        assert result.returncode == 0
        assert result.stdout == body

    def test_exits_one_with_the_status_and_prints_no_raw_body_when_jira_answers_with_an_html_page(self, env, jira):
        jira.reply("GET", LINKS_PATH, 500, HTML_500)

        result = run_jira_in_process(env, "get-jira-links", "PROJ-1", "--raw")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_exits_one_with_the_jira_message_for_a_missing_issue(self, env):
        result = run_jira_in_process(env, "get-jira-links", "PROJ-1")

        assert result.returncode == 1
        assert result.stdout == ""
        assert "Issue does not exist" in result.stderr

    def test_prints_usage_without_an_issue_key(self, env):
        result = run_jira_in_process(env, "get-jira-links")

        assert result.returncode == 1
        assert result.stderr == "Usage: get-jira-links <issue-key> [--raw]\n"


class TestLinkJiraIssues:
    def test_sends_the_source_as_the_inward_issue_and_reports_the_link_in_reading_order(self, env, jira):
        jira.reply("POST", LINK_PATH, 201, "")

        result = run_jira(env, "link-jira-issues", "PROJ-100", "Blocks", "PROJ-101")

        assert result.returncode == 0
        assert result.stdout == "Linked PROJ-100 --[Blocks]--> PROJ-101\n"
        assert jira.bodies("POST", LINK_PATH) == [{
            "type": {"name": "Blocks"}, "inwardIssue": {"key": "PROJ-100"}, "outwardIssue": {"key": "PROJ-101"},
        }]

    def test_prints_the_jira_error_and_no_link_line_for_an_unknown_link_type(self, env, jira):
        jira.reply("POST", LINK_PATH, 404, LINK_TYPE_ERROR)

        result = run_jira_in_process(env, "link-jira-issues", "PROJ-100", "Blockz", "PROJ-101")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == (
            "Error: Jira API returned error messages:\nNo issue link type with name 'Blockz' found.\n"
        )

    def test_exits_one_with_the_status_and_no_link_line_when_jira_answers_with_an_html_page(self, env, jira):
        jira.reply("POST", LINK_PATH, 500, HTML_500)

        result = run_jira_in_process(env, "link-jira-issues", "PROJ-100", "Blocks", "PROJ-101")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_three_usage_lines_without_a_target(self, env):
        result = run_jira_in_process(env, "link-jira-issues", "PROJ-100", "Blocks")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: link-jira-issues <source-key> <link-type> <target-key>\n"
            'Example: link-jira-issues PROJ-100 "Blocks" PROJ-101  # 100 blocks 101\n'
            'Example: link-jira-issues PROJ-100 "Parent-Child" PROJ-101  # 100 is parent of 101\n'
        )


class TestDeleteJiraLink:
    def test_deletes_the_link_and_reports_success_on_its_own_line(self, env, jira):
        jira.reply("DELETE", "/rest/api/3/issueLink/12345", 204, "")

        result = run_jira(env, "delete-jira-link", "12345")

        assert result.returncode == 0
        assert result.stdout == "Link 12345 deleted successfully\n"
        assert [r["method"] for r in jira.requests] == ["DELETE"]

    def test_exits_one_with_the_status_and_no_success_line_when_the_delete_fails_with_an_html_page(self, env, jira):
        jira.reply("DELETE", "/rest/api/3/issueLink/12345", 500, HTML_500)

        result = run_jira_in_process(env, "delete-jira-link", "12345")

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_two_usage_lines_without_a_link_id(self, env):
        result = run_jira_in_process(env, "delete-jira-link")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: delete-jira-link <link-id>\nGet link IDs using: get-jira-links <issue-key>\n"
        )


class TestBulkLinkJiraIssues:
    def test_links_each_target_and_counts_a_rejected_link_as_failed_with_exit_zero(self, env, jira):
        jira.replies("POST", LINK_PATH, [(201, ""), (404, {"errorMessages": ["Issue PROJ-999 not found."]}), (201, "")])

        result = run_jira(env, "bulk-link-jira-issues", "Parent-Child", "PROJ-100", "PROJ-101", "PROJ-999", "PROJ-103")

        assert result.returncode == 0
        assert result.stdout == (
            "Linked PROJ-100 --[Parent-Child]--> PROJ-101\n"
            "Linked PROJ-100 --[Parent-Child]--> PROJ-103\n"
            "Bulk link complete: 2 succeeded, 1 failed\n"
        )
        assert result.stderr == "Error: Jira API returned error messages:\nIssue PROJ-999 not found.\n"
        assert [body["outwardIssue"]["key"] for body in jira.bodies("POST", LINK_PATH)] == [
            "PROJ-101", "PROJ-999", "PROJ-103",
        ]

    def test_counts_a_link_answered_with_an_html_error_page_as_failed(self, env, jira):
        jira.replies("POST", LINK_PATH, [(201, ""), (500, HTML_500)])

        result = run_jira_in_process(env, "bulk-link-jira-issues", "Parent-Child", "PROJ-100", "PROJ-101", "PROJ-102")

        assert result.returncode == 0
        assert result.stdout == (
            "Linked PROJ-100 --[Parent-Child]--> PROJ-101\n"
            "Bulk link complete: 1 succeeded, 1 failed\n"
        )
        assert result.stderr == "Error: Jira API returned HTTP 500\n"

    def test_prints_two_usage_lines_without_any_target(self, env, jira):
        result = run_jira_in_process(env, "bulk-link-jira-issues", "Parent-Child", "PROJ-100")

        assert result.returncode == 1
        assert result.stderr == (
            "Usage: bulk-link-jira-issues <link-type> <source-key> <target-key1> [target-key2] ...\n"
            'Example: bulk-link-jira-issues "Parent-Child" PROJ-100 PROJ-101 PROJ-102\n'
        )
        assert jira.requests == []
