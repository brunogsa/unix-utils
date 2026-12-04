import json

from jira_cli.core import NOT_JSON, CommandFailed, api_request, fail, issue_path, load_json, padded, require_clean, write_out

LINK_PATH = "/rest/api/3/issueLink"


def _field(value, key):
    return value.get(key) if isinstance(value, dict) else None


def _link_summary(link):
    link_type = _field(link, "type")
    return {
        "id": _field(link, "id"),
        "type": _field(link_type, "name"),
        "inward": _field(link_type, "inward"),
        "outward": _field(link_type, "outward"),
        "inwardIssue": _field(_field(link, "inwardIssue"), "key"),
        "outwardIssue": _field(_field(link, "outwardIssue"), "key"),
    }


def get_jira_links(arguments):
    issue_key, raw_mode = padded(arguments, 2)
    if not issue_key:
        fail("Usage: get-jira-links <issue-key> [--raw]")
    response = api_request("GET", issue_path(issue_key, "?fields=issuelinks"))
    require_clean(response)
    if raw_mode == "--raw":
        write_out(response)
        return
    parsed = load_json(response)
    if parsed is NOT_JSON:
        fail(f"Error: Jira returned a response that is not JSON for {issue_key}")
    links = _field(_field(parsed, "fields"), "issuelinks") or []
    if not links:
        write_out(f"No links found for {issue_key}\n")
        return
    lines = [json.dumps(_link_summary(link), separators=(",", ":"), ensure_ascii=False) for link in links]
    write_out("".join(f"{line}\n" for line in lines))


def link_jira_issues(arguments):
    source_key, link_type, target_key = padded(arguments, 3)
    if not (source_key and link_type and target_key):
        fail(
            "Usage: link-jira-issues <source-key> <link-type> <target-key>",
            'Example: link-jira-issues PROJ-100 "Blocks" PROJ-101  # 100 blocks 101',
            'Example: link-jira-issues PROJ-100 "Parent-Child" PROJ-101  # 100 is parent of 101',
        )
    # Jira draws "A blocks B" only when A is the inwardIssue and B the outwardIssue.
    body = {"type": {"name": link_type}, "inwardIssue": {"key": source_key}, "outwardIssue": {"key": target_key}}
    require_clean(api_request("POST", LINK_PATH, json.dumps(body, ensure_ascii=False)))
    write_out(f"Linked {source_key} --[{link_type}]--> {target_key}\n")


def delete_jira_link(arguments):
    (link_id,) = padded(arguments, 1)
    if not link_id:
        fail("Usage: delete-jira-link <link-id>", "Get link IDs using: get-jira-links <issue-key>")
    require_clean(api_request("DELETE", f"{LINK_PATH}/{link_id}"))
    write_out(f"Link {link_id} deleted successfully\n")


def _linked(source_key, link_type, target_key):
    try:
        link_jira_issues([source_key, link_type, target_key])
    except CommandFailed:
        return False
    return True


def bulk_link_jira_issues(arguments):
    link_type, source_key = padded(arguments, 2)
    target_keys = arguments[2:]
    if not (link_type and source_key and target_keys):
        fail(
            "Usage: bulk-link-jira-issues <link-type> <source-key> <target-key1> [target-key2] ...",
            'Example: bulk-link-jira-issues "Parent-Child" PROJ-100 PROJ-101 PROJ-102',
        )
    outcomes = [_linked(source_key, link_type, target_key) for target_key in target_keys]
    succeeded = outcomes.count(True)
    write_out(f"Bulk link complete: {succeeded} succeeded, {len(outcomes) - succeeded} failed\n")
