import json
import os
import re
import sys
from collections import deque

from lib.shell_commands import call_nodes, get_statements, literal, raw_word
from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, DECISION_DENY, read_hook_call


PROFILE = "AWS_PROFILE"
ENV_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
DENIAL_REASON = "Terraform apply is blocked when AWS_PROFILE contains 'prod' (case-insensitive)."


def is_production(profile):
    return "prod" in profile.casefold()


def assigned_profile(assignments, production, source):
    for assignment in assignments or []:
        if (assignment.get("Name") or {}).get("Value") != PROFILE or assignment.get("Naked"):
            continue
        word = assignment.get("Value")
        value = literal(word, source) if word else ""
        if value is not None:
            production = is_production(value)
    return production


def env_options_profile(args, production):
    while args:
        value, _ = args[0]
        if value == "--":
            args.popleft()
            break
        if value in ("-i", "--ignore-environment", "-"):
            production = False
        elif value in ("-u", "--unset") and len(args) > 1:
            args.popleft()
            production = production and args[0][0] != PROFILE
        elif value and value.startswith(("--unset=", "-u")) and value != "-u":
            name = value.removeprefix("--unset=").removeprefix("-u")
            production = production and name != PROFILE
        else:
            break
        args.popleft()
    return production


def env_profile(args, production):
    production = env_options_profile(args, production)
    while args and ENV_ASSIGNMENT.match(args[0][0] or args[0][1]):
        value, _ = args.popleft()
        if value is not None and value.startswith(f"{PROFILE}="):
            production = is_production(value.partition("=")[2])
    return production


def blocks_apply(words, production, source):
    args = deque((literal(word, source), raw_word(word, source)) for word in words)
    while args:
        name, _ = args.popleft()
        executable = os.path.basename(name or "")
        if executable == "terraform":
            is_apply = terraform_applies(args)
            return production and is_apply
        if executable == "env":
            production = env_profile(args, production)
            continue
        if executable not in {"command", "exec"}:
            return False
        skip_launcher_options(args, executable)
    return False


def skip_launcher_options(args, executable):
    if executable == "command" and args and args[0][0] == "-p":
        args.popleft()
    if args and args[0][0] == "--":
        args.popleft()


def terraform_applies(args):
    while args and (args[0][0] or args[0][1]).startswith("-chdir="):
        args.popleft()
    return bool(args) and args[0][0] == "apply"


def inspect_call(call, production, source):
    words = call.get("Args") or []
    assigned = assigned_profile(call.get("Assigns"), production, source)
    if not words:
        return False, assigned
    if literal(words[0], source) == "unset":
        names = [literal(word, source) for word in words[1:]]
        if PROFILE in names and "-f" not in names:
            return False, False
    return blocks_apply(words, assigned, source), production


def inspect_statement(statement, production, source):
    command = statement.get("Cmd") or {}
    blocked, resulting_profile = inspect_command(command, production, source)
    return blocked, production if statement.get("Background") else resulting_profile


def inspect_sequence(statements, production, source):
    for statement in statements or []:
        blocked, production = inspect_statement(statement, production, source)
        if blocked:
            return True, production
    return False, production


def inspect_command(command, production, source):
    kind = command.get("Type")
    if kind == "BinaryCmd":
        return inspect_binary(command, production, source)
    if kind in {"Block", "Subshell"}:
        blocked, profile = inspect_sequence(command.get("Stmts"), production, source)
        return blocked, profile if kind == "Block" else production
    if kind == "DeclClause" and command["Variant"]["Value"] == "export":
        return False, assigned_profile(command.get("Args"), production, source)
    if kind == "CallExpr":
        blocked, profile = inspect_call(command, production, source)
        if blocked:
            return True, profile
    else:
        profile = production
    blocked = any(
        inspect_call(call, production, source)[0]
        for call in call_nodes(command)
        if call is not command
    )
    return blocked, profile


def inspect_binary(command, production, source):
    blocked, left_profile = inspect_statement(command["X"], production, source)
    if blocked:
        return True, production
    if command["Op"] in {"&&", "||"}:
        blocked, right_profile = inspect_statement(command["Y"], left_profile, source)
        return blocked, left_profile or right_profile
    blocked, _ = inspect_statement(command["Y"], production, source)
    return blocked, production


def main():
    call = read_hook_call(sys.stdin)
    command = (call.payload.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command:
        return 0
    production = is_production(os.environ.get(PROFILE, ""))
    statements = get_statements(command)
    if statements is None:
        possible_apply = re.search(r"\bterraform\b", command) and re.search(r"\bapply\b", command)
        if possible_apply and (production or PROFILE in command):
            print("Could not inspect Terraform apply and AWS_PROFILE. Check shell syntax and shfmt.", file=sys.stderr)
            return BLOCKING_EXIT_CODE
        return 0
    blocked, _ = inspect_sequence(statements, production, command.encode())
    if blocked:
        print(json.dumps(call.answer(DECISION_DENY, DENIAL_REASON)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
