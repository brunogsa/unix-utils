import importlib.util
import json
import sys
from pathlib import Path

from jira_cli.core import fail, padded, parse_fields_object, print_checked, write_out
from jira_cli.issues import create_issue_response, update_issue

MD_TO_ADF_SCRIPT = Path(__file__).resolve().parent.parent / "md-to-adf.py"


def _md_to_adf_converter():
    if not MD_TO_ADF_SCRIPT.is_file():
        fail(f"md-to-adf.py missing at {MD_TO_ADF_SCRIPT}")
    spec = importlib.util.spec_from_file_location("md_to_adf", MD_TO_ADF_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.md_to_adf


def _markdown_text(source):
    if source == "-":
        return sys.stdin.read()
    path = Path(source)
    if not path.is_file():
        fail(f"Markdown file not found: {source}")
    return path.read_text(encoding="utf-8", errors="surrogateescape")


def markdown_to_adf(source):
    convert = _md_to_adf_converter()
    return convert(_markdown_text(source))


def md_to_adf(arguments):
    (source,) = padded(arguments, 1)
    if not source:
        fail("Usage: md-to-adf <markdown-file> | -")
    write_out(json.dumps(markdown_to_adf(source), ensure_ascii=False) + "\n")


def _fields_with_description(extra, source):
    description = markdown_to_adf(source)
    return {**parse_fields_object(extra or "{}"), "description": description}


def create_jira_issue_from_md(arguments):
    project, issue_type, summary, md_file, extra = padded(arguments, 5)
    if not (project and issue_type and summary and md_file):
        fail("Usage: create-jira-issue-from-md <project> <type> <summary> <md-file> [extra-fields-json]")
    fields = _fields_with_description(extra, md_file)
    print_checked(create_issue_response(project, issue_type, summary, fields))


def update_jira_issue_from_md(arguments):
    issue_key, md_file, extra = padded(arguments, 3)
    if not (issue_key and md_file):
        fail("Usage: update-jira-issue-from-md <issue-key> <md-file> [extra-fields-json]")
    update_issue(issue_key, _fields_with_description(extra, md_file))
