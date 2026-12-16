"""Blackbox CLI tests for scripts/check-pr-mermaid.py.

Needs mmdc on PATH: every render case runs the real
mermaid-cli, since a stubbed renderer would pass a diagram
GitHub still rejects. Without mmdc the render cases fail; they
never skip. HOME is private, so PUPPETEER_CACHE_DIR points mmdc
at the caller's existing headless-browser cache.

Usage:
  pytest scripts/tests/check-pr-mermaid.test.py
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[4] / "scripts"
SCRIPT = SCRIPTS_DIR / "check-pr-mermaid.py"
SHIM = SCRIPTS_DIR / "check-pr-mermaid.sh"


def write_body(tmp_path, body):
    path = tmp_path / "body.md"
    path.write_text(body + "\n")
    return path


@pytest.fixture
def run(tmp_path, child_process_env):
    home = tmp_path / "home"
    home.mkdir()
    env = child_process_env({
        "PATH": os.environ["PATH"],
        "LC_ALL": "C",
        "HOME": str(home),
        "PUPPETEER_CACHE_DIR": os.environ.get("PUPPETEER_CACHE_DIR", str(Path.home() / ".cache" / "puppeteer")),
    })

    def run_script(*args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env)

    return run_script


SEMICOLON_BODY = """## Architecture

```mermaid
sequenceDiagram
    participant Q as SQS consumer
    participant B as School sync handler
    Q->>B: deliver school event
    B-->>Q: rethrown as is; the SQS consumer deletes it
```"""

PASSING_BODIES = [
    (
        "it_should_pass_a_valid_flowchart",
        """## Architecture

```mermaid
flowchart LR
    crm["CRM school event"] --> router["PIC brands router"]
    router -->|"routed"| erp["ERP hub consumer"]
```""",
    ),
    (
        "it_should_pass_a_valid_sequence_diagram",
        """## Architecture

```mermaid
sequenceDiagram
    participant Q as SQS consumer
    participant B as School sync handler
    Q->>B: deliver school event
    B-->>Q: rethrown as is (the SQS consumer deletes it)
```""",
    ),
    (
        "it_should_pass_a_body_with_no_mermaid_diagram",
        """## Context

Routes CRM school-state errors to the error monitor.

```json
{ "schoolDocNumber": "12345678000195" }
```""",
    ),
    (
        "it_should_pass_a_flowchart_with_a_well_formed_percent_comment",
        """## Architecture

```mermaid
flowchart LR
    %% the router decides the brand
    crm["CRM school event"] --> router["PIC brands router"]
```""",
    ),
]


def test_should_fail_a_sequence_diagram_whose_message_holds_a_semicolon(tmp_path, run):
    result = run(write_body(tmp_path, SEMICOLON_BODY))
    assert result.returncode == 3
    assert "Parse error on line 5" in result.stderr
    assert "consumer deletes it" in result.stderr


@pytest.mark.parametrize("body", [c[1] for c in PASSING_BODIES], ids=[c[0] for c in PASSING_BODIES])
def test_should_pass(tmp_path, run, body):
    result = run(write_body(tmp_path, body))
    assert result.returncode == 0, result.stderr


def test_should_fail_a_body_whose_second_diagram_is_broken_after_a_valid_first_one(tmp_path, run):
    body = """## Architecture

```mermaid
flowchart LR
    crm["CRM school event"] --> router["PIC brands router"]
```

## Sequence

```mermaid
sequenceDiagram
    participant Q as SQS consumer
    participant B as School sync handler
    B-->>Q: ack; message deleted
```"""
    assert run(write_body(tmp_path, body)).returncode == 3


def test_should_fail_with_an_install_hint_when_mmdc_is_not_installed(tmp_path, child_process_env):
    fixture = write_body(tmp_path, '```mermaid\nflowchart LR\n    a["start"] --> b["end"]\n```')
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(fixture)],
        capture_output=True,
        text=True,
        env=child_process_env({"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}),
    )
    assert result.returncode == 4
    assert "npm install -g @mermaid-js/mermaid-cli" in result.stderr


def test_should_fail_a_flowchart_with_a_bare_percent_comment_line(tmp_path, run):
    body = """## Architecture

```mermaid
flowchart LR
    crm["CRM school event"] --> router["PIC brands router"]
    %%
    router --> erp["ERP hub consumer"]
```"""
    result = run(write_body(tmp_path, body))
    assert result.returncode == 3
    assert "phantom" in result.stderr
    assert "%%" in result.stderr


def test_should_exit_1_when_the_file_does_not_exist(tmp_path, run):
    assert run(tmp_path / "does-not-exist.md").returncode == 1


def test_should_exit_1_when_called_with_no_argument(run):
    assert run().returncode == 1


def test_the_shell_shim_execs_the_python_entry_script(tmp_path):
    completed = subprocess.run(
        [str(SHIM), "--help"],
        capture_output=True,
        text=True,
        env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]},
    )
    assert (completed.returncode, completed.stdout.startswith("check-pr-mermaid.py - ")) == (0, True)
