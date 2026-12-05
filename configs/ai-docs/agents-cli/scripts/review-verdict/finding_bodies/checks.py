"""Layout, length-budget and citation checks for one finding
body."""

import re
import runpy
from pathlib import Path

from finding_bodies.parsing import (
    ANCHOR_LABEL, FIX_ANCHOR_LABEL, LEGACY_HEADING_LAST_DAY, fence_body_text,
)

APPLIED_PREFIX = "APPLIED ("

# Lines appended after review by /address-verdicts or by the
# quality-gate judge, including its INVALID ruling, never part
# of the comment a reviewer wrote.
ANNOTATION_PREFIXES = (
    APPLIED_PREFIX, "SKIPPED (", "INVALID (", "**Standards check**: ", "**Record**: ",
)

# Location lines that pin a finding to commit lines; they are
# metadata, so the tag position and the length budget skip them.
LOCATION_PREFIXES = (ANCHOR_LABEL, FIX_ANCHOR_LABEL)
NON_AUTHORED_PREFIXES = ANNOTATION_PREFIXES + LOCATION_PREFIXES

# Heading tags of findings about no code lines: a measured
# policy violation, a stated intent, or missing proof
# (`verification-evidence` is proof's older lens name).
NON_CODE_TAGS = {"metrics", "Intent", "proof-review", "verification-evidence"}
ANCHOR_SHAPE = "<40-hex SHA> <path>:<start>-<end> <LEFT|RIGHT>"
FULL_SHA = re.compile(r"[0-9a-fA-F]{40}")
ANCHOR_SIDES = ("LEFT", "RIGHT")

# Severity name by the six exact tag lines a body may open
# with. Only the farol characters below match: a farol followed
# by U+FE0F, another emoji or a retired tag is no tag line.
SEVERITY_FAROL = {"Important": "🔴", "Recommended": "🟡", "Nit": "🟢"}
PRE_EXISTING_NAME = "Pre-Existing"
PRE_EXISTING_TAG = f"[{PRE_EXISTING_NAME}]"
PRE_EXISTING_LETTERS = "preexisting"
BRACKET_TOKEN = re.compile(r"\[([^\]]*)\]")
TAG_LINES = {}
for _severity, _farol in SEVERITY_FAROL.items():
    TAG_LINES[f"**{_farol} [{_severity}]**"] = _severity
    TAG_LINES[f"**{_farol} [{_severity}] {PRE_EXISTING_TAG}**"] = _severity
ALLOWED_TAG_LINES = (
    "**🔴 [Important]**, **🟡 [Recommended]** or **🟢 [Nit]**"
)
HEADING_ORDINALS = set(SEVERITY_FAROL)
IMPORTANT_TAG = "Important"
NIT_TAG = "Nit"
BLOCKQUOTE_PREFIX = "> "

SUGGESTION_LABELS = ("**Suggestion**", "**Sugestão**")
TRADEOFF_LABELS = ("**Trade-off of not doing it**", "**Trade-off de não fazer**")

CHAR_CAP = 512
IMPORTANT_CHAR_CAP = 1024
IMPORTANT_LINE_CAP = 16
QUOTED_LINE_MAX = 60

# A standards skill name, but not one hyphen-joined into a
# longer word: `test-check-standards-budget.sh` names a file.
STANDARDS_SKILL_NAME = r"(?<!-)\b[a-z]+-standards\b(?!-)"

# The reviewer's private rule files: the PR author cannot open
# them, so a body citing one asks for trust instead of stating
# the principle.
INTERNAL_RULE_SOURCE = re.compile(
    STANDARDS_SKILL_NAME
    + r"|\b(?:CLAUDE|AGENTS)\.md\b"
    r"|\b(?:review-principles|review-checklists|common-preamble)\b"
    r"|~/\.claude/[^\s`'\")\]]*",
    re.IGNORECASE,
)
HOME_CLAUDE_PREFIX = "~/.claude/"
TRAILING_PUNCTUATION = ".,;:"

# The installed skills, siblings of this pipeline's own skill
# dir: a standards name with no dir here is no rule file.
SKILLS_DIR = Path(__file__).resolve().parents[3] / "skills"
format_problems = runpy.run_path(
    str(SKILLS_DIR.parent / "tools" / "doc-format" / "review-markdown.py")
)["format_problems"]
CODE_SPAN = re.compile(r"`[^`\n]+`")

# A code span holding one of these quotes the code under review
# (an assignment, a string literal), not a rule file's name.
QUOTED_CODE_MARKS = ('"', "'", "=")


def _reviewer_lines(finding):
    """Body lines minus the annotations added after review and
    the location lines."""
    return [
        (line, is_fenced) for line, is_fenced in finding.lines
        if is_fenced or not line.startswith(NON_AUTHORED_PREFIXES)
    ]


def _find_tag(body_lines):
    """Return (body index, severity) of the first pinned tag
    line outside a code block, or (None, None)."""
    for index, (line, is_fenced) in enumerate(body_lines):
        if not is_fenced and line in TAG_LINES:
            return index, TAG_LINES[line]
    return None, None


def _first_index(prose, labels):
    return next((i for i, line in enumerate(prose) if line in labels), None)


def _check_tag_position(body, tag_line_index, tag):
    if tag is None:
        return [f"body must open with a severity tag line, one of {ALLOWED_TAG_LINES}; none found"]
    opening = [line for line in body[:tag_line_index] if line.strip()]
    is_nit_prefix = (
        tag == NIT_TAG
        and len(opening) == 1
        and opening[0].startswith(BLOCKQUOTE_PREFIX)
    )
    if not opening or is_nit_prefix:
        return []
    first = opening[0][:QUOTED_LINE_MAX]
    return [f'body must open with the severity tag line of [{tag}]; got "{first}"']


def _check_ordinal(heading_tokens, tag):
    ordinals = [token for token in heading_tokens if token in HEADING_ORDINALS]
    if not ordinals:
        needed = f"[{tag}]" if tag else "[Important], [Recommended] or [Nit]"
        return [f"heading has no ordinal; it needs {needed}"]
    if tag and ordinals[0] != tag:
        return [f"heading ordinal [{ordinals[0]}] must be [{tag}] to match the tag [{tag}]"]
    return []


def _check_heading_farol(finding):
    if not finding.is_expired_legacy_heading:
        return []
    return [
        "heading has no farol before the severity tag; the no-farol"
        f" form was read through {LEGACY_HEADING_LAST_DAY.isoformat()}"
    ]


def _is_misspelled_pre_existing(token):
    letters = re.sub(r"[^a-z]", "", token.lower())
    return letters == PRE_EXISTING_LETTERS and token != PRE_EXISTING_NAME


def _check_pre_existing_spelling(heading_tokens, prose):
    """Flag each marker that reads as Pre-Existing but is
    spelled another way, in the heading or on a bold tag
    line."""
    tag_line_tokens = [
        token
        for line in prose
        if line.startswith("**")
        for token in BRACKET_TOKEN.findall(line)
    ]
    misspelled = dict.fromkeys(
        token
        for token in [*heading_tokens, *tag_line_tokens]
        if _is_misspelled_pre_existing(token)
    )
    return [
        f'pre-existing marker "[{token}]" is misspelled; it must be spelled {PRE_EXISTING_TAG}'
        for token in misspelled
    ]


def _check_routed_pre_existing_position(body_lines, tag_body_index):
    for index, (line, is_fenced) in enumerate(body_lines):
        if is_fenced or index == tag_body_index or line.startswith(BLOCKQUOTE_PREFIX):
            continue
        if PRE_EXISTING_TAG in CODE_SPAN.sub("", line):
            return [
                f"{PRE_EXISTING_TAG} must appear immediately after the severity tag"
                " on the same bold line"
            ]
    return []


def _check_sections(prose):
    suggestion_index = _first_index(prose, SUGGESTION_LABELS)
    tradeoff_index = _first_index(prose, TRADEOFF_LABELS)
    reasons = []
    if suggestion_index is None:
        reasons.append(f"missing a {' / '.join(SUGGESTION_LABELS)} line")
    if tradeoff_index is None:
        reasons.append(f"missing a {' / '.join(TRADEOFF_LABELS)} line")
    is_misordered = (
        suggestion_index is not None
        and tradeoff_index is not None
        and tradeoff_index < suggestion_index
    )
    if is_misordered:
        reasons.append("the trade-off line must come after the suggestion line")
    return reasons


def _check_budget(prose, tag):
    is_important = tag == IMPORTANT_TAG
    char_cap = IMPORTANT_CHAR_CAP if is_important else CHAR_CAP
    char_count = len("\n".join(prose).strip())
    reasons = []
    if char_count > char_cap:
        reasons.append(
            f"body is {char_count} chars, over the {char_cap}-char cap (code blocks excluded)"
        )
    line_count = sum(1 for line in prose if line.strip())
    if is_important and line_count > IMPORTANT_LINE_CAP:
        reasons.append(
            f"body is {line_count} non-blank lines, over the {IMPORTANT_LINE_CAP}-line cap"
            " (code blocks excluded)"
        )
    return reasons


def _is_finding_own_file(token, path_lower):
    if not token.lower().startswith(HOME_CLAUDE_PREFIX):
        return token.lower() in path_lower
    installed_rest = token[len(HOME_CLAUDE_PREFIX):].lower()
    return bool(installed_rest) and path_lower.endswith(installed_rest)


def _is_inside_quoted_code(match, quoted_code_spans):
    return any(
        span.start() < match.start() and match.end() < span.end()
        for span in quoted_code_spans
    )


def _is_standards_name_under_review(match, quoted_code_spans):
    """True when a standards name is code under review: no
    installed skill has it (a test fixture), or it sits in a
    code span quoting code."""
    name = match.group(0)
    if not re.fullmatch(STANDARDS_SKILL_NAME, name, re.IGNORECASE):
        return False
    is_installed_skill = (SKILLS_DIR / name.lower()).is_dir()
    return not is_installed_skill or _is_inside_quoted_code(match, quoted_code_spans)


def _check_citations(prose, path):
    """Flag each distinct internal rule source the prose names,
    unless the finding is about that very file (its path
    contains the name, or ends with the installed path
    `~/.claude/<rest>` the body cites), or the name is code
    under review."""
    path_lower = path.lower()
    text = "\n".join(prose)
    quoted_code_spans = [
        span for span in CODE_SPAN.finditer(text)
        if any(mark in span.group(0) for mark in QUOTED_CODE_MARKS)
    ]
    tokens = [
        match.group(0).rstrip(TRAILING_PUNCTUATION)
        for match in INTERNAL_RULE_SOURCE.finditer(text)
        if not _is_standards_name_under_review(match, quoted_code_spans)
    ]
    cited = {}
    for token in tokens:
        if not _is_finding_own_file(token, path_lower):
            cited.setdefault(token.lower(), token)
    return [
        f'body cites internal rule source "{token}";'
        " state the principle and why it matters for this code instead"
        for token in cited.values()
    ]


def _anchor_shape_problems(label, anchor):
    """Name each bad part of one parsed **Anchor** or
    **Fix anchor** value."""
    name = label.removesuffix(": ")
    if anchor.sha is None:
        return [f'{name} must read `{ANCHOR_SHAPE}`; got "{anchor.text[:QUOTED_LINE_MAX]}"']
    problems = []
    if not FULL_SHA.fullmatch(anchor.sha):
        problems.append(f'{name} SHA "{anchor.sha}" must be a full 40-hex commit SHA')
    if anchor.start > anchor.end:
        problems.append(f"{name} range {anchor.start}-{anchor.end} starts after it ends")
    if anchor.side not in ANCHOR_SIDES:
        problems.append(f'{name} side "{anchor.side}" must be LEFT or RIGHT')
    return problems


def _has_applied_outcome(finding):
    return any(
        not is_fenced and line.startswith(APPLIED_PREFIX) for line, is_fenced in finding.lines
    )


def _check_anchor(finding):
    """Require the **Anchor** of a code finding, and pair a
    **Fix anchor** with an APPLIED outcome both ways; a missing
    line is flagged only once its optional grace has ended."""
    is_required = (
        not finding.is_anchor_optional
        and NON_CODE_TAGS.isdisjoint(finding.heading_tokens)
    )
    anchor, fix_anchor = finding.anchor, finding.fix_anchor
    is_applied = _has_applied_outcome(finding)
    problems = []
    if anchor is not None:
        problems += _anchor_shape_problems(ANCHOR_LABEL, anchor)
    elif is_required:
        problems.append(
            f"body has no **Anchor** line; a code finding needs `{ANCHOR_LABEL}{ANCHOR_SHAPE}`"
            " under its heading"
        )
    if fix_anchor is not None:
        problems += _anchor_shape_problems(FIX_ANCHOR_LABEL, fix_anchor)
        if not is_applied:
            problems.append("**Fix anchor** line needs an APPLIED (<sha>) outcome on the finding")
    elif is_applied and is_required:
        problems.append(
            "APPLIED outcome has no **Fix anchor** line; add"
            f" `{FIX_ANCHOR_LABEL}<40-hex fix SHA> <path>:<start>-<end> RIGHT`"
            " from get-fix-anchor-range.py"
        )
    return problems


def _split_body(body_lines):
    """Return (body, prose, tag body index, tag) for (text,
    is_fenced) pairs."""
    body = [line for line, _ in body_lines]
    prose = [line for line, is_fenced in body_lines if not is_fenced]
    tag_body_index, tag = _find_tag(body_lines)
    return body, prose, tag_body_index, tag


def check_finding_format(finding):
    """Check format of authored finding text while leaving later
    annotations out."""
    lines = [
        "" if not is_fenced and line.startswith(NON_AUTHORED_PREFIXES) else line
        for line, is_fenced in finding.lines
    ]
    return format_problems("\n".join(lines).strip("\n"))


def check_finding(finding):
    """Return every layout, budget and citation violation of one
    finding."""
    body, prose, tag_body_index, tag = _split_body(_reviewer_lines(finding))
    return (
        _check_tag_position(body, tag_body_index, tag)
        + _check_ordinal(finding.heading_tokens, tag)
        + _check_heading_farol(finding)
        + _check_anchor(finding)
        + _check_pre_existing_spelling(finding.heading_tokens, prose)
        + _check_sections(prose)
        + _check_budget(prose, tag)
        + _check_citations(prose, finding.path)
        + check_finding_format(finding)
    )


def check_json_body(text, path):
    """Return every violation of one JSON finding body; the
    heading checks are skipped because a JSON finding has no
    heading."""
    body_lines = fence_body_text(text)
    body, prose, tag_body_index, tag = _split_body(body_lines)
    return (
        _check_tag_position(body, tag_body_index, tag)
        + _check_routed_pre_existing_position(body_lines, tag_body_index)
        + _check_sections(prose)
        + _check_budget(prose, tag)
        + _check_citations(prose, path)
        + format_problems(text)
    )
