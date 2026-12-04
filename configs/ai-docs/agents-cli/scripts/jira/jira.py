#!/usr/bin/env python3
import sys

from jira_cli import core, issues, links, markdown, review_context, transitions

COMMANDS = {
    "jira-validate-env": (core.validate_env_command, "check that JIRA_URL, JIRA_EMAIL and JIRA_API_TOKEN are set"),
    "jira-api-request": (core.api_request_command, "<method> <endpoint> [json-body]"),
    "jira-check-error": (core.check_error_command, "< response.json"),
    "query-jira": (issues.query_jira, '"JQL query" [maxResults] [fields]'),
    "get-jira-issue": (issues.get_jira_issue, "<issue-key> [fields]"),
    "create-jira-issue": (issues.create_jira_issue, "<project> <issue-type> <summary> [json-fields]"),
    "update-jira-issue": (issues.update_jira_issue, "<issue-key> <json-fields>"),
    "upsert-jira-issue": (issues.upsert_jira_issue, "<project> <issue-type> <summary> [json-fields]"),
    "delete-jira-issue": (issues.delete_jira_issue, "<issue-key> [--delete-subtasks]"),
    "get-jira-links": (links.get_jira_links, "<issue-key> [--raw]"),
    "link-jira-issues": (links.link_jira_issues, "<source-key> <link-type> <target-key>"),
    "delete-jira-link": (links.delete_jira_link, "<link-id>"),
    "bulk-link-jira-issues": (links.bulk_link_jira_issues, "<link-type> <source-key> <target-key>..."),
    "get-jira-transitions": (transitions.get_jira_transitions, "<issue-key>"),
    "transition-jira-issue": (transitions.transition_jira_issue, "<issue-key> <transition-id>"),
    "md-to-adf": (markdown.md_to_adf, "<markdown-file> | -"),
    "create-jira-issue-from-md": (
        markdown.create_jira_issue_from_md, "<project> <type> <summary> <md-file> [extra-fields-json]",
    ),
    "update-jira-issue-from-md": (markdown.update_jira_issue_from_md, "<issue-key> <md-file> [extra-fields-json]"),
    "fetch-jira-review-context": (review_context.fetch_jira_review_context, "<jira-url|issue-key>"),
}


def _help_text():
    rows = "".join(f"  {name:<26} {arguments}\n" for name, (_, arguments) in COMMANDS.items())
    return (
        "Usage: jira.py <subcommand> [arguments...]\n"
        "\n"
        "Jira Cloud REST API helpers. Needs JIRA_URL, JIRA_EMAIL and JIRA_API_TOKEN.\n"
        "A subcommand run without its required arguments prints its own usage.\n"
        "\n"
        f"Subcommands:\n{rows}"
    )


def _use_byte_preserving_streams():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="surrogateescape")


def main(arguments):
    _use_byte_preserving_streams()
    if not arguments:
        core.write_err("jira.py: missing subcommand; see jira.py --help\n")
        return 2
    name, rest = arguments[0], arguments[1:]
    if name in ("--help", "-h"):
        core.write_out(_help_text())
        return 0
    if name not in COMMANDS:
        core.write_err(f"jira.py: unknown subcommand '{name}'; see jira.py --help\n")
        return 2
    try:
        COMMANDS[name][0](rest)
    except core.CommandFailed as failure:
        return failure.code
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
