"""Parse verdict, source-comment and pending-review AI markers."""

import difflib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from finding_tags import VERDICT_SELECTION_MARK

MARK = re.compile(r"^(?:\[(?P<severity>[^\]]+)\]\s+)?AI(?P<punct>[!?:]+)(?P<tail>.*)$")
KINDS = {":": "note", "!": "instruction", "!:": "instruction",
         "?": "question", "?:": "question"}
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HTML_QUOTE = re.compile(r"<(pre|code|blockquote)\b[^>]*>", re.IGNORECASE)
FINDING_HEADING = re.compile(r"^#{1,6}\s+(\d+)[.\s]")


def add_mark(result, text, number, verbatim, *, authored_by=None, allow_empty_instruction=True):
    match = MARK.fullmatch(text.strip())
    if not match:
        return
    entry = {"line": number, "verbatim": verbatim}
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


def prose_lines(lines):
    fence = ""
    html_end = ""
    quoted_paragraph = False
    for i, line in enumerate(lines):
        delimiter = FENCE.match(line)
        if fence:
            if delimiter and delimiter[1].startswith(fence) and not delimiter[2].strip():
                fence = ""
            continue
        if html_end:
            if html_end in line.lower():
                html_end = ""
            continue
        if delimiter:
            fence = delimiter[1]
            quoted_paragraph = False
            continue
        quoted_element = HTML_QUOTE.search(line)
        if quoted_element or "<!--" in line:
            end = f"</{quoted_element[1].lower()}>" if quoted_element else "-->"
            html_end = "" if end in line.lower() else end
            continue
        if line.lstrip().startswith(">"):
            quoted_paragraph = True
            continue
        if not line.strip() or re.match(r"^ {0,3}#{1,6}(?:\s|$)", line):
            quoted_paragraph = False
        if quoted_paragraph:
            continue
        if line.startswith(("    ", "\t")):
            continue
        yield i + 1, line


def verdict_annotations(lines, result):
    provenance = {}
    in_provenance = False
    for _, line in lines:
        if line.startswith("## "):
            in_provenance = line.strip() == "## Triage marker provenance"
        entry = re.fullmatch(r"- (\d+): (\[AI[^\]]*\])", line)
        if in_provenance and entry:
            provenance.setdefault(entry[1], []).append(entry[2])
    finding = None
    in_provenance = False
    for number, line in lines:
        if line.startswith(("# ", "## ")):
            in_provenance = line.strip() == "## Triage marker provenance"
        if in_provenance:
            continue
        heading = FINDING_HEADING.match(line)
        if heading:
            finding = heading[1]
            slot = re.match(r"\s*(\[AI[!?:][^\]]*\])", line[heading.end():])
            if slot:
                candidate = slot[1]
                if re.fullmatch(VERDICT_SELECTION_MARK, candidate):
                    generated = provenance.get(finding) == [candidate]
                    author = "ai_judge" if generated else "developer"
                    add_mark(result, candidate[1:-1], number, candidate, authored_by=author)
                else:
                    result["errors"].append({"line": number, "verbatim": candidate})
        elif line.startswith(("# ", "## ")):
            finding = None
        elif finding:
            add_mark(result, line, number, line)


def annotations(source, text):
    result = {"markers": [], "errors": []}
    if source == "verdict":
        verdict_annotations(list(prose_lines(text.splitlines())), result)
        return result
    for number, line in enumerate(text.splitlines(), 1):
        comment = re.sub(r"^\s*(?://+|#+|/\*+|\*|<!--|--)\s*", "", line)
        comment = re.sub(r"\s*(?:\*/|-->)\s*$", "", comment)
        add_mark(result, comment, number, line, allow_empty_instruction=False)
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
    for number, line in prose_lines(lines):
        if number in added and line.strip() not in original_text:
            add_mark(result, line, number, line)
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
