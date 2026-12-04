"""Where each segment reads and writes. Every path is overridable
from the environment, so tests never touch the real credentials,
caches or Claude Code install."""

import hashlib
import os
import shutil


def _home(env):
    return env.get("HOME", "")


def _set_or(env, name, fallback):
    value = env.get(name, "")
    return value if value else fallback


def credentials_file(env):
    return _set_or(env, "STATUSLINE_CREDENTIALS_FILE", _home(env) + "/.claude/.credentials.json")


def tier_cache(env):
    return _set_or(env, "STATUSLINE_TIER_CACHE", _home(env) + "/.claude/.statusline-tier-cache")


def model_rates_cache(env):
    return _set_or(env, "STATUSLINE_MODEL_RATES_CACHE", _home(env) + "/.cache/statusline-tier/model-rates.json")


def _entered_directory(path):
    """What `cd path && pwd` prints, or path itself when it cannot
    be entered."""
    if not (os.path.isdir(path) and os.access(path, os.X_OK)):
        return path
    return os.path.normpath(os.path.join(os.getcwd(), path))


def usage_cache(env):
    """ccstatusline's usage cache: `usage-<hash>.json`, where <hash>
    is the first 16 hex digits of the SHA-256 of the Claude config
    dir, so each config dir gets its own cache."""
    explicit = env.get("STATUSLINE_USAGE_CACHE", "")
    if explicit:
        return explicit
    config_dir = _entered_directory(_set_or(env, "CLAUDE_CONFIG_DIR", _home(env) + "/.claude"))
    digest = hashlib.sha256(config_dir.encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return f"{_home(env)}/.cache/ccstatusline/usage-{digest}.json"


def claude_binary(env):
    """The Claude Code binary whose catalog prices this session,
    symlinks resolved, or None when it does not exist.

    A set STATUSLINE_CLAUDE_BINARY is the only candidate, even when
    it names nothing, so a test stays isolated from the real
    install."""
    if "STATUSLINE_CLAUDE_BINARY" in env:
        candidate = env["STATUSLINE_CLAUDE_BINARY"]
    else:
        found = shutil.which("claude", path=env.get("PATH", os.defpath))
        candidate = found or _home(env) + "/.local/bin/claude"
    if not candidate or not os.path.exists(candidate):
        return None
    return os.path.realpath(candidate)


def mtime_epoch(path):
    """Whole epoch seconds of path's mtime, or None."""
    try:
        return os.stat(path).st_mtime_ns // 10**9
    except OSError:
        return None
