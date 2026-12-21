#!/usr/bin/env python3
import argparse
import html
import json
import re
import sys
from pathlib import Path

from utils import parse_skill_md


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "eval_review.html"


class QueryParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parse_args():
    parser = QueryParser(
        description="Render a local HTML editor for skill trigger queries. Use - for stdin or stdout.",
    )
    parser.add_argument("--eval-set", required=True, help="JSON array of query and should_trigger pairs")
    parser.add_argument("--skill-path", required=True, type=Path, help="Directory containing SKILL.md")
    parser.add_argument("--output", required=True, help="Destination HTML file")
    return parser.parse_args()


def valid_query(item):
    return (
        isinstance(item, dict)
        and isinstance(item.get("query"), str)
        and isinstance(item.get("should_trigger"), bool)
    )


def render_editor(skill_path, queries):
    if not isinstance(queries, list) or not all(map(valid_query, queries)):
        raise ValueError("Expected an array with query strings and should_trigger booleans")
    name, description, _ = parse_skill_md(skill_path)
    values = {
        "__SKILL_NAME_PLACEHOLDER__": html.escape(name),
        "__SKILL_DESCRIPTION_PLACEHOLDER__": html.escape(description),
        "__EVAL_DATA_PLACEHOLDER__": json.dumps(queries).replace("<", "\\u003c"),
    }
    return re.sub("|".join(values), lambda m: values[m[0]], TEMPLATE.read_text(encoding="utf-8"))


def main():
    try:
        args = parse_args()
        raw = sys.stdin.read() if args.eval_set == "-" else Path(args.eval_set).read_text(encoding="utf-8")
        page = render_editor(args.skill_path, json.loads(raw))
        if args.output == "-":
            sys.stdout.write(page)
        else:
            Path(args.output).write_text(page, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
