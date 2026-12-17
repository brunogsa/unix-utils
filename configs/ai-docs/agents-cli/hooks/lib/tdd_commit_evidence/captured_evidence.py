from collections.abc import Collection
from datetime import timedelta
from pathlib import Path
from typing import NamedTuple

from .capture_calls import (
    CAPTURE_CALL,
    get_capture_guidance,
    get_capture_windows,
    get_captured_run,
    get_raw_log_path,
)
from .commit_paths import (
    get_committed_paths,
    get_directory_named_by_every_step,
    get_red_commit_paths_problem,
    is_test_path,
)
from .dependencies import red_proof, stamp_lib
from .evidence_entries import (
    HEADER_CLOCK_SLACK_SECONDS,
    get_closing_green,
    get_entries,
    get_entry_parts,
    get_entry_time,
    get_latest_attempt,
    get_raw_log_copy_problem,
    shows_early_failure,
)
from .git_reads import run_git

def get_checked_entries(
    entries: list[tuple[str, str, str]], records: list[dict], vouched_entries: Collection[str]
) -> list[tuple[str, str, str]]:
    # The latest attempt's RED or NEVER-RED entries, then the
    # GREEN entry that closes it, when one does.
    green = get_closing_green(entries)
    return [*get_live_attempt(entries, records, vouched_entries), *([green] if green is not None else [])]


def get_stamp_problem(
    evidence_path: Path, records: list[dict], *, vendor: str, vouched_logs: dict[str, red_proof.RedVouch]
) -> str | None:
    # A typed entry can carry any time and exit code, so only an
    # entry the capture script printed a stamp for counts, or a
    # RED entry a RED commit pinned the sha256 of.
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows_by_stamp = get_capture_windows(records)
    windows = []
    checked_entries = get_checked_entries(entries, records, vouched_logs)
    vouches = [vouched_logs[header + body] for _, header, body in checked_entries if header + body in vouched_logs]
    for kind, header, body in checked_entries:
        stamp = (kind, stamp_lib.get_entry_digest(header + body))
        if header + body in vouched_logs:
            continue
        if stamp not in windows_by_stamp:
            return (
                f"{evidence_path}'s {kind} entry `{header}` matches no evidence-stamp line a lone `{CAPTURE_CALL}` "
                f"call printed in this run, so no run of that script wrote it as it reads now; "
                f"{get_capture_guidance(records, vendor)}"
            )
        windows.append(windows_by_stamp[stamp])
    is_closed = checked_entries[-1][0] == "GREEN"
    if is_closed and len(windows) > 1 and windows[-1].launched <= max(window.finished for window in windows[:-1]):
        return (
            f"{evidence_path}'s GREEN capture started before its RED or NEVER-RED capture finished; "
            "let the RED or NEVER-RED capture finish before launching its GREEN capture"
        )

    # A vouched RED ran in tdd-red-verifier's transcript, so its
    # finish is the later of its header time and its RED commit.
    red_finished_at = max((vouch.red_finished_at for vouch in vouches), default=None)
    if is_closed and red_finished_at is not None and not red_proof.is_launched_after(windows[-1].launched_at, red_finished_at):
        return (
            f"{evidence_path}'s GREEN capture started before its RED run finished at {red_finished_at.isoformat()}, "
            "the later of the RED entry's header time and the RED commit date of the run tdd-red-verifier "
            "captured; launch the GREEN capture after both"
        )
    return None


def get_red_captures(
    evidence_path: Path, records: list[dict], vouched_logs: dict[str, red_proof.RedVouch]
) -> list[tuple[str, str, str | None]]:
    # (header, body, raw log path) for each RED entry of the
    # latest attempt.
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows = get_capture_windows(records)
    captures = []
    for kind, header, body in get_live_attempt(entries, records, vouched_logs):
        window = windows.get((kind, stamp_lib.get_entry_digest(header + body)))
        vouch = vouched_logs.get(header + body)
        log_path = get_raw_log_path(window.command) if window is not None else vouch.log_path if vouch else None
        if kind == "RED":
            captures.append((header, body, log_path))
    return captures


def get_recorded_log_digest(body: str) -> str | None:
    matches = [match for line in get_entry_parts(body)[0] if (match := stamp_lib.LOG_DIGEST_LINE.match(line))]
    return matches[-1].group(1) if matches else None


def get_unstamped_red_entries(evidence_path: Path, records: list[dict]) -> list[red_proof.RedEntry]:
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows = get_capture_windows(records)
    red_entries = []
    for kind, header, body in get_latest_attempt(entries):
        digest = get_recorded_log_digest(body)
        finished_at = get_entry_time(header)
        is_stamped = (kind, stamp_lib.get_entry_digest(header + body)) in windows
        if kind == "RED" and not is_stamped and digest is not None and finished_at is not None:
            red_entries.append(red_proof.RedEntry(header + body, digest, finished_at))
    return red_entries


def get_vouched_red_logs(
    evidence_path: Path, records: list[dict], command: str, cwd: str | None
) -> dict[str, red_proof.RedVouch]:
    # A per-layer tdd-green-coder's RED entry was captured by
    # tdd-red-verifier, whose stamp this run's transcript lacks.
    if cwd is None:
        return {}
    committed = get_committed_paths(command)
    directory = committed[0] if committed is not None else get_directory_named_by_every_step(command)
    repo = str(Path(cwd, directory or "."))
    history = run_git(
        repo, "log", "--first-parent", "--name-only", red_proof.RED_COMMIT_FORMAT, red_proof.RED_DIGEST_LINE_GREP, "HEAD"
    )
    stored_pins = red_proof.read_trusted_red_pins_or_empty()
    return red_proof.get_vouched_red_logs(
        red_entries=get_unstamped_red_entries(evidence_path, records),
        red_commits=red_proof.get_red_commits(history.stdout if history is not None and history.returncode == 0 else ""),
        is_test_path=lambda path: is_test_path(path, repo),
        is_trusted_pin=lambda digest, log_path: (
            red_proof.is_raw_log_path(log_path, Path(repo)) and (digest, log_path) in stored_pins
        ),
        clock_slack=timedelta(seconds=HEADER_CLOCK_SLACK_SECONDS),
    )


def record_verifier_stamped_red_pins(evidence_path: Path, records: list[dict]) -> None:
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows = get_capture_windows(records)
    pins = []
    for kind, header, body in get_live_attempt(entries, records):
        window = windows.get((kind, stamp_lib.get_entry_digest(header + body)))
        digest = get_recorded_log_digest(body)
        log_path = get_raw_log_path(window.command) if window is not None else None
        if kind == "RED" and digest is not None and log_path is not None:
            pins.append((digest, log_path))
    if pins:
        red_proof.append_red_pins_or_raise(pins)


class CapturedRedEntry(NamedTuple):
    position: int
    header: str
    body: str
    log_path: str | None
    run: tuple[str, ...] | None


def get_captured_red_entries(attempt: list[tuple[str, str, str]], records: list[dict]) -> list[CapturedRedEntry]:
    windows = get_capture_windows(records)
    captured = []
    for position, (kind, header, body) in enumerate(attempt):
        window = windows.get((kind, stamp_lib.get_entry_digest(header + body)))
        if kind == "RED" and window is not None:
            run = get_captured_run(window.command)
            captured.append(CapturedRedEntry(position, header, body, get_raw_log_path(window.command), run))
    return captured


def get_superseded_red_entries(attempt: list[tuple[str, str, str]], records: list[dict]) -> set[str]:
    reds = get_captured_red_entries(attempt, records)
    passing_reds = [red for red in reds if get_raw_log_copy_problem(red.header, red.body, red.log_path) is None]
    superseded = set()
    for red in reds:
        has_later_passing_run = any(
            passing.position > red.position and red.run is not None and passing.run == red.run for passing in passing_reds
        )
        if has_later_passing_run and shows_early_failure(red.header, red.body, red.log_path):
            superseded.add(red.header + red.body)
    return superseded


def get_abandoned_red_entries(
    attempt: list[tuple[str, str, str]], records: list[dict], vouched_entries: Collection[str]
) -> set[str]:
    windows = get_capture_windows(records)
    red_texts = [header + body for kind, header, body in attempt if kind == "RED"]
    stamped_flags = [("RED", stamp_lib.get_entry_digest(text)) in windows for text in red_texts]
    stamped_positions = [position for position, is_stamped in enumerate(stamped_flags) if is_stamped]
    if not stamped_positions:
        return set()
    earlier_positions = range(stamped_positions[-1])
    return {
        red_texts[position]
        for position in earlier_positions
        if not stamped_flags[position] and red_texts[position] not in vouched_entries
    }


def get_live_attempt(
    entries: list[tuple[str, str, str]], records: list[dict], vouched_entries: Collection[str] = ()
) -> list[tuple[str, str, str]]:
    attempt = get_latest_attempt(entries)
    dropped = get_superseded_red_entries(attempt, records) | get_abandoned_red_entries(attempt, records, vouched_entries)
    return [entry for entry in attempt if entry[1] + entry[2] not in dropped]


def get_raw_log_problem(
    evidence_path: Path, records: list[dict], vouched_logs: dict[str, red_proof.RedVouch]
) -> str | None:
    # A tail of 40 lines or a typed summary can hide why a run
    # failed, so each RED entry's verdict comes from its full
    # log.
    for header, body, log_path in get_red_captures(evidence_path, records, vouched_logs):
        problem = get_raw_log_copy_problem(header, body, log_path)
        if problem is not None:
            return f"{evidence_path}'s RED entry `{header}` {problem}"
    return None


def get_unnamed_log_problem(command: str, log_paths: list[str | None]) -> str | None:
    unnamed = [str(log_path) for log_path in log_paths if log_path is None or log_path not in command]
    if not unnamed:
        return None
    return f"but its message names no raw log of its RED run ({', '.join(unnamed)}); name each log path in a -m paragraph"


def get_unpinned_digest_problem(command: str, captures: list[tuple[str, str, str | None]]) -> str | None:
    digests = [digest for _, body, _ in captures if (digest := get_recorded_log_digest(body)) is not None]
    unpinned = red_proof.get_unpinned_digest_lines(command, digests)
    if not unpinned:
        return None
    return (
        f"but its message pins no sha256 of its raw log ({', '.join(unpinned)}); put each such line in a -m "
        "paragraph right after its `RED output:` line, since the GREEN step trusts this RED entry only through it"
    )


def get_red_commit_problem(
    evidence_path: Path,
    captures: list[tuple[str, str, str | None]],
    command: str,
    cwd: str | None,
    agent_type: object,
) -> str | None:
    # Before GREEN, only a commit of the tests and stubs the RED
    # run proved may land, and it must point at that run's log.
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    if get_closing_green(entries) is not None:
        return None
    red_finished_at = max(stamp for header, _, _ in captures if (stamp := get_entry_time(header)) is not None)
    log_paths = [log_path for _, _, log_path in captures]
    is_verifier = agent_type == red_proof.RED_VERIFIER_AGENT_TYPE
    problem = (
        get_red_commit_paths_problem(command, cwd, red_finished_at)
        or get_unnamed_log_problem(command, log_paths)
        or (get_unpinned_digest_problem(command, captures) if is_verifier else None)
    )
    if problem is None:
        return None
    return (
        f"{evidence_path} holds no GREEN entry after its latest RED or NEVER-RED entry, so only a RED "
        f"commit of tests and stubs may land, {problem}"
    )
