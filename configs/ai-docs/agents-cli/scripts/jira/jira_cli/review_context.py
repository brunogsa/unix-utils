import re

from jira_cli.core import api_request, fail, jq_text, load_json, padded, require_clean, validate_env, write_out

USAGE = (
    "Usage: fetch-jira-review-context <jira-url|issue-key>\n"
    "\n"
    "Examples:\n"
    "  fetch-jira-review-context https://company.atlassian.net/browse/PROJ-123\n"
    "  fetch-jira-review-context PROJ-123\n"
)
ISSUE_KEY = re.compile(r"[A-Z][A-Z0-9]+-[0-9]+")
KEY_PREFIX = re.compile(r"[A-Z0-9-]*")
HTML_TO_TEXT = [
    (re.compile(r"</p>"), "\n\n"),
    (re.compile(r"</div>"), "\n"),
    (re.compile(r"<br[^>\n]*>"), "\n"),
    (re.compile(r"</li>"), "\n"),
    (re.compile(r"<li>"), "- "),
    (re.compile(r"<h3[^>\n]*>"), "### "),
    (re.compile(r"</h3>"), ""),
    (re.compile(r"<h2[^>\n]*>"), "## "),
    (re.compile(r"</h2>"), ""),
    (re.compile(r"<h1[^>\n]*>"), "# "),
    (re.compile(r"</h1>"), ""),
    (re.compile(r"<[^>\n]*>"), ""),
]
ENTITIES = [("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&"), ("&quot;", '"')]
LINE_SPACE = " \t\r\v\f"


def _issue_key(text):
    if not text.startswith("http"):
        return text
    after_browse = text.rsplit("/browse/", 1)[-1]
    return KEY_PREFIX.match(after_browse).group()


def _squeezed_blank_lines(lines):
    kept = []
    for line in lines:
        if line or not kept or kept[-1]:
            kept.append(line)
    return kept


def html_to_text(html):
    for pattern, replacement in HTML_TO_TEXT:
        html = pattern.sub(replacement, html)
    for entity, character in ENTITIES:
        html = html.replace(entity, character)
    lines = [line.strip(LINE_SPACE) for line in html.split("\n")]
    return "\n".join(_squeezed_blank_lines(lines)).rstrip("\n")


def _text_or_empty(value):
    return "" if value is None or value is False else jq_text(value).rstrip("\n")


def _field(value, key):
    return value.get(key) if isinstance(value, dict) else None


def _issue_fields(issue_key):
    response = api_request("GET", f"/rest/api/3/issue/{issue_key}?fields=summary,description,parent&expand=renderedFields")
    require_clean(response)
    issue = load_json(response)
    if not isinstance(_field(issue, "fields"), dict):
        fail(f"Error: Jira returned an unreadable issue for {issue_key}")
    return issue


def _card(issue_key, issue):
    fields, parent = issue["fields"], _field(issue["fields"], "parent")
    card = f"## Jira Card: {issue_key} - {_text_or_empty(fields.get('summary'))}\n\n"
    parent_key = _text_or_empty(_field(parent, "key"))
    if parent_key:
        card += f"**Parent**: {parent_key} - {_text_or_empty(_field(_field(parent, 'fields'), 'summary'))}\n\n"
    description = html_to_text(_text_or_empty(_field(_field(issue, "renderedFields"), "description")))
    if description:
        card += f"### Description\n\n{description}\n"
    return card


def fetch_jira_review_context(arguments):
    (text,) = padded(arguments, 1)
    if text in ("", "--help", "-h"):
        write_out(USAGE)
        return
    issue_key = _issue_key(text)
    if not ISSUE_KEY.fullmatch(issue_key):
        fail(
            f"Error: Could not parse issue key from: {text}",
            "Expected format: PROJ-123 or https://company.atlassian.net/browse/PROJ-123",
        )
    validate_env()
    write_out(_card(issue_key, _issue_fields(issue_key)))
