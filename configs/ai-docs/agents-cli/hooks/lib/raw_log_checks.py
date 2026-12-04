"""Checks the commit-evidence hook runs to tie a RED entry to the
full raw log its capture saved, before it reads that log.
"""


def get_log_match_problem(
    *, tail_lines: list[str], recorded_digest_lines: list[str], log: bytes, log_path: str, log_digest_line: str
) -> str | None:
    # The tail lets an empty copy match any log, and the mtime
    # can be set back with touch, so the recorded sha256 is the
    # only tie a later edit of the log cannot keep.
    if not tail_lines:
        return f"records no output line under its `exit:` line, so nothing ties it to the raw log {log_path}"
    output_lines = log.decode("utf-8", errors="replace").splitlines()
    if output_lines[-len(tail_lines) :] != tail_lines:
        return (
            f"names the raw log {log_path}, which does not end with the output lines its entry recorded, "
            "so it is no full copy of that run's output"
        )
    if not recorded_digest_lines:
        return (
            f"records no `log-sha256:` digest of its raw log {log_path}; rerun its capture with the current "
            "capture-tdd-evidence.py, which records it"
        )
    if recorded_digest_lines[-1] != log_digest_line:
        return f"names the raw log {log_path}, whose sha256 does not match the sha256 its entry recorded"
    return None
