import json
import os
import re
import sys
from collections import deque
from pathlib import Path

from lib.shell_commands import call_nodes, get_statements, literal
from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, DECISION_DENY, read_hook_call


STRICT_SETTINGS_PATH = "~/unix-utils/configs/ai-docs/agents-cli/sandbox/headless-strict.settings.json"
REMEDY = (
    "A headless agent run needs the strict OS sandbox, because a hook sees only this command's text "
    "and never the commands the agent itself starts. Launch `claude -p` with "
    f"`--settings {STRICT_SETTINGS_PATH}` and no permission bypass flag, or `codex exec` "
    "without danger-full-access or the bypass flag."
)

ENV_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
PLAIN_WRAPPERS = {"nohup", "command", "exec", "time"}
TIMEOUT_VALUE_OPTIONS = {"-s", "--signal", "-k", "--kill-after"}
ENV_VALUE_OPTIONS = {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}

HEADLESS_FLAGS = {"-p", "--print"}
CLAUDE_BYPASS_FLAGS = {"--dangerously-skip-permissions", "--allow-dangerously-skip-permissions"}
BYPASS_MODE = "bypassPermissions"
SETTINGS_OPTION = "--settings"
PERMISSION_MODE_OPTION = "--permission-mode"

CODEX_HEADLESS_SUBCOMMANDS = {"exec", "e"}
CODEX_BYPASS_FLAGS = {"--dangerously-bypass-approvals-and-sandbox", "--yolo"}
CODEX_SANDBOX_OPTIONS = {"-s", "--sandbox"}
CODEX_CONFIG_OPTIONS = {"-c", "--config"}
CODEX_VALUE_OPTIONS = CODEX_SANDBOX_OPTIONS | CODEX_CONFIG_OPTIONS | {
    "-m", "--model", "-p", "--profile", "-a", "--ask-for-approval", "-C", "--cd", "-i", "--image",
}
FULL_ACCESS = "danger-full-access"
SANDBOX_MODE_KEY = "sandbox_mode"


def skip_env_options(args):
    while args and (args[0] or "").startswith("-"):
        option = args.popleft()
        if option == "--":
            break
        if option in ENV_VALUE_OPTIONS and args:
            args.popleft()
    while args and ENV_ASSIGNMENT.match(args[0] or ""):
        args.popleft()


def skip_timeout_options(args):
    while args and (args[0] or "").startswith("-"):
        option = args.popleft()
        if option == "--":
            break
        if option in TIMEOUT_VALUE_OPTIONS and args:
            args.popleft()
    if args:
        args.popleft()


def skip_nice_options(args):
    while args and (args[0] or "").startswith("-"):
        option = args.popleft()
        if option in ("-n", "--adjustment") and args:
            args.popleft()


WRAPPER_SKIPPERS = {"env": skip_env_options, "timeout": skip_timeout_options, "nice": skip_nice_options}


def launched_program(words):
    args = deque(words)
    while args:
        name = args.popleft()
        executable = os.path.basename(name or "")
        if executable in WRAPPER_SKIPPERS:
            WRAPPER_SKIPPERS[executable](args)
        elif executable not in PLAIN_WRAPPERS:
            return (executable or None), list(args)
        elif args and args[0] in ("-p", "--"):
            args.popleft()
    return None, []


def option_values(args, option):
    values = []
    for index, arg in enumerate(args):
        if arg == option:
            values.append(args[index + 1] if index + 1 < len(args) else None)
        elif arg is not None and arg.startswith(f"{option}="):
            values.append(arg.partition("=")[2])
    return values


def read_settings(value, cwd):
    if value is None:
        return None
    try:
        if value.lstrip().startswith("{"):
            return json.loads(value)
        path = Path(value).expanduser()
        return json.loads((Path(cwd) / path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def settings_problem(settings, command_mode):
    if not isinstance(settings, dict):
        return "The --settings value is missing, unreadable or not a JSON object."
    sandbox = settings.get("sandbox")
    sandbox = sandbox if isinstance(sandbox, dict) else {}
    is_strict_sandbox = (
        sandbox.get("enabled") is True
        and sandbox.get("allowUnsandboxedCommands") is False
        and sandbox.get("failIfUnavailable") is True
    )
    if not is_strict_sandbox:
        return (
            "The --settings must set sandbox.enabled true, sandbox.allowUnsandboxedCommands false "
            "and sandbox.failIfUnavailable true."
        )
    if command_mode is not None:
        return None
    permissions = settings.get("permissions")
    default_mode = permissions.get("defaultMode") if isinstance(permissions, dict) else None
    if not isinstance(default_mode, str) or default_mode == BYPASS_MODE:
        return (
            "The --settings must set a permissions.defaultMode other than bypassPermissions, "
            "since the global settings default to bypassPermissions."
        )
    return None


def claude_problem(args, cwd):
    if not HEADLESS_FLAGS.intersection(args):
        return None
    modes = option_values(args, PERMISSION_MODE_OPTION)
    if CLAUDE_BYPASS_FLAGS.intersection(args) or BYPASS_MODE in modes:
        return "This headless claude launch bypasses permission checks."
    settings_values = option_values(args, SETTINGS_OPTION)
    if not settings_values:
        return "This headless claude launch has no --settings, so it inherits the global bypassPermissions default."
    command_mode = modes[-1] if modes else None
    return settings_problem(read_settings(settings_values[-1], cwd), command_mode)


def codex_subcommand(args):
    pending = iter(args)
    for arg in pending:
        if arg in CODEX_VALUE_OPTIONS:
            next(pending, None)
        elif arg is None or not arg.startswith("-"):
            return arg
    return None


def is_full_access_config(value):
    key, _, setting = (value or "").partition("=")
    return key.strip() == SANDBOX_MODE_KEY and setting.strip().strip("\"'") == FULL_ACCESS


def codex_problem(args):
    if codex_subcommand(args) not in CODEX_HEADLESS_SUBCOMMANDS:
        return None
    sandbox_values = [value for option in CODEX_SANDBOX_OPTIONS for value in option_values(args, option)]
    config_values = [value for option in CODEX_CONFIG_OPTIONS for value in option_values(args, option)]
    drops_sandbox = (
        CODEX_BYPASS_FLAGS.intersection(args)
        or FULL_ACCESS in sandbox_values
        or any(is_full_access_config(value) for value in config_values)
    )
    return "This headless codex exec run drops the sandbox." if drops_sandbox else None


def launch_problem(call, source, cwd):
    words = [literal(word, source) for word in call.get("Args") or []]
    program, args = launched_program(words)
    if program == "claude":
        return claude_problem(args, cwd)
    if program == "codex":
        return codex_problem(args)
    return None


def main():
    call = read_hook_call(sys.stdin)
    command = (call.payload.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command:
        return 0
    statements = get_statements(command)
    if statements is None:
        if re.search(r"\b(claude|codex)\b", command):
            print("Could not inspect a possible headless agent launch. Check shell syntax and shfmt.", file=sys.stderr)
            return BLOCKING_EXIT_CODE
        return 0
    cwd = call.payload.get("cwd") or os.getcwd()
    source = command.encode()
    for node in call_nodes(statements):
        problem = launch_problem(node, source, cwd)
        if problem:
            print(json.dumps(call.answer(DECISION_DENY, f"{problem} {REMEDY}")))
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
