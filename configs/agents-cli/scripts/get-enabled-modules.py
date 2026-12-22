#!/usr/bin/env python3
import json
import os
import sys

LINEAR_PLUGIN_KEY = "linear@claude-plugins-official"


def get_settings_path():
    return os.environ.get("CLAUDE_SETTINGS") or os.path.expanduser("~/.claude/settings.json")


def get_enabled_plugins(settings_path):
    try:
        with open(settings_path, encoding="utf-8") as settings_file:
            settings = json.load(settings_file)
    except (OSError, ValueError):
        if os.path.exists(settings_path):
            print(
                f"get-enabled-modules.py: cannot read {settings_path} - reporting Linear absent",
                file=sys.stderr,
            )
        return {}

    enabled_plugins = settings.get("enabledPlugins") if isinstance(settings, dict) else None
    return enabled_plugins if isinstance(enabled_plugins, dict) else {}


def is_linear_enabled(enabled_plugins):
    return enabled_plugins.get(LINEAR_PLUGIN_KEY) is True


def print_help():
    print(
        "Usage: get-enabled-modules.py [--help]\n"
        "Read CLAUDE_SETTINGS or ~/.claude/settings.json and print linear=true or linear=false.\n"
        "Missing or invalid settings count as disabled."
    )


def main():
    if sys.argv[1:] == ["--help"]:
        print_help()
        return 0
    if sys.argv[1:]:
        print("Unexpected arguments. See --help.", file=sys.stderr)
        return 1
    enabled_plugins = get_enabled_plugins(get_settings_path())
    print(f"linear={str(is_linear_enabled(enabled_plugins)).lower()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
