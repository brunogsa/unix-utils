"""A stateful stand-in for the tmux client, shared by the suites
that test the tmux window-title scripts and hooks.

It answers the handful of commands those scripts send -
display-message, show-options, set-option, set-window-option,
rename-window, split-window and kill-pane - against an in-memory
server with panes, windows and their options, and it records
every argv it receives.

Run as a program, it serves one tmux call against a JSON state
file (FAKE_TMUX_STATE) and appends the call to FAKE_TMUX_LOG, so
a `tmux` stub placed first on PATH lets a subprocess reach it.
No real tmux server is ever started or contacted.
"""

import json
import os
import re
import sys
from pathlib import Path

FIRST_PANE = "%0"
FIRST_WINDOW = "@0"
FIRST_WINDOW_NAME = "cat"
FORMAT_VARIABLE = re.compile(r"#\{([a-z_]+)\}")
VALUE_FLAGS = {"t", "F", "c", "n"}


def new_state():
    """The state of a fresh server: one session, one window
    running `cat`, one pane, all viewed by an attached
    client."""
    return {
        "panes": {FIRST_PANE: {"window": FIRST_WINDOW, "options": {}, "active": "1"}},
        "windows": {FIRST_WINDOW: {"name": FIRST_WINDOW_NAME, "options": {}, "active": "1"}},
        "session_attached": "1",
        "socket_path": "/private/fake-tmux/default",
        "next_id": 1,
    }


class CommandError(Exception):
    """A tmux command failed; tmux prints the message and exits
    1."""


def split_command_list(argv):
    """Split argv into commands the way tmux reads separators.

    A lone ";" ends a command, as does a trailing ";" on an
    argument. A trailing "\\;" is a literal semicolon instead.
    """
    commands, current = [], []
    for argument in argv:
        if argument == ";":
            commands.append(current)
            current = []
        elif argument.endswith("\\;"):
            current.append(argument[:-2] + ";")
        elif argument.endswith(";"):
            current.append(argument[:-1])
            commands.append(current)
            current = []
        else:
            current.append(argument)
    commands.append(current)
    return [command for command in commands if command]


def parse_flags(arguments):
    """Return (flags, positionals) for one command's
    arguments."""
    flags, index = {}, 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--":
            return flags, arguments[index + 1:]
        if not argument.startswith("-") or argument == "-":
            break
        index = _read_flag_group(arguments, index, flags)
    return flags, arguments[index:]


def _read_flag_group(arguments, index, flags):
    letters = arguments[index][1:]
    for position, letter in enumerate(letters):
        if letter not in VALUE_FLAGS:
            flags[letter] = True
            continue
        rest = letters[position + 1:]
        if rest:
            flags[letter] = rest
            return index + 1
        flags[letter] = arguments[index + 1] if index + 1 < len(arguments) else ""
        return index + 2
    return index + 1


class FakeTmux:
    """An in-memory tmux server reached through `run(argv)`."""

    def __init__(self, state=None):
        self.state = state if state is not None else new_state()
        self.calls = []

    def run(self, argv):
        """Serve one tmux client call: (exit code, stdout,
        stderr)."""
        self.calls.append(list(argv))
        output = []
        for command in split_command_list(list(argv)):
            try:
                output.append(self._dispatch(command))
            except CommandError as error:
                return 1, "".join(output), f"{error}\n"
        return 0, "".join(output), ""

    def _dispatch(self, command):
        name, arguments = command[0], command[1:]
        handlers = {
            "display-message": self._display_message,
            "show-options": self._show_options,
            "set-option": self._set_option,
            "set-window-option": self._set_window_option,
            "rename-window": self._rename_window,
            "split-window": self._split_window,
            "kill-pane": self._kill_pane,
        }
        if name not in handlers:
            raise CommandError(f"unknown command: {name}")
        flags, positionals = parse_flags(arguments)
        return handlers[name](flags, positionals)

    def _pane(self, target):
        pane_id = target or FIRST_PANE
        if pane_id not in self.state["panes"]:
            raise CommandError(f"can't find pane: {pane_id}")
        return pane_id

    def _scope(self, flags):
        pane_id = self._pane(flags.get("t"))
        if flags.get("p"):
            return self.state["panes"][pane_id]["options"]
        return self.state["windows"][self.state["panes"][pane_id]["window"]]["options"]

    def format(self, pane_id, template):
        """Expand the #{...} variables tmux would for this
        pane."""
        pane = self.state["panes"][pane_id]
        window = self.state["windows"][pane["window"]]
        values = {
            "pane_id": pane_id,
            "pane_active": pane["active"],
            "window_id": pane["window"],
            "window_name": window["name"],
            "window_active": window["active"],
            "session_attached": self.state["session_attached"],
            "socket_path": self.state["socket_path"],
        }
        return FORMAT_VARIABLE.sub(lambda match: values.get(match.group(1), ""), template)

    def _display_message(self, flags, positionals):
        target = flags.get("t") or FIRST_PANE
        if target not in self.state["panes"]:
            return ""
        return self.format(target, positionals[0] if positionals else "") + "\n"

    def _show_options(self, flags, positionals):
        options = self._scope(flags)
        if not positionals:
            return "".join(f"{key} {options[key]}\n" for key in sorted(options))
        name = positionals[0]
        if name not in options:
            if flags.get("q"):
                return ""
            raise CommandError(f"invalid option: {name}")
        if flags.get("v"):
            return f"{options[name]}\n"
        return f"{name} {options[name]}\n"

    def _set_option(self, flags, positionals):
        options = self._scope(flags)
        name = positionals[0]
        if flags.get("u"):
            options.pop(name, None)
            return ""
        if flags.get("o") and name in options:
            raise CommandError(f"already set: {name}")
        options[name] = positionals[1] if len(positionals) > 1 else ""
        return ""

    def _set_window_option(self, flags, positionals):
        flags = {**flags, "w": True}
        flags.pop("p", None)
        return self._set_option(flags, positionals)

    def _rename_window(self, flags, positionals):
        pane_id = self._pane(flags.get("t"))
        self.state["windows"][self.state["panes"][pane_id]["window"]]["name"] = positionals[0]
        return ""

    def _split_window(self, flags, _positionals):
        new_id = self.split(self._pane(flags.get("t")))
        if flags.get("P"):
            return self.format(new_id, flags.get("F") or "#{pane_id}") + "\n"
        return ""

    def _kill_pane(self, flags, _positionals):
        self.kill_pane(self._pane(flags.get("t")))
        return ""

    def split(self, pane_id):
        """Add a pane to the window of `pane_id`; return its
        id."""
        new_id = f"%{self.state['next_id']}"
        self.state["next_id"] += 1
        window = self.state["panes"][pane_id]["window"]
        self.state["panes"][new_id] = {"window": window, "options": {}, "active": "0"}
        return new_id

    def kill_pane(self, pane_id):
        """Remove a pane, as when its process exits."""
        del self.state["panes"][pane_id]

    def break_pane(self, pane_id):
        """Move a pane into a new window of its own."""
        window_id = f"@{self.state['next_id']}"
        self.state["next_id"] += 1
        self.state["windows"][window_id] = {"name": "cat", "options": {}, "active": "0"}
        self.state["panes"][pane_id]["window"] = window_id

    def window_name(self, pane_id=FIRST_PANE):
        """The name of the window holding `pane_id`."""
        return self.state["windows"][self.state["panes"][pane_id]["window"]]["name"]

    def rename(self, name, pane_id=FIRST_PANE):
        """Rename the window by hand, as a user would."""
        self.run(["rename-window", "-t", pane_id, "--", name])

    def pane_option(self, name, pane_id=FIRST_PANE):
        """A pane option's value, or "" when it was never
        set."""
        return self.state["panes"][pane_id]["options"].get(name, "")

    def set_pane_option(self, name, value, pane_id=FIRST_PANE):
        self.state["panes"][pane_id]["options"][name] = value

    def unset_pane_option(self, name, pane_id=FIRST_PANE):
        self.state["panes"][pane_id]["options"].pop(name, None)

    def window_option(self, name, pane_id=FIRST_PANE):
        """A window option's value, or "" when it was never
        set."""
        window = self.state["panes"][pane_id]["window"]
        return self.state["windows"][window]["options"].get(name, "")

    def set_window_option(self, name, value, pane_id=FIRST_PANE):
        window = self.state["panes"][pane_id]["window"]
        self.state["windows"][window]["options"][name] = value

    def unset_window_option(self, name, pane_id=FIRST_PANE):
        window = self.state["panes"][pane_id]["window"]
        self.state["windows"][window]["options"].pop(name, None)

    def pane_options_listing(self, pane_id=FIRST_PANE):
        """What `show-options -p -t <pane>` prints."""
        return self.run(["show-options", "-p", "-t", pane_id])[1]


def install_stub(bin_dir, state_path, log_path):
    """Write a `tmux` executable into `bin_dir` that serves
    calls from the JSON state at `state_path`; return the env
    entries a child process needs to reach it."""
    scripts_tests = str(Path(__file__).resolve().parent)
    if scripts_tests not in sys.path:
        sys.path.insert(0, scripts_tests)
    from shell_stub import link_executable

    bin_dir.mkdir(parents=True, exist_ok=True)
    stub = bin_dir / "tmux"
    link_executable(stub, f'#!/bin/sh\nexec "{sys.executable}" "{Path(__file__).resolve()}" "$@"\n')
    return {"FAKE_TMUX_STATE": str(state_path), "FAKE_TMUX_LOG": str(log_path)}


def load(state_path):
    """A FakeTmux over the JSON state saved at `state_path`."""
    path = Path(state_path)
    return FakeTmux(json.loads(path.read_text()) if path.exists() else None)


def save(tmux, state_path):
    Path(state_path).write_text(json.dumps(tmux.state))


def read_log(log_path):
    """Every argv the stub served, oldest first."""
    path = Path(log_path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def _serve_one_call():
    state_path = os.environ["FAKE_TMUX_STATE"]
    with open(os.environ["FAKE_TMUX_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(sys.argv[1:]) + "\n")
    tmux = load(state_path)
    code, out, err = tmux.run(sys.argv[1:])
    save(tmux, state_path)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


if __name__ == "__main__":
    sys.exit(_serve_one_call())
