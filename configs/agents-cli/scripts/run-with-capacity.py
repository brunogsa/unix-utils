import argparse
import os
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from machine.headroom import NoCpuCapacity, probe_headroom
from machine.machine_capacity import WaitTimes, slot_environment
from machine.resource_admission import claim_resources, resource_estimate


def parse_command():
    parser = argparse.ArgumentParser(description="Run one command within the shared CPU and memory budget.")
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--memory-mib", "--memory-mb", type=int, required=True)
    parser.add_argument("--slot")
    parser.add_argument("--wait-seconds", type=int, default=300)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    if options.wait_seconds < 0 or options.command[:1] != ["--"] or len(options.command) < 2:
        parser.error("Expected a nonnegative wait and -- COMMAND [ARG ...]")
    record = {"cpu": options.cpu, "memory_mib": options.memory_mib}
    if options.slot is not None:
        record["slot"] = options.slot
    try:
        estimate = resource_estimate(record)
    except ValueError as error:
        raise ValueError(f"Command requires {error}") from error
    return estimate, options.wait_seconds, options.command[1:]


def wait_for_capacity(*, estimate, timeout, leases):
    deadline = time.monotonic() + timeout
    waits = WaitTimes()
    while True:
        try:
            verdict = probe_headroom(30)
            return claim_resources(
                estimate=estimate, verdict=verdict, leases=leases, workers=None, waits=waits,
            )
        except NoCpuCapacity:
            raise
        except (OSError, ValueError) as error:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            waits.retry(error, min(remaining, 0.2))


def main():
    try:
        estimate, timeout, command = parse_command()
        with ExitStack() as leases:
            claims, descriptors = wait_for_capacity(estimate=estimate, timeout=timeout, leases=leases)
            environment = {**os.environ, **slot_environment(claims)}
            return subprocess.call(command, env=environment, pass_fds=descriptors)
    except (OSError, ValueError) as error:
        print(f"Capacity held. {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
