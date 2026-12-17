import re
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from .dependencies import raw_log_checks, red_proof, stamp_lib

ENTRY_HEADER = re.compile(r"^=== (NEVER-RED|RED|GREEN)\b[^\n]*", re.MULTILINE)
PROOF_KINDS = ("RED", "NEVER-RED")

# A failing run is the only proof a RED entry records, so its
# body must carry the exit code the run returned.
EXIT_LINE = re.compile(r"^exit(?: code)?:[ \t]*(-?\d+)[ \t]*$", re.MULTILINE | re.IGNORECASE)

# The capture script dates its header in whole seconds and
# writes the log just after, so the log can read up to a
# second newer than the header.
HEADER_CLOCK_SLACK_SECONDS = 2


class RedOutputRunner(NamedTuple):
    # Patterns are searched line by line (re.MULTILINE).
    name: str
    signature: str
    intent: str
    disqualifiers: tuple[tuple[str, str], ...]


IMPORT_ERROR = "import or module-not-found error"
SYNTAX_ERROR = "syntax error"
COMPILE_ERROR = "compile or typecheck error"
NOT_IMPLEMENTED_THROW = "not-implemented throw"
NOT_IMPLEMENTED_LINE = r"^\s*(?:[\w.]*(?:Error|Exception): )?not implemented\b"
PYTEST_ERROR_LINE = r"^(?:E\s+|(?:ERROR|FAILED) \S+ - )"
PYTEST_BORDERED_SUMMARY_LINE = r"^=+ .*\b(?:failed|passed|errors?)\b.* in [\d.]+s\b.*=+$"

# `pytest -q` prints its final summary with no `===` border.
# Requiring the ` in <secs>s` timing keeps a bash suite's bare
# `2 failed, 7 passed` tally from reading as pytest.
PYTEST_QUIET_SUMMARY_LINE = r"^(?=.*\b(?:failed|passed|errors?)\b)\d+ [a-z]+(?:, \d+ [a-z]+)* in [\d.]+s(?: \([\d:.]+\))?$"

# A shell names the script and line before its own error, which
# keeps a test's quoted expectation text from matching.
SHELL_ERROR_LINE = r"^\s*\S+: line \d+: "

RED_OUTPUT_RUNNERS = (
    RedOutputRunner(
        name="pytest",
        signature=f"{PYTEST_BORDERED_SUMMARY_LINE}|{PYTEST_QUIET_SUMMARY_LINE}",
        intent=r"^E\s+(?:AssertionError\b|assert\s)|^FAILED \S+ - (?:AssertionError\b|assert\s)",
        disqualifiers=(
            (IMPORT_ERROR, PYTEST_ERROR_LINE + r"(?:ModuleNotFoundError|ImportError)\b"),
            (SYNTAX_ERROR, PYTEST_ERROR_LINE + r"(?:SyntaxError|IndentationError)\b"),
            (NOT_IMPLEMENTED_THROW, PYTEST_ERROR_LINE + r"NotImplementedError\b"),
            ("test collection or setup error", r"^_+ ERROR (?:collecting|at (?:setup|teardown) of) "),
        ),
    ),
    RedOutputRunner(
        name="vitest",
        signature=r"^\s*Test Files\s+\d+",
        intent=r"AssertionError: expected\b|^\s*- Expected\b|^\s*\+ Received\b",
        disqualifiers=(
            (COMPILE_ERROR, r"\berror TS\d+|\bTypeCheckError\b"),
            (IMPORT_ERROR, r"Failed to load url\b|Failed to resolve import\b|Cannot find (?:module|package)\b|ERR_MODULE_NOT_FOUND"),
            (SYNTAX_ERROR, r"\bSyntaxError:|Transform failed\b"),
            (NOT_IMPLEMENTED_THROW, NOT_IMPLEMENTED_LINE),
        ),
    ),
    RedOutputRunner(
        name="jest",
        signature=r"^Tests:\s+(?:\d+ \w+, )*\d+ (?:failed|passed|total)",
        intent=r"^\s*Expected\b.*:|^\s*Received\b.*:|\bexpect\(",
        disqualifiers=(
            (COMPILE_ERROR, r"\berror TS\d+"),
            (IMPORT_ERROR, r"Cannot find module\b|ERR_MODULE_NOT_FOUND"),
            (SYNTAX_ERROR, r"^\s*SyntaxError:"),
            (NOT_IMPLEMENTED_THROW, NOT_IMPLEMENTED_LINE),
            ("test suite that failed to load", r"Test suite failed to run\b"),
        ),
    ),
    RedOutputRunner(
        name="go test",
        signature=r"^--- FAIL: |^FAIL\s+\S+\s+[\d.]+s$|^FAIL\s+\S+ \[(?:build|setup) failed\]$",
        intent=r"^\s+\S+_test\.go:\d+: ",
        disqualifiers=(
            (IMPORT_ERROR, r"no required module provides package\b|cannot find package\b|\[setup failed\]"),
            (SYNTAX_ERROR, r"\bsyntax error\b"),
            (COMPILE_ERROR, r"\[build failed\]|\.go:\d+:\d+: "),
            (f"{NOT_IMPLEMENTED_THROW} or panic", r"^panic: "),
        ),
    ),
    RedOutputRunner(
        name="node:test",
        signature=r"^# fail \d+|^ℹ fail \d+",
        intent=r"\bAssertionError\b|\bERR_ASSERTION\b",
        disqualifiers=(
            (IMPORT_ERROR, r"ERR_MODULE_NOT_FOUND|Cannot find module\b"),
            (SYNTAX_ERROR, r"\bSyntaxError:"),
            (NOT_IMPLEMENTED_THROW, NOT_IMPLEMENTED_LINE),
        ),
    ),
    RedOutputRunner(
        name="bats",
        signature=r"^#?\s+\(in test file \S+\.bats, line \d+\)|^\d+ tests?, \d+ failures?",
        intent=r"`.+' failed$|^\s*-- .+ --$",
        disqualifiers=(
            (IMPORT_ERROR, SHELL_ERROR_LINE + r"(?:.*: )?command not found"),
            (SYNTAX_ERROR, SHELL_ERROR_LINE + r"syntax error"),
        ),
    ),
    RedOutputRunner(
        name="bash suite",
        signature=r"^\d+ passed, \d+ failed$",
        intent=r"^not ok - .+\n\s+expected: .*\n\s+actual:",
        disqualifiers=(
            (IMPORT_ERROR, SHELL_ERROR_LINE + r"(?:.*: )?command not found"),
            (SYNTAX_ERROR, SHELL_ERROR_LINE + r"syntax error"),
        ),
    ),
)

# The `date` default output, e.g. `Mon Nov 16 11:18:55 -03
# 2026`, or an ISO 8601 time such as 2026-11-16T14:10:30Z.
DATE_OUTPUT_STAMP = re.compile(r"\b[A-Z][a-z]{2} ([A-Z][a-z]{2}) +(\d{1,2}) (\d{2}:\d{2}:\d{2}) (\S+) (\d{4})\b")
ISO_STAMP = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}(?::?\d{2})?)?(?![\w:.])")
UTC_ZONE_NAMES = frozenset({"UTC", "GMT", "Z"})
NUMERIC_ZONE = re.compile(r"([+-]\d{2}):?(\d{2})?")
EXAMPLE_DATE_OUTPUT = "Mon Nov 16 11:18:55 -03 2026"


def get_run_start(records: list[dict]) -> float | None:
    starts = []
    for record in records:
        stamp = record.get("timestamp")
        try:
            starts.append(datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp())
        except ValueError:
            continue
    return min(starts) if starts else None


def get_staleness_problem(evidence_path: Path, records: list[dict]) -> str | None:
    # An evidence file this run never wrote to proves another
    # run's attempt, however well-formed its entries are.
    run_start = get_run_start(records)
    if run_start is None:
        return f"{evidence_path} cannot be checked against this run's start: its transcript carries no timestamp"
    if evidence_path.stat().st_mtime < run_start:
        return f"{evidence_path} was last written before this run started, so it records another run's attempt"
    return None


def get_entries(text: str) -> list[tuple[str, str, str]]:
    # Each entry as (kind, header line, body up to the next
    # header), in file order.
    headers = list(ENTRY_HEADER.finditer(text))
    ends = [header.start() for header in headers[1:]] + [len(text)]
    return [(header.group(1), header.group(0), text[header.end() : end]) for header, end in zip(headers, ends)]


def get_latest_attempt(entries: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    # A re-dispatch appends to the same file, so the latest
    # attempt is every RED or NEVER-RED entry after the GREEN
    # that closed the attempt before it.
    proof_indexes = [index for index, entry in enumerate(entries) if entry[0] in PROOF_KINDS]
    latest_proof = proof_indexes[-1]
    prior_greens = [index for index in range(latest_proof) if entries[index][0] == "GREEN"]
    start = prior_greens[-1] + 1 if prior_greens else 0
    return [entry for entry in entries[start : latest_proof + 1] if entry[0] in PROOF_KINDS]


def get_zone_offset(zone: str) -> str | None:
    # strptime's %z reads +0300 but not the -03 `date` prints.
    if zone in UTC_ZONE_NAMES:
        return "+0000"
    match = NUMERIC_ZONE.fullmatch(zone)
    return f"{match.group(1)}{match.group(2) or '00'}" if match else None


def get_date_output_time(header: str) -> datetime | None:
    match = DATE_OUTPUT_STAMP.search(header)
    offset = get_zone_offset(match.group(4)) if match else None
    if match is None or offset is None:
        return None
    month, day, clock, _, year = match.groups()
    try:
        return datetime.strptime(f"{month} {day} {clock} {offset} {year}", "%b %d %H:%M:%S %z %Y")
    except ValueError:
        return None


def get_iso_time(header: str) -> datetime | None:
    match = ISO_STAMP.search(header)
    try:
        stamp = datetime.fromisoformat(match.group(0)) if match else None
    except ValueError:
        return None

    # A time with no offset reads as this machine's local time.
    return stamp.astimezone() if stamp is not None and stamp.tzinfo is None else stamp


def get_entry_time(header: str) -> datetime | None:
    return get_date_output_time(header) or get_iso_time(header)


def get_entry_problem(evidence_path: Path, entry: tuple[str, str, str], now: datetime) -> str | None:
    kind, header, body = entry
    stamp = get_entry_time(header)
    if stamp is None:
        return (
            f"{evidence_path}'s {kind} entry `{header}` carries no readable timestamp; write the `date` "
            f"output (e.g. `{EXAMPLE_DATE_OUTPUT}`) or an ISO 8601 time in its header"
        )
    if stamp > now:
        return (
            f"{evidence_path}'s {kind} entry `{header}` is dated {stamp.isoformat()}, later than this "
            f"call ({now.isoformat(timespec='seconds')}), so it records no run that happened"
        )
    exit_codes = [int(code) for code in EXIT_LINE.findall(body)]
    if kind == "RED" and not any(code != 0 for code in exit_codes):
        return (
            f"{evidence_path}'s RED entry `{header}` holds no non-zero `exit: <code>` line, so it "
            "proves no failing run; record the failing run's exit code under its header"
        )
    return None


def get_output_runners(output: str) -> list[RedOutputRunner]:
    return [runner for runner in RED_OUTPUT_RUNNERS if re.search(runner.signature, output, re.MULTILINE)]


def get_early_failure(output: str) -> tuple[str, str] | None:
    early_failures = (
        (category, match.group(0).strip())
        for runner in get_output_runners(output)
        for category, pattern in runner.disqualifiers
        if (match := re.search(pattern, output, re.MULTILINE)) is not None
    )
    return next(early_failures, None)


def get_red_output_problem(output: str) -> str | None:
    # Only an assertion that ran and failed proves the tests
    # pin behavior the code lacks.
    runners = get_output_runners(output)
    if not runners:
        names = ", ".join(runner.name for runner in RED_OUTPUT_RUNNERS)
        return f"it shows no test runner this hook reads ({names}), so no failed assertion can be read off it"

    early_failure = get_early_failure(output)
    if early_failure is not None:
        category, text = early_failure
        return (
            f"it shows a {category} (`{text}`), so the tests failed before any assertion ran; add stubs "
            "with the real signatures until the run fails on an assertion"
        )
    if not any(re.search(runner.intent, output, re.MULTILINE) for runner in runners):
        names = ", ".join(runner.name for runner in runners)
        return f"it shows no failed assertion in its {names} output, so the run proves no missing behavior"
    return None


def is_passing_green(entry: tuple[str, str, str]) -> bool:
    exit_codes = [int(code) for code in EXIT_LINE.findall(entry[2])]
    return exit_codes[:1] == [0]


def get_closing_green(entries: list[tuple[str, str, str]]) -> tuple[str, str, str] | None:
    latest_proof = max(index for index, entry in enumerate(entries) if entry[0] in PROOF_KINDS)
    greens = [entry for entry in entries[latest_proof + 1 :] if entry[0] == "GREEN"]
    first_green = greens[0] if greens else None
    return next((entry for entry in greens if is_passing_green(entry)), first_green)


def get_failing_green_problem(evidence_path: Path, green: tuple[str, str, str] | None) -> str | None:
    if green is None or is_passing_green(green):
        return None
    exit_codes = EXIT_LINE.findall(green[2])
    recorded = f"exit {int(exit_codes[0])}" if exit_codes else "no `exit:` line"
    return (
        f"{evidence_path}'s GREEN entry `{green[1]}` records {recorded}, so its run did not pass; "
        "fix the failing tests, then capture a passing GREEN run"
    )


def get_entry_parts(body: str) -> tuple[list[str], list[str]]:
    # The lines above `exit:`, then the output lines the capture
    # script copied under it.
    lines = body.splitlines()
    exit_index = next((index for index, line in enumerate(lines) if EXIT_LINE.fullmatch(line)), len(lines))
    return lines[:exit_index], lines[exit_index + 1 :]


class RawLogRead(NamedTuple):
    output: str | None
    problem: str | None


def read_entry_raw_log(header: str, body: str, log_path: str | None) -> RawLogRead:
    if log_path is None or not log_path.startswith(("/", "~/")):
        return RawLogRead(None, (
            "was captured with no absolute `--log <path>`, so no full raw output of its run is saved; rerun "
            "its capture with `--log /absolute/path.txt`"
        ))
    try:
        log, written_at = red_proof.read_regular_file(Path(log_path).expanduser())
    except OSError as error:
        return RawLogRead(None, f"saved its raw output to {log_path}, which cannot be read ({error})")

    head, tail = get_entry_parts(body)
    match_problem = raw_log_checks.get_log_match_problem(
        tail_lines=tail,
        recorded_digest_lines=[line for line in head if stamp_lib.LOG_DIGEST_LINE.match(line)],
        log=log,
        log_path=log_path,
        log_digest_line=stamp_lib.format_log_digest_line(log),
    )
    if match_problem is not None:
        return RawLogRead(None, match_problem)
    finished_at = get_entry_time(header)
    if finished_at is None or written_at > finished_at.timestamp() + HEADER_CLOCK_SLACK_SECONDS:
        return RawLogRead(None, (
            f"names the raw log {log_path}, which was written after its RED run finished, so that run did not save it"
        ))
    return RawLogRead(log.decode("utf-8", errors="replace"), None)


def get_raw_log_copy_problem(header: str, body: str, log_path: str | None) -> str | None:
    raw_log = read_entry_raw_log(header, body, log_path)
    if raw_log.output is None:
        return raw_log.problem
    output_problem = get_red_output_problem(raw_log.output)
    return f"names the raw log {log_path}, but {output_problem}" if output_problem is not None else None


def shows_early_failure(header: str, body: str, log_path: str | None) -> bool:
    output = read_entry_raw_log(header, body, log_path).output
    return output is not None and get_early_failure(output) is not None
