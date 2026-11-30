#!/usr/bin/env python3
# claude_cli.py - Run `claude -p` and return its text response.
#
# Usage:
#   import claude_cli
#   claude_cli.call_claude(prompt, model, timeout)
#
# stdin: the prompt, passed to `claude -p` over stdin
# stdout: none; call_claude returns the text response
# exit: not a CLI; call_claude raises RuntimeError when
#   `claude -p` exits non-zero

import os
import subprocess


def call_claude(
    prompt: str,
    model: str | None,
    timeout: int,
    extra_args: tuple[str, ...] = (),
    cwd: str | None = None,
) -> str:
    """Run `claude -p` with the prompt on stdin and return the
    text response.

    Prompt goes over stdin (not argv) because a caller can embed
    a whole SKILL.md body, which can exceed a comfortable argv
    length.
    """
    cmd = ["claude", "-p", "--output-format", "text"]
    if model:
        cmd.extend(["--model", model])
    cmd.extend(extra_args)

    # Remove CLAUDECODE env var to allow nesting claude -p
    # inside a Claude Code session.
    # The guard is for interactive terminal conflicts;
    # programmatic subprocess usage is safe.
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}

    result = subprocess.run(
        cmd,
        input=prompt,
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
        cwd=cwd,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"claude -p exited {result.returncode}\nstderr: {result.stderr}"
        )
    return result.stdout
