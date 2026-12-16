"""Parse verdict, source-comment and pending-review AI
markers."""

import difflib
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from finding_tags import VERDICT_SELECTION_MARK

MARK = re.compile(r"^(?:\[(?P<severity>[^\]]+)\]\s+)?AI(?P<punct>[!?:]+)(?P<tail>.*)$")
KINDS = {":": "note", "!": "instruction", "!:": "instruction",
         "?": "question", "?:": "question"}
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HTML_QUOTE = re.compile(r"<(pre|code|blockquote)\b[^>]*>", re.IGNORECASE)
FINDING_HEADING = re.compile(r"^#{1,6}\s+(\d+)[.\s]")


class SourceLine(NamedTuple):
    number: int
    verbatim: str


def add_mark(result, *, text, line, authored_by=None, allow_empty_instruction=True):
    match = MARK.fullmatch(text.strip())
    if not match:
        return
    entry = {"line": line.number, "verbatim": line.verbatim}
    punctuation, tail = match["punct"], match["tail"]
    kind = KINDS.get(punctuation)
    message = tail.lstrip()
    if (not kind or (not message and (kind != "instruction" or not allow_empty_instruction))
            or (":" not in punctuation and tail and not tail[0].isspace())):
        result["errors"].append(entry)
        return
    if authored_by:
        entry["authored_by"] = authored_by
    result["markers"].append({**entry, "kind": kind, "message": message, "severity": match["severity"]})


class MarkdownProse:
    def __init__(self):
        self.fence = ""
        self.html_end = ""
        self.is_quoted_paragraph = False

    def skips_delimited_line(self, line):
        delimiter = FENCE.match(line)
        if self.fence:
            if delimiter and delimiter[1].startswith(self.fence) and not delimiter[2].strip():
                self.fence = ""
            return True
        if self.html_end:
            if self.html_end in line.lower():
                self.html_end = ""
            return True
        if delimiter:
            self.fence = delimiter[1]
            self.is_quoted_paragraph = False
            return True
        quoted_element = HTML_QUOTE.search(line)
        if quoted_element or "<!--" in line:
            end = f"</{quoted_element[1].lower()}>" if quoted_element else "-->"
            self.html_end = "" if end in line.lower() else end
            return True
        return False

    def accepts(self, line):
        if self.skips_delimited_line(line):
            return False
        if line.lstrip().startswith(">"):
            self.is_quoted_paragraph = True
            return False
        if not line.strip() or re.match(r"^ {0,3}#{1,6}(?:\s|$)", line):
            self.is_quoted_paragraph = False
        return not self.is_quoted_paragraph and not line.startswith(("    ", "\t"))


def prose_lines(lines):
    prose = MarkdownProse()
    for number, line in enumerate(lines, 1):
        if prose.accepts(line):
            yield SourceLine(number, line)


def verdict_provenance(lines):
    provenance = {}
    in_provenance = False
    for _, line in lines:
        if line.startswith("## "):
            in_provenance = line.strip() == "## Triage marker provenance"
        entry = re.fullmatch(r"- (\d+): (\[AI[^\]]*\])", line)
        if in_provenance and entry:
            provenance.setdefault(entry[1], []).append(entry[2])
    return provenance


def add_heading_mark(result, *, heading_tail, number, generated_marks):
    slot = re.match(r"\s*(\[AI[!?:][^\]]*\])", heading_tail)
    if not slot:
        return
    candidate = slot[1]
    if not re.fullmatch(VERDICT_SELECTION_MARK, candidate):
        result["errors"].append({"line": number, "verbatim": candidate})
        return
    author = "ai_judge" if generated_marks == [candidate] else "developer"
    add_mark(result, text=candidate[1:-1], line=SourceLine(number, candidate), authored_by=author)


def verdict_annotations(lines, result):
    provenance = verdict_provenance(lines)
    finding = None
    in_provenance = False
    for source_line in lines:
        number, line = source_line
        is_section_heading = line.startswith(("# ", "## "))
        if is_section_heading:
            in_provenance = line.strip() == "## Triage marker provenance"
        if in_provenance:
            continue
        heading = FINDING_HEADING.match(line)
        if heading:
            finding = heading[1]
            add_heading_mark(
                result, heading_tail=line[heading.end():], number=number,
                generated_marks=provenance.get(finding),
            )
        elif is_section_heading:
            finding = None
        elif finding:
            add_mark(result, text=line, line=source_line)


def annotations(source, text):
    result = {"markers": [], "errors": []}
    if source == "verdict":
        verdict_annotations(list(prose_lines(text.splitlines())), result)
        return result
    for number, line in enumerate(text.splitlines(), 1):
        comment = re.sub(r"^\s*(?://+|#+|/\*+|\*|<!--|--)\s*", "", line)
        comment = re.sub(r"\s*(?:\*/|-->)\s*$", "", comment)
        add_mark(result, text=comment, line=SourceLine(number, line), allow_empty_instruction=False)
    return result


def draft_markers(original, current):
    previous = original.splitlines()
    lines = current.splitlines()
    original_text = {line.strip() for line in previous}
    added = set()
    changes = difflib.SequenceMatcher(None, previous, lines, autojunk=False)
    for tag, _, _, first, end in changes.get_opcodes():
        if tag in {"replace", "insert"}:
            added.update(range(first + 1, end + 1))
    result = {"markers": [], "errors": []}
    for source_line in prose_lines(lines):
        if source_line.number in added and source_line.verbatim.strip() not in original_text:
            add_mark(result, text=source_line.verbatim, line=source_line)
    return result


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    source = payload.get("source", "draft")
    if source == "draft":
        result = draft_markers(payload["original"], payload["current"])
    elif source in {"file", "verdict"}:
        result = annotations(source, payload["text"])
    else:
        sys.exit("expected draft, file, or verdict")
    print(json.dumps(result, ensure_ascii=False))
