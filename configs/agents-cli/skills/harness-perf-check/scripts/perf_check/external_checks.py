"""The helper scripts check.py runs: the agent-contract checker,
the density scan and the skill-boundary check."""

import subprocess
import sys

from perf_check.budgets import status_of
from perf_check.text_measures import decoded

DENSITY_HEADING = "## Density check (256 chars / 32 words per line, excl. synced/)"
DENSITY_COMPLETED_CODES = (0, 1)


def _captured(command, stderr):
    """The command's exit code, stdout and stderr, trailing
    newlines dropped; an unrunnable command reads as code
    126."""
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=stderr)
    except OSError as error:
        return 126, "", str(error)
    stdout = decoded(result.stdout).rstrip("\n")
    errors = decoded(result.stderr or b"").rstrip("\n")
    return result.returncode, stdout, errors


def agent_contract(script, agents_dir, agent_count):
    """The contract status row, the failure section and whether
    any agent fails."""
    if agents_dir is None:
        return "| Agent-authoring contract | - | - | No agents directory |", [], False
    code, output, _errors = _captured([script, agents_dir], subprocess.STDOUT)
    offending = sum(1 for line in output.split("\n") if line.startswith("== "))
    if code and not offending:
        failure = f"Agent contract check failed for {agents_dir} (exit {code})"
        return f"| {failure} | - | 0 | OVER |", [failure, output, ""], True
    row = (
        f"| Agent-authoring contract failures ({agents_dir}) | {offending} of {agent_count}"
        f" | 0 | {status_of(offending, 0)} |"
    )
    section = ["## Agent-authoring contract failures", "", output, ""] if offending else []
    return row, section, offending > 0


def density_section(script, targets):
    """The density section and whether it fails; a scan
    exiting past 1 stopped early, so its partial count never
    reads OK."""
    code, output, errors = _captured([script, "density", *targets], subprocess.PIPE)
    lines = output.split("\n")
    total = sum(1 for line in lines if line[:1].isdigit() and line[:1].isascii())
    if code not in DENSITY_COMPLETED_CODES or (code == 1 and not total):
        reason = errors or f"exit {code} without a complete result"
        return [DENSITY_HEADING, "", f"FAIL density scan could not complete: {reason}", ""], True
    status = "OVER" if total else "OK"
    section = [DENSITY_HEADING, "", f"Total violations: {total} ({status})"]
    if total:
        section += ["", "Per-file:", *_per_file_counts(lines)]
    return section + [""], total > 0


def _per_file_counts(lines):
    counts = {}
    current = ""
    for line in lines:
        if line.startswith("=="):
            fields = line.split()
            current = fields[1] if len(fields) > 1 else ""
        elif line[:1].isdigit() and line[:1].isascii():
            counts[current] = counts.get(current, 0) + 1
    return sorted(f"- {file}: {count}" for file, count in counts.items())


def skill_boundaries_failed(script, skills_dir):
    """Runs the boundary check with its output passed straight
    through; True when it fails."""
    sys.stdout.flush()
    return subprocess.run(["python3", script, skills_dir]).returncode != 0
