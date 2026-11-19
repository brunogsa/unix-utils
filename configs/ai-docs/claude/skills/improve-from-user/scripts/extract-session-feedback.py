#!/usr/bin/env python3
"""Recover compaction-proof feedback from a Claude Code session
transcript.

The session-sweep mode of the improve-from-user skill used to
"review the conversation history" - i.e. Claude's in-context
memory. Compaction thins that memory to a summary, so verbatim
user corrections from earlier in the session are gone by the
time the skill runs.

They are NOT gone from disk. Claude Code appends every message
to a JSONL transcript under
~/.claude/projects/<cwd-slug>/<session-id>.jsonl, and
compaction never rewrites that file - it only inserts a
`compact_boundary` marker and keeps appending. The originals
survive above each boundary. Verified: one session held 13
compactions in a single file with all 14 pre-first-boundary
user turns intact.

This script reads that file and emits two things:
  1. verbatim user turns  - each with a one-line note of what
     Claude did next. A turn is typed prose, or an
     AskUserQuestion answer that corrects Claude (a pick other
     than the (Recommended) option, free text, or notes)
  2. compaction boundaries - marked inline so you see where
     memory was thinned

Scope: a multi-session sweep, not a single file. Every
transcript whose mtime falls in the --since window AND holds
>= 2 such turns qualifies; the running session's own
transcript is always excluded, even when it qualifies.

Usage:
  extract-session-feedback.py [--since DAYS]
      [--project-dirs DIR [DIR ...]]

Examples:
  # last 7 days, default read scope
  extract-session-feedback.py

  # last 30 days
  extract-session-feedback.py --since 30

  extract-session-feedback.py --project-dirs
      ~/.claude/projects/-Users-me-some-repo
"""

import argparse
import datetime
import glob
import io
import json
import os
import re
import subprocess
import sys
import time
from typing import NoReturn

# Verbatim, but guard against a giant paste bloating output.
USER_TURN_CHAR_CAP = 6000

# Chars of the following assistant text to show as context.
NEXT_TEXT_HEAD = 200

ASK_TOOL_NAME = "AskUserQuestion"
RECOMMENDED_LABEL_SUFFIX = "(Recommended)"

# First line of a turn body that holds an AskUserQuestion answer
# instead of typed prose.
ASK_ANSWER_MARKER = "[AskUserQuestion answer]"

# What follows the last answer in a result's text: the closing
# quote, then a fixed instruction sentence; or, between two
# answers, the closing quote and a comma.
ASK_RESULT_CLOSING = re.compile(
    r'"(?:,\s*|\.\s+(?:You can now continue|Read the answers carefully).*)?\Z', re.DOTALL
)


def die(msg, code=2) -> NoReturn:
    print(f"extract-session-feedback: {msg}", file=sys.stderr)
    sys.exit(code)


def is_real_user_prose(d):
    """A genuine user prose turn - not a tool result, meta,
    slash command, summary, or background-task notification
    (the harness's message when a background subagent or
    command finishes)."""
    if d.get("type") != "user" or d.get("isMeta") or d.get("isCompactSummary"):
        return False
    content = d.get("message", {}).get("content")
    if not isinstance(content, str):
        # tool_result turns carry a list, not a string.
        return False
    stripped = content.strip()
    if not stripped:
        return False
    for prefix in ("<command-", "<local-command-", "<system-reminder", "<task-notification>"):
        if stripped.startswith(prefix):
            return False
    return True


def remember_ask_questions(d, questions_by_tool_use_id):
    """Record the questions of an assistant AskUserQuestion
    tool_use under its id, so the user's tool_result answering
    it can be matched back to the questions and options."""
    if d.get("type") != "assistant":
        return
    content = d.get("message", {}).get("content")
    if not isinstance(content, list):
        return
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == ASK_TOOL_NAME:
            questions = (block.get("input") or {}).get("questions")
            questions_by_tool_use_id[block.get("id")] = questions if isinstance(questions, list) else []


def _split_answer_and_notes(body):
    """Split one answer's text into (answer, notes).

    Older results append ` selected preview:<text>` and
    ` notes: <text>` after the picked label.
    """
    before_notes, _, notes = body.partition(" notes: ")
    answer = before_notes.split(" selected preview:")[0]
    return answer.strip(), notes.strip()


def _answers_from_result_text(text, questions):
    """Read (answers, notes) from the result's text, for older
    transcripts whose user record has no structured
    toolUseResult.

    The known question texts locate each `"<question>"="`
    marker, so the answer text itself is never parsed for
    quotes.
    """
    markers = []
    for question in questions:
        marker = f'"{question.get("question", "")}"="'
        index = text.find(marker)
        if index != -1:
            markers.append((index, question["question"], index + len(marker)))
    markers.sort()

    answers, notes = {}, {}
    for position, (_, question, begin) in enumerate(markers):
        end = markers[position + 1][0] if position + 1 < len(markers) else len(text)
        region = text[begin:end]
        closing = ASK_RESULT_CLOSING.search(region)
        body = region[: closing.start()] if closing else region
        answers[question], notes[question] = _split_answer_and_notes(body)
    return answers, notes


def _read_ask_answers(block, tool_use_result, questions):
    """Return (answers, notes), each keyed by question text,
    from the structured toolUseResult when present, else from
    the result text."""
    if isinstance(tool_use_result, dict) and isinstance(tool_use_result.get("answers"), dict):
        annotations = tool_use_result.get("annotations") or {}
        notes = {q: a.get("notes", "") for q, a in annotations.items() if isinstance(a, dict)}
        return tool_use_result["answers"], notes
    text = block.get("content")
    return _answers_from_result_text(text, questions) if isinstance(text, str) else ({}, {})


def _render_corrected_question(question, answer, notes):
    labels = [str(option.get("label", "")) for option in question.get("options", [])]
    lines = [
        f"QUESTION: {question['question']}",
        f"OPTIONS: {' | '.join(labels)}",
        f"ANSWER: {answer}",
    ]
    if notes:
        lines.append(f"NOTES: {notes}")
    return "\n".join(lines)


def _is_correction(question, answers, notes):
    """True when the user answered question with anything but
    its (Recommended) label, or attached notes to the answer."""
    text = question.get("question", "")
    if text not in answers:
        return False
    recommended = {
        option.get("label")
        for option in question.get("options", [])
        if str(option.get("label", "")).endswith(RECOMMENDED_LABEL_SUFFIX)
    }
    return answers[text] not in recommended or bool(notes.get(text))


def ask_correction_text(d, questions_by_tool_use_id):
    """Text of an AskUserQuestion answer that corrects the
    assistant, else None.

    An answer corrects when the user picked a label not marked
    (Recommended), typed free text, or attached notes. A
    question with no (Recommended) option counts every answer
    as a correction. A rejected tool use is no answer.
    """
    if d.get("type") != "user" or d.get("isMeta"):
        return None
    content = d.get("message", {}).get("content")
    if not isinstance(content, list):
        return None
    for block in content:
        if not isinstance(block, dict) or block.get("type") != "tool_result" or block.get("is_error"):
            continue
        questions = questions_by_tool_use_id.get(block.get("tool_use_id"))
        if not questions:
            continue
        answers, notes = _read_ask_answers(block, d.get("toolUseResult"), questions)
        corrected = [
            _render_corrected_question(question, answers[question["question"]], notes.get(question["question"], ""))
            for question in questions
            if _is_correction(question, answers, notes)
        ]
        if corrected:
            return ASK_ANSWER_MARKER + "\n" + "\n\n".join(corrected)
    return None


def feedback_turn_text(d, questions_by_tool_use_id):
    """Text of a record that is user feedback - a real prose
    turn or a correcting AskUserQuestion answer - else None."""
    if is_real_user_prose(d):
        return d["message"]["content"].strip()
    return ask_correction_text(d, questions_by_tool_use_id)


def assistant_parts(d):
    """Return (text, [tool names]) for an assistant message."""
    content = d.get("message", {}).get("content")
    texts, tools = [], []
    if isinstance(content, str):
        blocks = [{"type": "text", "text": content}]
    elif isinstance(content, list):
        blocks = content
    else:
        blocks = []
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            texts.append(b.get("text", ""))
        elif b.get("type") == "tool_use":
            tools.append(b.get("name", "?"))
    return "\n".join(texts).strip(), tools


def one_line(text, cap):
    collapsed = " ".join(text.split())
    return collapsed[:cap] + ("…" if len(collapsed) > cap else "")


def _transcript_records(path):
    """Yield (line number, parsed record) for each JSONL line
    of path, skipping blank and malformed lines."""
    with open(path, encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                yield lineno, json.loads(raw)
            except json.JSONDecodeError:
                continue


def _real_user_turn_texts(path):
    """Yield each feedback turn's text from path: a real user
    prose turn, or a correcting AskUserQuestion answer.

    Shared by count_real_user_turns and survey() so the
    JSONL-parse loop and the feedback filter live in exactly
    one place. A malformed trailing line (a live-appending
    transcript's partial write) is skipped, matching the
    pre-existing behavior this sweep preserves.
    """
    ask_questions = {}
    for _, d in _transcript_records(path):
        remember_ask_questions(d, ask_questions)
        text = feedback_turn_text(d, ask_questions)
        if text is not None:
            yield text


def count_real_user_turns(path):
    """Count path's feedback turns: prose turns plus
    correcting AskUserQuestion answers."""
    return sum(1 for _ in _real_user_turn_texts(path))


def qualifying_transcripts(project_dirs, since_days, exclude_path):
    """Top-level *.jsonl transcripts across project_dirs that
    qualify for the sweep.

    A transcript qualifies when its mtime falls within the last
    since_days days AND it holds >= 2 real user turns (this
    filter keeps a routine sweep tractable).
    exclude_path - the running session's own transcript - is
    dropped even when it otherwise qualifies.

    Only top-level files are considered, not nested
    <session>/subagents/*.jsonl files, which carry no user
    prose (derived design constraint). Returned in mtime order
    (oldest first) so callers group output in session order.
    """
    cutoff = time.time() - since_days * 86400
    exclude_abs = os.path.abspath(exclude_path) if exclude_path else None

    candidates = []
    for project_dir in project_dirs:
        for path in glob.glob(os.path.join(project_dir, "*.jsonl")):
            if exclude_abs and os.path.abspath(path) == exclude_abs:
                continue
            if os.path.getmtime(path) < cutoff:
                continue
            if count_real_user_turns(path) < 2:
                continue
            candidates.append(path)

    candidates.sort(key=os.path.getmtime)
    return candidates


def survey(qualifying, extract_text):
    """Corpus survey for qualifying: file count, real user
    turns, estimated tokens.

    Estimated tokens is len(extract_text) / 4, a rough
    conversion over the exact text emit mode prints - headers
    and NEXT lines included - so the skill's 80k escalation
    check sees the real size. Printed before any session
    content so an oversized sweep is visible before a single
    message body is read.
    """
    turn_count = sum(1 for path in qualifying for _ in _real_user_turn_texts(path))
    return {
        "file_count": len(qualifying),
        "turn_count": turn_count,
        "estimated_tokens": len(extract_text) // 4,
    }


def _attach_assistant_burst(turn, d):
    """Add the tools and first text of assistant message d to
    the user turn it answers."""
    text, tools = assistant_parts(d)
    for tool in tools:
        if tool not in turn["tools"]:
            turn["tools"].append(tool)
    if not turn["next_text"] and text:
        turn["next_text"] = text


def parse_transcript(path):
    """Parse one transcript into (turns, boundaries).

    Restores the event-linking loop the deleted single-file
    resolve_transcript() used to run inline in main() - each
    assistant burst is attached to the user turn it answers.
    Now scoped per file so the sweep's emit() can call it once
    per qualifying transcript instead of once per process.
    """

    # List of turn dicts: {ts, line, text, tools, next_text,
    # boundaries_after}.
    turns = []

    # Line numbers where compaction boundaries occur.
    boundaries = []

    # The user turn currently collecting its "next action".
    current = None

    # AskUserQuestion questions, by the id of their tool_use.
    ask_questions = {}

    for lineno, d in _transcript_records(path):
        if d.get("type") == "system" and d.get("subtype") == "compact_boundary":
            boundaries.append(lineno)
            if current is not None:
                current["boundaries_after"].append(lineno)
            continue

        remember_ask_questions(d, ask_questions)
        text = feedback_turn_text(d, ask_questions)
        if text is not None:
            current = {
                "ts": d.get("timestamp", ""),
                "line": lineno,
                "text": text,
                "tools": [],
                "next_text": "",
                "boundaries_after": [],
            }
            turns.append(current)
            continue

        if d.get("type") == "assistant" and current is not None:
            _attach_assistant_burst(current, d)

    return turns, boundaries


def _default_project_dirs():
    """Resolve the default read-scope dirs via
    resolve-repo-targets.py --json.

    CLI composition, not a cross-import: both scripts keep
    their hyphenated filenames (matching every other script in
    this skill), and Python can't cleanly import a hyphenated
    module name.
    """
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resolve-repo-targets.py")
    result = subprocess.run([sys.executable, script, "--json"], capture_output=True, text=True)
    if result.returncode != 0:
        die(f"resolve-repo-targets.py failed: {result.stderr.strip()}")
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        die("resolve-repo-targets.py did not return valid JSON")
    return data["read_scope_dirs"]


def _running_session_transcript(project_dirs):
    """Resolve the live session's own transcript via
    $CLAUDE_CODE_SESSION_ID, or None.

    The one piece of session-identity logic that survives from
    the deleted precedence chain - now used only for
    exclusion, never for selection.
    """
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session_id:
        return None
    for project_dir in project_dirs:
        path = os.path.join(project_dir, f"{session_id}.jsonl")
        if os.path.isfile(path):
            return path
    return None


def main():
    ap = argparse.ArgumentParser(add_help=True, description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", type=int, default=7, metavar="DAYS",
                     help="only consider transcripts modified in the last DAYS days (default: 7)")
    ap.add_argument("--project-dirs", nargs="+", metavar="DIR",
                     help="override the default read-scope directories "
                          "(normally resolved via resolve-repo-targets.py --json)")
    args = ap.parse_args()

    project_dirs = args.project_dirs if args.project_dirs else _default_project_dirs()
    exclude_path = _running_session_transcript(project_dirs)
    qualifying = qualifying_transcripts(project_dirs, args.since, exclude_path)

    if not qualifying:
        print(f"# corpus survey: 0 qualifying sessions in the last {args.since} days "
              "-- nothing to mine")
        return

    extract_text = build_extract(qualifying)
    stats = survey(qualifying, extract_text)
    print(f"# corpus survey: {stats['file_count']} files · {stats['turn_count']} real user turns · "
          f"~{stats['estimated_tokens']} estimated tokens")

    sys.stdout.write(extract_text)


def _emit_session(out, path, index, total, turns, boundaries):
    """Write one session's verbatim turns to out.

    Body formatting (truncation, NEXT: line, compaction-boundary
    notes) is unchanged from the pre-sweep single-file emit() -
    only the surrounding per-session header/grouping is new, so
    a multi-session sweep reads as N of these blocks back to
    back, in session order.
    """
    mtime = ""
    try:
        mtime = datetime.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
    except OSError:
        pass

    out.write(f"## Session {index}/{total}: {path}\n")
    out.write(f"# modified   : {mtime}\n")
    out.write(f"# summary    : {len(turns)} user turns · "
              f"{len(boundaries)} compaction boundaries\n")
    if boundaries:
        out.write("# NOTE: this session compacted - the turns below are the ORIGINAL verbatim text,\n")
        out.write("#       not the summary your in-context memory now holds. Trust these over memory.\n")
    out.write("\n")

    out.write("### Verbatim user turns + what Claude did next\n\n")
    if not turns:
        out.write("(no user prose turns found - check the transcript path in the header)\n")
    for t in turns:
        header = f"#### turn @ {t['ts'] or '?'}  [line {t['line']}]"
        out.write(header + "\n")
        body = t["text"]
        if len(body) > USER_TURN_CHAR_CAP:
            body = body[:USER_TURN_CHAR_CAP] + f"\n…[truncated, {len(t['text'])} chars total]"
        out.write("USER:\n")
        out.write(body + "\n")
        tools = f"tools=[{', '.join(t['tools'])}]" if t["tools"] else "tools=[]"
        nxt = one_line(t["next_text"], NEXT_TEXT_HEAD) if t["next_text"] else "(no assistant text)"
        out.write(f"NEXT: {tools} · {nxt}\n")
        for b in t["boundaries_after"]:
            out.write(f"\n--- ⟂ COMPACTION BOUNDARY [line {b}] - "
                      "in-context memory was thinned here; turns above recovered from disk ---\n")
        out.write("\n")


def build_extract(paths):
    """Return every qualifying session's feedback as one text,
    grouped and in session order."""
    out = io.StringIO()
    out.write("# Session feedback extract (recovered from disk - survives compaction)\n\n")
    total = len(paths)
    for index, path in enumerate(paths, 1):
        turns, boundaries = parse_transcript(path)
        _emit_session(out, path, index, total, turns, boundaries)
    return out.getvalue()


if __name__ == "__main__":
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader (e.g. `| head`) closed early. Point stdout
        # at devnull so the exit-time flush cannot raise again.
        # https://docs.python.org/3/library/signal.html
        # #note-on-sigpipe
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(1)
