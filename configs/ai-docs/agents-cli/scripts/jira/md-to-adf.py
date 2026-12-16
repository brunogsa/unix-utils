#!/usr/bin/env python3
"""Convert Markdown (from stdin) to Atlassian Document Format
JSON (to stdout).

The Jira Cloud REST API v3 requires descriptions, comments, and
other rich-text fields to be ADF documents - not plain markdown.
This script does a minimal markdown -> ADF conversion sufficient
for typical issue descriptions:

  - H1-H6 headings (cap at H6 since ADF supports up to level 6)
  - Paragraphs (consecutive non-blank lines folded)
  - Bullet lists (- or *)
  - Numbered lists (1. 2. 3.)
  - Inline: **bold**, `code`, [text](url)

Anything more exotic (tables, blockquotes, fenced code blocks,
images) falls back to paragraphs of plain text - preserves the
words, not the formatting. Nested list items flatten into a
single list level.

Usage:
    python3 md-to-adf.py < input.md > output.adf.json
    echo '## Title' | python3 md-to-adf.py

Pipe with jq to build a Jira update payload:
    adf=$(python3 md-to-adf.py < desc.md)
    jq -n --argjson desc "$adf" '{fields: {description: $desc}}'
"""
import json
import re
import sys

HEADING_PREFIX = re.compile(r'^(#{1,6})\s+')
HEADING = re.compile(r'^(#{1,6})\s+(.+)$')
LIST_PREFIXES = (
    ("bulletList", re.compile(r'^[-*]\s+')),
    ("orderedList", re.compile(r'^\d+\.\s+')),
)


def parse_inline(text):
    """Convert inline markup to an ADF content array.

    Order matters: longer/more-specific patterns first.
    """
    nodes = []
    pattern = re.compile(
        r'(\*\*([^*]+)\*\*)'          # **bold**
        r'|(`([^`]+)`)'                # `code`
        r'|(\[([^\]]+)\]\(([^)]+)\))'  # [text](url)
    )
    pos = 0
    for m in pattern.finditer(text):
        if m.start() > pos:
            nodes.append({"type": "text", "text": text[pos:m.start()]})
        if m.group(2):
            nodes.append({"type": "text", "text": m.group(2),
                          "marks": [{"type": "strong"}]})
        elif m.group(4):
            nodes.append({"type": "text", "text": m.group(4),
                          "marks": [{"type": "code"}]})
        elif m.group(6):
            nodes.append({"type": "text", "text": m.group(6),
                          "marks": [{"type": "link",
                                     "attrs": {"href": m.group(7)}}]})
        pos = m.end()
    if pos < len(text):
        nodes.append({"type": "text", "text": text[pos:]})
    return nodes if nodes else ([{"type": "text", "text": text}] if text else [])


def md_to_adf(md):
    """Convert a markdown string to an ADF document dict."""
    lines = md.split('\n')
    content = []
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped:
            index += 1
            continue
        heading = HEADING.match(stripped)
        if heading:
            content.append({
                "type": "heading",
                "attrs": {"level": len(heading.group(1))},
                "content": parse_inline(heading.group(2))
            })
            index += 1
            continue

        list_start = _list_prefix(stripped)
        if list_start:
            list_type, prefix = list_start
            items, index = _list_items(lines=lines, index=index, prefix=prefix)
            content.append({"type": list_type, "content": items})
            continue

        text, index = _paragraph_text(lines=lines, index=index)
        if text:
            content.append({"type": "paragraph", "content": parse_inline(text)})
    return {"type": "doc", "version": 1, "content": content}


def _list_prefix(line):
    for list_type, prefix in LIST_PREFIXES:
        if prefix.match(line):
            return list_type, prefix
    return None


def _list_items(*, lines, index, prefix):
    items = []
    while index < len(lines):
        line = lines[index].strip()
        marker = prefix.match(line)
        if not marker:
            break
        item_text = line[marker.end():]
        items.append({
            "type": "listItem",
            "content": [{"type": "paragraph", "content": parse_inline(item_text)}]
        })
        index += 1
    return items, index


def _paragraph_text(*, lines, index):
    paragraph_lines = []
    while index < len(lines):
        line = lines[index].strip()
        is_paragraph_line = line and not HEADING_PREFIX.match(line) and not _list_prefix(line)
        if not is_paragraph_line:
            break
        paragraph_lines.append(line)
        index += 1
    return ' '.join(paragraph_lines), index


if __name__ == "__main__":
    print(json.dumps(md_to_adf(sys.stdin.read()), ensure_ascii=False))
