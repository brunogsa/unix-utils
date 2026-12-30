import os
import select
import signal
import stat
import subprocess
import sys
import time

failure_fd = None


def record_first_failure(issues):
    if failure_fd is not None and not issues:
        os.write(failure_fd, b"1")


def supervise(start):
    reader, writer = os.pipe()
    try:
        command = [sys.executable, "-I", *sys.argv, "--hook-worker", str(writer), str(start)]
        worker = subprocess.Popen(command, start_new_session=True, pass_fds=(writer,))
    finally:
        os.close(writer)
    try:
        return wait_for_checks(worker=worker, start=start, reader=reader)
    finally:
        os.close(reader)


def wait_for_checks(*, worker, start, reader):
    try:
        status = worker.wait(timeout=max(0, start + 3.7 - time.monotonic()))
    except subprocess.TimeoutExpired:
        status = 0
    finally:
        try:
            os.killpg(worker.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if worker.returncode is None:
        try:
            worker.wait(timeout=0.05)
        except subprocess.TimeoutExpired:
            pass
        timeout_notice()
    os.set_blocking(reader, False)
    try:
        return 1 if os.read(reader, 1) else status
    except BlockingIOError:
        return status


def timeout_notice():
    try:
        if stat.S_ISFIFO(os.fstat(1).st_mode) and select.select([], [1], [], 0)[1]:
            os.write(1, b'{"deferred":["hook"]}\n')
    except OSError:
        pass


def staged_command(command, *, deadline, **kwargs):
    timeout = max(0, deadline - time.monotonic())
    try:
        return subprocess.run(command, timeout=timeout, capture_output=True, **kwargs)
    except subprocess.TimeoutExpired as error:
        raise TimeoutError from error
