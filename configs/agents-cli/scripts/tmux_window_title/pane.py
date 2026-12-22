"""The tmux reads and writes tmux-window-title makes for the
pane it runs in, over an injected `run_tmux(arguments)` client
that returns `(exit code, stdout, stderr)`."""

ROOT_OPTION = "@claude_root_title"
LAST_OPTION = "@claude_last_title"
FIRST_TITLE_OPTION = "@claude_first_title_used"
PREV_NAME_OPTION = "@claude_prev_window_name"
PREV_AUTO_RENAME_OPTION = "@claude_prev_auto_rename"
OWNER_OPTION = "@claude_title_owner"
SESSION_OPTION = "@agent_title_session"


class TmuxFailed(Exception):
    """A tmux call whose failure ends the run with tmux's own
    exit code and stderr."""

    def __init__(self, code, stderr):
        super().__init__(stderr)
        self.code = code
        self.stderr = stderr


class Pane:
    """The pane named by TMUX_PANE, which this run titles."""

    def __init__(self, run_tmux, pane_id):
        self._run_tmux = run_tmux
        self.pane_id = pane_id

    def _required(self, arguments):
        code, out, err = self._run_tmux(arguments)
        if code != 0:
            raise TmuxFailed(code, err)
        return out.rstrip("\n")

    def _attempted(self, arguments):
        """Run a call whose failure is expected, such as reading
        an unset option; return whether it succeeded and its
        stdout."""
        code, out, _err = self._run_tmux(arguments)
        return code == 0, out.rstrip("\n")

    def current_title(self):
        return self._required(["display-message", "-t", self.pane_id, "-p", "#{window_name}"])

    def window_id(self):
        return self._required(["display-message", "-t", self.pane_id, "-p", "#{window_id}"])

    def window_id_of(self, pane_id):
        """The window holding `pane_id`, or "" when it is
        gone."""
        return self._attempted(["display-message", "-t", pane_id, "-p", "#{window_id}"])[1]

    def has_option(self, name):
        return self._attempted(["show-options", "-p", "-t", self.pane_id, "-v", name])[0]

    def option(self, name):
        """The pane option's value, or "" when it is unset."""
        return self._attempted(["show-options", "-p", "-t", self.pane_id, "-v", name])[1]

    def set_option(self, name, value):
        self._required(["set-option", "-p", "-t", self.pane_id, "--", name, value])

    def unset_option(self, name):
        self._attempted(["set-option", "-p", "-u", "-t", self.pane_id, name])

    def window_option(self, name):
        return self._attempted(["show-options", "-w", "-t", self.pane_id, "-v", name])[1]

    def set_window_option_if_unset(self, name, value):
        """Set the window option only when it has no value yet,
        atomically inside the tmux server; return whether it was
        set."""
        return self._attempted(["set-option", "-w", "-o", "-t", self.pane_id, name, value])[0]

    def unset_window_option(self, name):
        self._attempted(["set-option", "-w", "-u", "-t", self.pane_id, name])

    def capture_prev_name(self):
        """Record the pre-Claude window name, first set wins."""
        if not self.has_option(PREV_NAME_OPTION):
            self.set_option(PREV_NAME_OPTION, self.current_title())

    def apply_title(self, title):
        """Rename the window and record the name written, in one
        tmux command list so neither lands without the other.

        tmux reads an argument ending in ";" as a command
        separator, so a trailing ";" is escaped to stay in the
        name."""
        self._required(["set-window-option", "-t", self.pane_id, "automatic-rename", "off"])
        if title.endswith(";"):
            title = title[:-1] + "\\;"
        self._required([
            "rename-window", "-t", self.pane_id, "--", title, ";",
            "set-option", "-p", "-t", self.pane_id, "--", LAST_OPTION, title,
        ])
