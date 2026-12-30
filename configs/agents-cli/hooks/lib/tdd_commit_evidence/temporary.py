import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from . import capture_calls, commit_paths, evidence_entries
from .dependencies import red_proof, stamp_lib

APPROVE = "--approve-temporary"
PYTHON_ASSERTION = re.compile(r"^Traceback \(most recent call last\):\n(?:[ \t]+[^\n]*\n)+AssertionError: (.+)\Z")


class Run(NamedTuple):
    entry: str
    check: dict
    output: str
    started: int


def is_approval_request(command: str) -> bool:
    if APPROVE not in command:
        return False
    words = capture_calls.get_capture_words(command)
    return bool(words and Path(words[0]).name == capture_calls.CAPTURE_SCRIPT_NAME and APPROVE in words)


def get_approval_label(command: str) -> str:
    if not capture_calls.is_lone_capture_call(command):
        raise ValueError("run --approve-temporary alone through the trusted capture script")
    words = capture_calls.get_capture_words(command)
    if not words or words[1:3] != [APPROVE, "--label"] or len(words) != 4:
        raise ValueError("run --approve-temporary --label LABEL alone")
    return words[-1]


def is_temporary_entry(body: str) -> bool:
    lines, _ = evidence_entries.get_entry_parts(body.lstrip("\n"))
    return len(lines) > 1 and lines[1].startswith(stamp_lib.TEMPORARY_PREFIX)


def get_temporary_attempt(entries: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    temporary_entries = [entry for entry in entries if is_temporary_entry(entry[2])]
    if not temporary_entries:
        return []
    if len(temporary_entries) != len(entries):
        raise ValueError("a temporary label requires temporary evidence for every run")
    red, *replays = entries
    if red[0] != "RED" or any(kind != "GREEN" for kind, _, _ in replays):
        raise ValueError("a temporary label requires one initial RED followed only by GREEN replays")
    return [red, replays[-1]] if replays else [red]


def get_temporary_run(entry: tuple[str, str, str], directory: Path, label: str) -> Run:
    kind, header, body = entry
    lines, tail = evidence_entries.get_entry_parts(body.lstrip("\n"))
    codes = evidence_entries.EXIT_LINE.findall(body)
    if not codes or (int(codes[0]) == 0) != (kind == "GREEN"):
        raise ValueError("temporary RED must fail and GREEN must pass")
    if len(lines) != 3 or not lines[1].startswith(stamp_lib.TEMPORARY_PREFIX):
        raise ValueError(f"the {kind} entry needs its temporary check and log")
    data = json.loads(lines[1].removeprefix(stamp_lib.TEMPORARY_PREFIX))
    check = data["check"]
    if lines[0] != f"command: {check['command']}" or check["label"] != label:
        raise ValueError(f"the {kind} command and label must match the capture")
    arguments = argparse.Namespace(**check, kind=kind, input=list(check["inputs"]), log=Path(data["log"]))
    if stamp_lib.get_temporary_check(arguments, directory) != check:
        raise ValueError(f"the {kind} inputs, worktree, directory and HEAD must match")
    log, _ = red_proof.read_regular_file(arguments.log)
    output = log.decode("utf-8", errors="replace")
    if stamp_lib.format_log_digest_line(log) != lines[2] or output.splitlines()[-40:] != tail:
        raise ValueError(f"the {kind} raw log must match the capture")
    return Run(header + body, check, output, data["started"])


def get_capture_window(run: Run, kind: str, records: list[dict]) -> capture_calls.CaptureWindow:
    stamp = kind, stamp_lib.get_entry_digest(run.entry)
    window = capture_calls.get_capture_windows(records).get(stamp)
    if window is None:
        raise ValueError(f"this agent needs its own stamped temporary {kind} capture")
    words = capture_calls.get_capture_words(window.command) or []
    if red_proof.get_capture_label(words) != run.check["label"] or "--temporary" not in words:
        raise ValueError(f"the temporary {kind} capture needs the same label")
    captured = capture_calls.get_captured_run(window.command)
    if not captured or captured[1:] != (run.check["command"],):
        raise ValueError(f"the {kind} command must match its capture")
    return window


def has_expected_assertion(output: str, expectation: str) -> bool:
    if evidence_entries.get_early_failure(output):
        return False
    runners = evidence_entries.get_output_runners(output)
    if not runners:
        failure = PYTHON_ASSERTION.search(output.strip())
        return failure is not None and expectation in failure.group(1)
    for runner in runners:
        for assertion in re.finditer(runner.intent, output, re.MULTILINE):
            if expectation in output[assertion.start():].splitlines()[0]:
                return True
    return False


def get_agent_id(payload: dict) -> str:
    agent = payload.get("agent_id")
    if not isinstance(agent, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", agent):
        raise ValueError("temporary proof needs an agent identity")
    return agent


def approve(red: Run, payload: dict, records: list[dict]) -> None:
    if payload.get("agent_type") != red_proof.RED_VERIFIER_AGENT_TYPE:
        raise ValueError("only the RED verifier can approve temporary evidence")
    get_capture_window(red, "RED", records)
    if not has_expected_assertion(red.output, red.check["expect"]):
        raise ValueError("the temporary RED log must show the expected failed assertion")
    pin = stamp_lib.get_temporary_pin(red.entry, red.check["label"])
    red_proof.append_red_pins_or_raise([(pin, f"{get_agent_id(payload)}\t{time.time_ns()}")])


def check_approval(red: Run, green: Run, payload: dict, records: list[dict]) -> None:
    if green.check != red.check:
        raise ValueError("GREEN must repeat the verifier's exact temporary check")
    window = get_capture_window(green, "GREEN", records)
    pin = stamp_lib.get_temporary_pin(red.entry, red.check["label"])
    coder = get_agent_id(payload)
    for line in reversed(red_proof.read_pin_lines()):
        match = stamp_lib.APPROVAL_LINE.fullmatch(line)
        if match and line.startswith(pin + "\t"):
            verifier, approved = match.group(3), int(match.group(4))
            moment = datetime.fromtimestamp(approved / 1e9, timezone.utc)
            if coder == verifier or green.started <= approved or not red_proof.is_launched_after(window.launched_at, moment):
                raise ValueError("another agent must launch GREEN after verifier approval")
            return
    raise ValueError("the verifier must approve the current temporary RED entry")


def check_attempt(attempt: list, records: list[dict], payload: dict, command: str, label: str) -> None:
    cwd = Path(payload["cwd"])
    if is_approval_request(command):
        if get_approval_label(command) != label or [item[0] for item in attempt] != ["RED"]:
            raise ValueError("approval requires a single temporary RED entry for this label")
        target = re.match(r"cd +(/[\w.+/-]+) +&& ", command.lstrip())
        directory = Path(target.group(1)) if target else cwd
        approve(get_temporary_run(attempt[0], directory, label), payload, records)
        return
    if [item[0] for item in attempt] != ["RED", "GREEN"]:
        raise ValueError("temporary checks require one approved RED and a passing GREEN")
    if payload.get("agent_type") == red_proof.RED_VERIFIER_AGENT_TYPE:
        raise ValueError("the verifier can only approve a temporary RED")
    directory = Path(cwd, commit_paths.get_directory_named_by_every_step(command) or ".")
    red, green = [get_temporary_run(item, directory, label) for item in attempt]
    check_approval(red, green, payload, records)
