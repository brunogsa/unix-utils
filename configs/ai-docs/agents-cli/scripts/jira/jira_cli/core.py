import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ENV_HINTS = [
    ("JIRA_URL", ["Set with: export JIRA_URL='https://yourcompany.atlassian.net'"]),
    ("JIRA_EMAIL", ["Set with: export JIRA_EMAIL='your.email@company.com'"]),
    ("JIRA_API_TOKEN", [
        "Set with: export JIRA_API_TOKEN='your-api-token'",
        "Get token at: https://id.atlassian.com/manage-profile/security/api-tokens",
    ]),
]
API_REQUEST_USAGE = "Usage: jira-api-request <method> <endpoint> [json-body]"
NOT_JSON = object()


class CommandFailed(Exception):
    def __init__(self, code=1):
        super().__init__(code)
        self.code = code


def write_out(text):
    sys.stdout.write(text)


def write_err(text):
    sys.stderr.write(text)


def fail(*lines):
    write_err("".join(f"{line}\n" for line in lines))
    raise CommandFailed(1)


def padded(arguments, count):
    return [*arguments, *[""] * count][:count]


def to_json(value):
    return json.dumps(value, ensure_ascii=False)


def jq_text(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def load_json(text):
    try:
        return json.loads(text)
    except ValueError:
        return NOT_JSON


def parse_json_argument(text, name):
    value = load_json(text)
    if value is NOT_JSON:
        fail(f"Error: {name} must be JSON; got: {text}")
    return value


def parse_fields_object(text):
    value = load_json(text)
    if not isinstance(value, dict):
        fail(f"Error: json-fields must be a JSON object; got: {text}")
    return value


def validate_env():
    missing = [(name, hints) for name, hints in ENV_HINTS if not os.environ.get(name)]
    for name, hints in missing:
        write_err(f"Error: {name} environment variable is not set.\n")
        write_err("".join(f"{hint}\n" for hint in hints))
    if missing:
        raise CommandFailed(1)


def _basic_auth():
    credentials = f"{os.environ['JIRA_EMAIL']}:{os.environ['JIRA_API_TOKEN']}"
    return "Basic " + base64.b64encode(credentials.encode("utf-8", "surrogateescape")).decode("ascii")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect, as curl without -L does: urllib
    would resend the Authorization header to the redirect
    target."""

    def redirect_request(self, *_args, **_kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def issue_path(issue_key, suffix=""):
    """The issue's REST path with the key percent-encoded, so a
    key cannot add path segments or query parameters."""
    return f"/rest/api/3/issue/{urllib.parse.quote(issue_key, safe='')}{suffix}"


def _read_response(request):
    try:
        with _OPENER.open(request) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def api_request(method, endpoint, body=""):
    return api_request_with_status(method, endpoint, body)[1]


def api_request_with_status(method, endpoint, body=""):
    if not method or not endpoint:
        fail(API_REQUEST_USAGE)
    validate_env()
    request = urllib.request.Request(
        os.environ["JIRA_URL"] + endpoint,
        data=body.encode("utf-8", "surrogateescape") if body else None,
        method=method,
        headers={"Authorization": _basic_auth(), "Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        status, raw = _read_response(request)
    except (urllib.error.URLError, OSError, ValueError) as error:
        fail(f"Error: Failed to make Jira API request: {getattr(error, 'reason', error)}")
    return status, raw.decode("utf-8", "surrogateescape").rstrip("\n")


def _jq_length(value):
    return len(value) if isinstance(value, (list, dict, str)) else 0


def _message_lines(messages):
    items = messages.values() if isinstance(messages, dict) else messages if isinstance(messages, list) else []
    return [jq_text(item) for item in items if item is not None and item is not False]


def _field_error_lines(errors):
    if not isinstance(errors, dict):
        return []
    return [f"{key}: {jq_text(value)}" for key, value in errors.items()]


def _report_block(header, lines):
    text = "\n".join(lines).rstrip("\n")
    if text:
        write_err(f"{header}\n{text}\n")


def check_error(response):
    parsed = load_json(response)
    if not isinstance(parsed, dict):
        return True
    messages, errors = parsed.get("errorMessages"), parsed.get("errors")
    if _jq_length(messages) == 0 and _jq_length(errors) == 0:
        return True
    _report_block("Error: Jira API returned error messages:", _message_lines(messages))
    _report_block("Error: Jira API returned field errors:", _field_error_lines(errors))
    return False


def require_clean(response):
    if response and not check_error(response):
        raise CommandFailed(1)


def require_success(status, response):
    """Fail on an HTTP error status even when the body carries
    no Jira error JSON, such as a proxy's HTML 500 page."""
    if status < 400:
        return
    if check_error(response):
        write_err(f"Error: Jira API returned HTTP {status}\n")
    raise CommandFailed(1)


def successful_response(method, endpoint, body=""):
    status, response = api_request_with_status(method, endpoint, body)
    require_success(status, response)
    require_clean(response)
    return response


def print_checked(response):
    require_clean(response)
    write_out(response)


def validate_env_command(_arguments):
    validate_env()


def api_request_command(arguments):
    method, endpoint, body = padded(arguments, 3)
    write_out(api_request(method, endpoint, body))


def check_error_command(_arguments):
    print_checked(sys.stdin.read().rstrip("\n"))
