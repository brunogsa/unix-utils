import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "capture-backlog-notes.py"

EM_DASH_NOTE = "Deep modules hide the implementation\u2014with a simple interface.\n"

NOTES = (
    "First note, one line.\n"
    "\n"
    "Second note spans\n"
    "two lines with trailing space \n"
    "\n"
    + EM_DASH_NOTE
)

BACKLOG = """### 1. [Harness][Important] Alpha task

**Description**: Alpha summary.

**Source notes**:

```text
```

### 2. [Spike] Beta task

**Description**: Beta summary.

**Source notes**:

```text
```

"""


def run(*args, stdin=""):
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *map(str, args)],
        input=stdin, capture_output=True, text=True, check=False,
    )


@pytest.fixture
def files(tmp_path):
    notes = tmp_path / "notes.md"
    backlog = tmp_path / "BACKLOG.md"
    notes.write_bytes(NOTES.encode())
    backlog.write_bytes(BACKLOG.encode())
    return notes, backlog


def block(backlog, title):
    text = backlog.read_text()
    entry = text.split(f"] {title}\n", 1)[1].split("\n### ", 1)[0]
    return entry.split("```text\n", 1)[1].split("```\n", 1)[0]


def test_help_exits_zero():
    result = run("--help")
    assert result.returncode == 0
    assert all(command in result.stdout for command in ("absorb", "check", "note"))


@pytest.mark.parametrize("lines, titles", [
    ("3-3", ["Alpha task"]),
    ("2-4", ["Alpha task"]),
    ("3-5", ["Alpha task"]),
    ("9-9", ["Alpha task"]),
    ("1-1", ["Missing task"]),
    ("1-1", ["Alpha"]),
    ("1-1", []),
])
def test_refusals_change_nothing(files, lines, titles):
    notes, backlog = files
    task_args = [arg for title in titles for arg in ("--task", title)]
    result = run("absorb", notes, backlog, "--lines", lines, *task_args)
    assert result.returncode == 1
    assert result.stderr
    assert notes.read_bytes() == NOTES.encode()
    assert backlog.read_bytes() == BACKLOG.encode()


def test_refuses_ambiguous_title(files):
    notes, backlog = files
    backlog.write_text(BACKLOG + BACKLOG.replace("### 1.", "### 3.").replace("### 2.", "### 4."))
    before = backlog.read_bytes()
    result = run("absorb", notes, backlog, "--lines", "1", "--task", "Alpha task")
    assert result.returncode == 1
    assert backlog.read_bytes() == before
    assert notes.read_bytes() == NOTES.encode()


@pytest.mark.parametrize("note", [
    "```\ncode\n```\n",
    "intro\n   ```\ncode\n",
    "intro\n### 3. [x]\nmore\n",
])
def test_refuses_note_with_fence_or_entry_header(files, note):
    notes, backlog = files
    notes.write_text(note)
    result = run("absorb", notes, backlog, "--lines", "1-3", "--task", "Alpha task")
    assert result.returncode == 1
    assert backlog.read_bytes() == BACKLOG.encode()
    assert notes.read_text() == note


def test_line_numbers_match_cat_n_with_unicode_separators(files):
    notes, backlog = files
    notes.write_text("First\n\nfoo\u2028bar\x0cbaz\n")
    result = run("absorb", notes, backlog, "--lines", "3", "--task", "Alpha task")
    assert result.returncode == 0, result.stderr
    assert block(backlog, "Alpha task") == "foo\u2028bar\x0cbaz\n"
    assert notes.read_text() == "First\n"


def test_failed_notes_write_restores_backlog(files, tmp_path):
    _, backlog = files
    locked = tmp_path / "locked"
    locked.mkdir()
    notes = locked / "notes.md"
    notes.write_bytes(NOTES.encode())
    locked.chmod(0o500)
    try:
        result = run("absorb", notes, backlog, "--lines", "1", "--task", "Alpha task")
    finally:
        locked.chmod(0o700)
    assert result.returncode == 1
    assert backlog.read_bytes() == BACKLOG.encode()
    assert notes.read_bytes() == NOTES.encode()


def test_absorb_copies_bytes_and_deletes_paragraph(files):
    notes, backlog = files
    result = run("absorb", notes, backlog, "--lines", "3-4", "--task", "Alpha task")
    assert result.returncode == 0, result.stderr
    assert block(backlog, "Alpha task") == "Second note spans\ntwo lines with trailing space \n"
    assert block(backlog, "Beta task") == ""
    assert notes.read_text() == "First note, one line.\n\n" + EM_DASH_NOTE


def test_absorb_prints_moved_text_for_read_back(files):
    notes, backlog = files
    result = run("absorb", notes, backlog, "--lines", "3-4", "--task", "Beta task")
    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "Moved notes lines 3-4 into: Beta task\n"
        "Second note spans\ntwo lines with trailing space \n"
    )


def test_unknown_command_exits_two():
    assert run("move").returncode == 2


def test_absorb_keeps_em_dash_byte_exact(files):
    notes, backlog = files
    result = run("absorb", notes, backlog, "--lines", "6", "--task", "Beta task")
    assert result.returncode == 0, result.stderr
    assert block(backlog, "Beta task") == EM_DASH_NOTE
    assert EM_DASH_NOTE.encode() in backlog.read_bytes()
    assert notes.read_text() == "First note, one line.\n\nSecond note spans\ntwo lines with trailing space \n"


def test_absorb_copies_into_several_tasks(files):
    notes, backlog = files
    result = run("absorb", notes, backlog, "--lines", "1", "--task", "Alpha task", "--task", "Beta task")
    assert result.returncode == 0, result.stderr
    assert block(backlog, "Alpha task") == "First note, one line.\n"
    assert block(backlog, "Beta task") == "First note, one line.\n"
    assert not notes.read_text().startswith("First note")


def test_second_note_joins_block_after_blank_line(files):
    notes, backlog = files
    assert run("absorb", notes, backlog, "--lines", "6", "--task", "Alpha task").returncode == 0
    assert run("absorb", notes, backlog, "--lines", "1", "--task", "Alpha task").returncode == 0
    assert block(backlog, "Alpha task") == EM_DASH_NOTE + "\nFirst note, one line.\n"


def test_last_note_without_newline_leaves_empty_notes(tmp_path):
    notes = tmp_path / "notes.md"
    backlog = tmp_path / "BACKLOG.md"
    notes.write_text("\nOnly note")
    backlog.write_text(BACKLOG)
    result = run("absorb", notes, backlog, "--lines", "2", "--task", "Alpha task")
    assert result.returncode == 0, result.stderr
    assert block(backlog, "Alpha task") == "Only note\n"
    assert notes.read_bytes() == b""


def test_rerun_after_crash_does_not_duplicate(files):
    notes, backlog = files
    assert run("absorb", notes, backlog, "--lines", "1", "--task", "Alpha task").returncode == 0
    notes.write_bytes(NOTES.encode())
    assert run("absorb", notes, backlog, "--lines", "1", "--task", "Alpha task").returncode == 0
    assert block(backlog, "Alpha task") == "First note, one line.\n"


def test_check_passes_when_every_paragraph_is_kept(files, tmp_path):
    notes, backlog = files
    backup = tmp_path / "backup.md"
    backup.write_bytes(NOTES.encode())
    assert run("absorb", notes, backlog, "--lines", "6", "--task", "Beta task").returncode == 0
    assert run("absorb", notes, backlog, "--lines", "3-4", "--task", "Alpha task").returncode == 0
    result = run("check", backup, backlog, notes)
    assert result.returncode == 0, result.stdout


def test_check_reports_missing_paragraph(files, tmp_path):
    notes, backlog = files
    backup = tmp_path / "backup.md"
    backup.write_bytes(NOTES.encode())
    notes.write_text("First note, one line.\n\n" + EM_DASH_NOTE)
    result = run("check", backup, backlog, notes)
    assert result.returncode == 1
    assert "3-4" in result.stdout
    assert "Second note spans" in result.stdout


def test_check_ignores_paragraph_typed_outside_source_block(files, tmp_path):
    notes, backlog = files
    backup = tmp_path / "backup.md"
    backup.write_bytes(NOTES.encode())
    notes.write_text("Second note spans\ntwo lines with trailing space \n\n" + EM_DASH_NOTE)
    backlog.write_text(BACKLOG.replace("Alpha summary.", "First note, one line."))
    result = run("check", backup, backlog, notes)
    assert result.returncode == 1
    assert "First note, one line." in result.stdout


@pytest.mark.parametrize("absorbs, bar, absorbed, left", [
    ([], "--------------------", 0, 3),
    ([("6", "Beta task")], "######--------------", 1, 2),
    ([("6", "Beta task"), ("3-4", "Alpha task"), ("1", "Alpha task")], "####################", 3, 0),
], ids=["none", "one-of-three", "all"])
def test_check_prints_progress_bar(files, tmp_path, absorbs, bar, absorbed, left):
    notes, backlog = files
    backup = tmp_path / "backup.md"
    backup.write_bytes(NOTES.encode())
    for lines, title in absorbs:
        assert run("absorb", notes, backlog, "--lines", lines, "--task", title).returncode == 0
    result = run("check", backup, backlog, notes)
    expected = f"Progress: [{bar}] {absorbed} of 3 backup paragraphs absorbed, {left} left in notes"
    assert expected in result.stdout.splitlines()


def test_check_bad_input_exits_two(tmp_path):
    result = run("check", tmp_path / "missing.md", tmp_path / "b.md", tmp_path / "n.md")
    assert result.returncode == 2


LONG_IDEA = " ".join(["mind dump"] * 300) + " \u2014 with an em dash"


@pytest.mark.parametrize("before, idea, after", [
    ("", LONG_IDEA + "\n", LONG_IDEA + "\n"),
    ("Old idea\n", "New idea", "Old idea\n\nNew idea\n"),
    ("Old idea", "New idea\n", "Old idea\n\nNew idea\n"),
    ("Old idea\n\n\n", "\n\nNew idea\n\n", "Old idea\n\nNew idea\n"),
    ("Old idea\n", "Two paragraphs\n\nin one capture\n", "Old idea\n\nTwo paragraphs\n\nin one capture\n"),
], ids=["long-line-into-empty", "after-newline", "after-missing-newline", "trims-blank-lines", "two-paragraphs"])
def test_note_appends_idea_as_last_paragraph(tmp_path, before, idea, after):
    inbox = tmp_path / "backlog-notes.txt"
    inbox.write_bytes(before.encode())
    result = run("note", inbox, stdin=idea)
    assert result.returncode == 0, result.stderr
    assert inbox.read_bytes() == after.encode()
    assert idea.strip("\n") in result.stdout


@pytest.mark.parametrize("idea", ["", "\n\n  \n", "```\ncode\n```\n", "intro\n### 3. [x] title\n"],
                         ids=["empty", "blank", "fence", "entry-header"])
def test_note_refusals_change_nothing(tmp_path, idea):
    inbox = tmp_path / "backlog-notes.txt"
    inbox.write_text("Old idea\n")
    result = run("note", inbox, stdin=idea)
    assert result.returncode == 1
    assert result.stderr
    assert inbox.read_text() == "Old idea\n"


def test_note_refuses_missing_inbox(tmp_path):
    inbox = tmp_path / "typo.txt"
    result = run("note", inbox, stdin="Idea\n")
    assert result.returncode == 1
    assert not inbox.exists()


def test_noted_idea_can_be_absorbed(tmp_path):
    inbox = tmp_path / "backlog-notes.txt"
    backlog = tmp_path / "BACKLOG.md"
    inbox.write_text("")
    backlog.write_text(BACKLOG)
    assert run("note", inbox, stdin=LONG_IDEA).returncode == 0
    result = run("absorb", inbox, backlog, "--lines", "1", "--task", "Alpha task")
    assert result.returncode == 0, result.stderr
    assert block(backlog, "Alpha task") == LONG_IDEA + "\n"
    assert inbox.read_bytes() == b""
