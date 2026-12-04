from jira_cli.core import api_request, fail, jq_text, load_json, padded, require_clean, to_json, write_out


def _transition_list(response, issue_key):
    parsed = load_json(response)
    transitions = parsed.get("transitions") if isinstance(parsed, dict) else None
    if not isinstance(transitions, list) or not all(isinstance(item, dict) for item in transitions):
        fail(f"Error: Jira returned no readable transitions for {issue_key}")
    return transitions


def get_jira_transitions(arguments):
    (issue_key,) = padded(arguments, 1)
    if not issue_key:
        fail("Usage: get-jira-transitions <issue-key>")
    response = api_request("GET", f"/rest/api/3/issue/{issue_key}/transitions")
    require_clean(response)
    transitions = _transition_list(response, issue_key)
    write_out("".join(f"{jq_text(item.get('id'))}: {jq_text(item.get('name'))}\n" for item in transitions))


def transition_jira_issue(arguments):
    issue_key, transition_id = padded(arguments, 2)
    if not (issue_key and transition_id):
        fail(
            "Usage: transition-jira-issue <issue-key> <transition-id>",
            "Get transition IDs using: get-jira-transitions <issue-key>",
        )
    body = to_json({"transition": {"id": transition_id}})
    require_clean(api_request("POST", f"/rest/api/3/issue/{issue_key}/transitions", body))
    write_out(f"Issue {issue_key} transitioned successfully\n")
