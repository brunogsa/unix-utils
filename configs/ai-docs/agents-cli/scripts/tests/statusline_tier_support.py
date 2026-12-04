"""Fixtures for the statusline-tier*.test.py suites in this directory.

`run_cli` calls the package's entry point in-process with a private
environment. `run_script` runs the real entry script as a child
process. Fake `security`, `ccburn` and `ccstatusline` binaries are
written once per session and symlinked into each test's sandbox,
since this host's endpoint scanner charges seconds for the first
exec of every new script. No test reaches the real Keychain, the
real Claude config, or a live service.
"""

import hashlib
import io
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from statusline_tier import cli

REPO_CONFIG_DIR = SCRIPTS_DIR.parent
SCRIPT = SCRIPTS_DIR / "statusline-tier.py"
ADVISOR_POLICY = SCRIPTS_DIR / "advisor_policy.py"
SETTINGS_JSON = REPO_CONFIG_DIR / "settings.json"
CCSTATUSLINE_CONFIG = REPO_CONFIG_DIR / "ccstatusline" / "settings.json"
SYSTEM_PATH = "/usr/bin:/bin"
RENDER_PATH_TAIL = "/usr/bin:/bin:/opt/homebrew/bin"
KEYCHAIN_MDAT = "20260730082118Z"

FAKE_SECURITY = r"""#!/bin/bash
{
  read -r fake_mdat
  read -r fake_kill_parent
  read -r fake_delay_after_secret_secs
  read -r fake_secret_read_sentinel
  read -r fake_mode
} < "$(dirname "$0")/security-fixture"

case "$*" in
  *" -w"*)
    if [ "$fake_mode" = "hang" ]; then
      exec sleep 999999
    fi
    [ -n "$fake_secret_read_sentinel" ] && touch "$fake_secret_read_sentinel"
    printf '%s' "$fake_mode"
    if [ "$fake_kill_parent" = "kill-parent" ]; then
      kill -TERM "$PPID" 2>/dev/null
      for _ in $(seq 1 100); do
        kill -0 "$PPID" 2>/dev/null || break
        sleep 0.01
      done
    fi
    if [ "$fake_delay_after_secret_secs" != "0" ]; then
      sleep "$fake_delay_after_secret_secs"
    fi
    ;;
  *)
    printf 'keychain: "Claude Code-credentials"\nclass: "genp"\nattributes:\n    "cdat"<timedate>=%s\n    "mdat"<timedate>=%s\n' "$fake_mdat" "$fake_mdat"
    ;;
esac
"""

FAKE_CCBURN = "#!/bin/sh\ncat\n"

# Mirrors ccstatusline's own execSync contract: a non-zero exit
# renders "[Exit: N]", empty stdout omits the widget.
FAKE_CCSTATUSLINE = r"""#!/bin/bash
payload="$(cat)"
config_file="$HOME/.config/ccstatusline/settings.json"
out=""
while IFS= read -r widget; do
  type=$(printf '%s' "$widget" | jq -r '.type')
  case "$type" in
    custom-command)
      marker=$(printf '%s' "$widget" | jq -r '.id')
      cmd=$(printf '%s' "$widget" | jq -r '.commandPath')
      val=$(printf '%s' "$payload" | eval "$cmd" 2>/dev/null)
      status=$?
      [ "$status" -ne 0 ] && val="[Exit: ${status}]"
      ;;
    custom-text)
      marker="text"
      val=$(printf '%s' "$widget" | jq -r '.customText')
      ;;
    model)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.model.display_name // .model // empty')
      ;;
    thinking-effort)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.effort.level // empty')
      ;;
    context-length)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.context_window.context_window_size // empty')
      ;;
    context-percentage)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.context_window.used_percentage // empty')
      ;;
    session-cost)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.cost.total_cost_usd // empty')
      ;;
    session-usage)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.five_hour.used_percentage // empty')
      ;;
    reset-timer)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.five_hour.resets_at // empty')
      ;;
    weekly-usage)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.seven_day.used_percentage // empty')
      ;;
    weekly-reset-timer)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.seven_day.resets_at // empty')
      ;;
    *)
      marker="$type"
      val=""
      ;;
  esac
  [ -n "$val" ] && out="${out}[${marker}:${val}]"
done < <(jq -c '.lines[][]' "$config_file")
printf '%s\n' "$out"
"""


@dataclass
class Result:
    code: int
    out: str
    err: str


@dataclass
class Fakes:
    """The session's shared fake binaries."""

    directory: Path

    def link(self, name, bin_dir):
        bin_dir.mkdir(parents=True, exist_ok=True)
        target = bin_dir / name
        if target.is_symlink() or target.exists():
            target.unlink()
        target.symlink_to(self.directory / name)


def _write_executable(path, text):
    path.write_text(text)
    path.chmod(0o755)


def _warm_up(directory):
    """Pay each fake's first-exec scan once, before any test's
    timing budget starts."""
    (directory / "security-fixture").write_text("\n\n0\n\n\n")
    for argv in ([str(directory / "security"), "warm-up"], [str(directory / "ccburn")]):
        subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    subprocess.run(
        [str(directory / "ccstatusline")], stdin=subprocess.DEVNULL, capture_output=True,
        env={"HOME": "/nonexistent", "PATH": RENDER_PATH_TAIL}, check=False,
    )
    subprocess.run(
        [sys.executable, str(SCRIPT), "--help"], capture_output=True, check=False,
        env={"HOME": "/nonexistent", "PATH": SYSTEM_PATH},
    )


def write_shared_fakes(tmp_path_factory):
    """The fakes, written and warmed once for a session-scoped
    fixture in each suite."""
    directory = tmp_path_factory.mktemp("statusline-tier-shared-fakes")
    _write_executable(directory / "security", FAKE_SECURITY)
    _write_executable(directory / "ccburn", FAKE_CCBURN)
    _write_executable(directory / "ccstatusline", FAKE_CCSTATUSLINE)
    _warm_up(directory)
    return Fakes(directory)


def make_home(tmp_path):
    """A private HOME for one test."""
    home = tmp_path / "home"
    (home / "bin").mkdir(parents=True)
    return home


def write_fake_security(bin_dir, fakes, mode, **options):
    """Install the fake `security` in bin_dir. `mode` is the secret
    JSON the `-w` read prints, or "hang" for a password prompt
    that never returns. `options` may set kill_parent, delay or
    sentinel."""
    settings = {"kill_parent": "", "delay": "0", "sentinel": ""}
    unknown = set(options) - set(settings)
    if unknown:
        raise TypeError(f"unknown fake security options: {sorted(unknown)}")
    settings.update(options)
    fixture = f"{KEYCHAIN_MDAT}\n{settings['kill_parent']}\n{settings['delay']}\n{settings['sentinel']}\n{mode}\n"
    bin_dir.mkdir(parents=True, exist_ok=True)
    (bin_dir / "security-fixture").write_text(fixture)
    fakes.link("security", bin_dir)


def private_env(home, **overrides):
    env = {"HOME": str(home), "PATH": f"{home / 'bin'}:{SYSTEM_PATH}"}
    env.update({key: str(value) for key, value in overrides.items()})
    return env


def run_cli(arguments, env, stdin=b"", now=None, scripts_dir=SCRIPTS_DIR):
    """Run one statusline-tier mode in-process."""
    out, err = io.BytesIO(), io.BytesIO()
    invocation = cli.Invocation(
        env=env, read_stdin=lambda: stdin, out=out, err=err,
        now=(lambda: now) if now is not None else __import__("time").time, scripts_dir=Path(scripts_dir),
    )
    code = cli.main(list(arguments), invocation)
    return Result(code, out.getvalue().decode("utf-8"), err.getvalue().decode("utf-8"))


def run_script(arguments, env, stdin=b"", timeout=30):
    """Run the real entry script as a child process."""
    completed = subprocess.run(
        [str(SCRIPT), *arguments], input=stdin, capture_output=True, env=env, timeout=timeout, check=False,
    )
    return Result(completed.returncode, completed.stdout.decode("utf-8"), completed.stderr.decode("utf-8"))


def snapshot_statusline_command(settings_path):
    """settings.json's statusLine.command, or None when the file is
    unreadable or has none.

    Read once per session: every concurrent Claude Code session
    rewrites this file through /model, /effort and /advisor."""
    try:
        command = json.loads(Path(settings_path).read_text()).get("statusLine", {}).get("command")
    except (OSError, ValueError, AttributeError):
        return None
    return command or None


def usage_cache_path(home):
    config_dir = os.path.realpath(home / ".claude")
    digest = hashlib.sha256(config_dir.encode()).hexdigest()[:16]
    return home / ".cache" / "ccstatusline" / f"usage-{digest}.json"
