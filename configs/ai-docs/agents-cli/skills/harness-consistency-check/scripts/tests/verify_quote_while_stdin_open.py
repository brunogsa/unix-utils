import array
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import termios
import time


PROCESS_TIMEOUT = 5


def wait_for_stdin_read(read_end):
    deadline = time.monotonic() + PROCESS_TIMEOUT
    remaining = array.array("i", [0])
    while time.monotonic() < deadline:
        fcntl.ioctl(read_end.fileno(), termios.FIONREAD, remaining)
        if not remaining[0]:
            return
        time.sleep(0.005)
    raise TimeoutError("verifier did not read from stdin")


def check_with_open_stdin(verifier, *, target, expected_error, before_eof=None):
    environment = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
    reader, writer = os.pipe()
    with os.fdopen(reader, "rb") as read_end, os.fdopen(writer, "wb") as write_end:
        write_end.write(b"initial wording\n")
        write_end.flush()
        with subprocess.Popen(
            [verifier, str(target)], stdin=read_end, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=environment,
        ) as child:
            stdout, stderr = capture_result(
                child, read_end=read_end, write_end=write_end, before_eof=before_eof,
            )
    actual = (child.returncode, stdout, stderr)
    expected = (1, b"", expected_error.encode() + b"\n")
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


def capture_result(child, *, read_end, write_end, before_eof):
    try:
        if before_eof is not None:
            wait_for_stdin_read(read_end)
            before_eof()
            write_end.close()
        return child.communicate(timeout=PROCESS_TIMEOUT)
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()


def main(verifier, scenario):
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "notes.md"
        if scenario == "missing":
            check_with_open_stdin(
                verifier, target=target, expected_error=f"ERROR: target file not found: {target}",
            )
        else:
            target.write_bytes(b"initial wording\n")
            check_with_open_stdin(
                verifier, target=target,
                expected_error=f"ERROR: quote not found verbatim (as a contiguous block) in {target}",
                before_eof=lambda: target.write_bytes(b"edited wording\n"),
            )


if __name__ == "__main__":
    main(*sys.argv[1:])
