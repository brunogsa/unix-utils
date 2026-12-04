import urllib.parse

from jira_cli.core import (
    NOT_JSON, CommandFailed, api_request, api_request_with_status, check_error, fail, issue_path, jq_text,
    load_json, padded, parse_fields_object, parse_json_argument, print_checked, require_clean,
    require_success, to_json, validate_env, write_err, write_out,
)

SEARCH_PATH = "/rest/api/3/search/jql"
CREATE_PATH = "/rest/api/3/issue"
DEFAULT_QUERY_FIELDS = "key,summary,issuetype,project,resolutiondate,parent,status"
DEFAULT_ISSUE_FIELDS = "key,summary,status,issuetype,project"


def query_jira(arguments):
    jql, max_results, fields = padded(arguments, 3)
    if not jql:
        fail(
            'Usage: query-jira "JQL query" [maxResults] [fields]',
            'Example: query-jira "assignee = currentUser() AND status = Done" 50',
        )
    validate_env()
    limit = parse_json_argument(max_results or "100", "maxResults")
    body = {"jql": jql, "maxResults": limit, "fields": (fields or DEFAULT_QUERY_FIELDS).split(",")}
    print_checked(api_request("POST", SEARCH_PATH, to_json(body)))


def get_jira_issue(arguments):
    issue_key, fields = padded(arguments, 2)
    if not issue_key:
        fail("Usage: get-jira-issue <issue-key> [fields]")
    print_checked(api_request("GET", issue_path(issue_key, "?fields=" + urllib.parse.quote(fields or DEFAULT_ISSUE_FIELDS, safe=",._-"))))


def _create_body(project, issue_type, summary, extra_fields):
    fields = {"project": {"key": project}, "issuetype": {"name": issue_type}, "summary": summary}
    return to_json({"fields": {**fields, **extra_fields}})


def create_issue_response(project, issue_type, summary, extra_fields):
    return api_request("POST", CREATE_PATH, _create_body(project, issue_type, summary, extra_fields))


def create_jira_issue(arguments):
    project, issue_type, summary, extra = padded(arguments, 4)
    if not (project and issue_type and summary):
        fail(
            "Usage: create-jira-issue <project> <issue-type> <summary> [json-fields]",
            'Example: create-jira-issue PROJ Story "My new story"',
            "Example: create-jira-issue PROJ Task \"My task\" '{\"labels\":[\"team-a\"]}'",
        )
    extra_fields = parse_fields_object(extra or "{}")
    print_checked(create_issue_response(project, issue_type, summary, extra_fields))


def update_issue(issue_key, fields):
    require_success(*api_request_with_status("PUT", issue_path(issue_key), to_json({"fields": fields})))
    write_out(f"Issue {issue_key} updated successfully\n")


def update_jira_issue(arguments):
    issue_key, fields_json = padded(arguments, 2)
    if not (issue_key and fields_json):
        fail(
            "Usage: update-jira-issue <issue-key> <json-fields>",
            "Example: update-jira-issue PROJ-123 '{\"summary\":\"Updated summary\"}'",
        )
    update_issue(issue_key, parse_json_argument(fields_json, "json-fields"))


def _summary_match_jql(project, issue_type, summary):
    escaped = summary.replace('"', '\\"')
    return f'project = {project} AND summary ~ "\\"{escaped}\\"" AND issuetype = "{issue_type}"'


def _first_issue_key(response):
    parsed = load_json(response)
    issues = parsed.get("issues") if isinstance(parsed, dict) else None
    first = issues[0] if isinstance(issues, list) and issues else None
    key = first.get("key") if isinstance(first, dict) else None
    return "" if key is None or key is False else jq_text(key)


def _created_key(response):
    parsed = load_json(response)
    if parsed is NOT_JSON:
        return ""
    return jq_text(parsed.get("key") if isinstance(parsed, dict) else None)


def _create_for_upsert(project, issue_type, summary, extra_fields):
    write_err("No existing issue found, creating new...\n")
    status, response = api_request_with_status(
        "POST", CREATE_PATH, _create_body(project, issue_type, summary, extra_fields),
    )
    require_success(status, response)
    if not check_error(response):
        raise CommandFailed(1)
    new_key = _created_key(response)
    write_err(f"Created: {new_key}\n")
    write_out(f"{new_key}\n")


def upsert_jira_issue(arguments):
    project, issue_type, summary, extra = padded(arguments, 4)
    if not (project and issue_type and summary):
        fail("Usage: upsert-jira-issue <project> <issue-type> <summary> [json-fields]")
    extra_fields = parse_fields_object(extra or "{}")
    search = {"jql": _summary_match_jql(project, issue_type, summary), "maxResults": 1, "fields": ["key", "summary"]}
    status, found = api_request_with_status("POST", SEARCH_PATH, to_json(search))
    require_success(status, found)
    existing_key = _first_issue_key(found)
    if not existing_key:
        _create_for_upsert(project, issue_type, summary, extra_fields)
        return
    write_err(f"Found existing issue: {existing_key}, updating...\n")
    update_issue(existing_key, extra_fields)
    write_out(f"{existing_key}\n")


def delete_jira_issue(arguments):
    issue_key, delete_subtasks = padded(arguments, 2)
    if not issue_key:
        fail("Usage: delete-jira-issue <issue-key> [--delete-subtasks]", "Example: delete-jira-issue PROJ-123")
    endpoint = issue_path(issue_key, "?deleteSubtasks=true" if delete_subtasks == "--delete-subtasks" else "")
    require_clean(api_request("DELETE", endpoint))
    write_out(f"Issue {issue_key} deleted successfully\n")
