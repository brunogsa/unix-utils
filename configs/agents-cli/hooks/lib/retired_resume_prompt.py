import fcntl
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from trusted_scratchpad import untrusted_reason


SENDER = "post-resume-prompt-after-api-error.py"
STATE = ".claude-stopfailure-resume"
COUNT = re.compile(r"[a-f0-9]{64}\.count")
RESERVATION = re.compile(rb"([123])(?: ([a-f0-9]{32}))?\n")


def check_home(home):
    if not home.is_absolute() or os.path.normpath(home) == home.anchor:
        raise ValueError("HOME must be an absolute path to a directory below the filesystem root")
    try:
        directory = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as error:
        raise ValueError(f"Home must be a directory without a symbolic link at {home}: {error}") from error
    try:
        reason = untrusted_reason(os.fstat(directory))
        if reason:
            raise ValueError(f"Cannot trust home {home}: {reason}")
    finally:
        os.close(directory)


def check_installation(home):
    check_home(home)
    client = home / ".claude"
    settings = json.loads((client / "settings.json").read_text(encoding="utf-8"))
    if not isinstance(settings, dict) or not isinstance(settings.get("hooks"), dict):
        raise ValueError("Cannot verify Claude hook registrations")
    if SENDER in json.dumps(settings["hooks"]):
        raise ValueError("Disable the resume scheduler and reset hook before activation")
    script = client / "hooks" / SENDER
    if not script.parent.is_dir():
        raise ValueError(f"Cannot verify the installed hooks in {script.parent}")
    try:
        script.lstat()
    except FileNotFoundError:
        return script.resolve()
    raise ValueError(f"Rollback or upgrade still exposes {script}")


def pending_reservations(directory):
    pending = {}
    for name in os.listdir(directory):
        if not COUNT.fullmatch(name):
            continue
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as stream:
            status = os.fstat(stream.fileno())
            if not stat.S_ISREG(status.st_mode) or untrusted_reason(status) or status.st_nlink != 1:
                raise ValueError(f"Cannot establish reservation ownership for {name}")
            match = RESERVATION.fullmatch(stream.read(36))
            if not match:
                raise ValueError(f"Unrecognized resume state in {name}")
            attempt, token = match.groups()
            if token:
                pending[Path(name).stem] = (attempt.decode(), token.decode())
    return pending


def verified_key(job, *, script, pending):
    uid, arguments = job
    if uid != os.getuid() or len(arguments) != 7:
        return None
    interpreter, path, operation, pane, attempt, key, token = arguments
    if interpreter != sys.executable or path != str(script) or operation != "--send":
        return None
    if re.fullmatch(r"%[0-9]+", pane) and pending.get(key) == (attempt, token):
        return key
    return None


def pending_senders(jobs, *, script, pending):
    snapshot = jobs.snapshot()
    if snapshot is None:
        raise ValueError("Cannot check for running resume senders")
    senders = {}
    for job in snapshot:
        if not any(SENDER in argument for argument in job[1]):
            continue
        key = verified_key(job, script=script, pending=pending)
        if key is None or key in senders:
            raise ValueError("A resume sender may already be delivering or has uncertain identity")
        senders[key] = job
    if pending.keys() != senders.keys():
        raise ValueError("A delayed reservation has no verified job owner")
    return senders


def retire_pending_jobs(directory, *, jobs, script):
    status = os.fstat(directory)
    if status.st_uid != os.getuid() or stat.S_IMODE(status.st_mode) != 0o700:
        raise ValueError("Resume state must be private and owned by the current user")
    fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
    pending = pending_reservations(directory)
    senders = pending_senders(jobs, script=script, pending=pending)
    for key, job in senders.items():
        if not jobs.cancel(job):
            raise ValueError(f"Cannot confirm cancellation for {key}")
        os.unlink(f"{key}.count", dir_fd=directory)
    remaining = pending_senders(jobs, script=script, pending=pending_reservations(directory))
    if remaining:
        raise ValueError("New delayed prompts appeared during retirement")


def retire(home, jobs) -> tuple[str, ...]:
    try:
        script = check_installation(home)
        state = home / STATE
        state.mkdir(mode=0o700, exist_ok=True)
        directory = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            retire_pending_jobs(directory, jobs=jobs, script=script)
            check_installation(home)
        finally:
            os.close(directory)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return (str(error),)
    return ()


class ProcessInventory:
    def snapshot(self):
        result = subprocess.run(
            ["ps", "-axww", "-o", "uid=,pid=,command="],
            stdin=subprocess.DEVNULL, capture_output=True, check=True, text=True, timeout=5,
        )
        if result.stderr or not result.stdout.strip():
            raise ValueError("Incomplete process inventory")
        for row in result.stdout.splitlines():
            uid, pid, command = row.split(maxsplit=2)
            if not uid.isdecimal() or not pid.isdecimal():
                raise ValueError("Cannot verify process owner and identity")
            if SENDER in command:
                raise ValueError(f"Wait for legacy resume process {pid} to exit before activation")
        return ()


def print_help():
    print("""Usage: python3 retired_resume_prompt.py
Check installed Claude hooks, private reservations and running senders before activation or rollback.
Exit 0 when clear, 1 when blocked, 2 for invalid arguments.""")


def main() -> int:
    if sys.argv[1:] == ["--help"]:
        print_help()
        return 0
    if len(sys.argv) != 1:
        print("Unexpected arguments. See --help.", file=sys.stderr)
        return 2
    home = Path(os.environ.get("HOME", ""))
    blockers = retire(home, ProcessInventory())
    if blockers:
        print(*blockers, file=sys.stderr)
        return 1
    print("Delayed prompt scheduling is disabled and no legacy senders remain.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
