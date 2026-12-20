import os
import re
import shlex

REDIRECT_TOKEN = re.compile(r"^(?:[0-9]*|&)(>>?)(.*)$")

ENVIRONMENT_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

WRAPPERS = ("sudo", "command", "env", "nice", "nohup", "time", "xargs")

# perl's slurp switch puts digits in the cluster: `-0pi`,
# `-0777pi`.
IN_PLACE_SWITCH_CLUSTER = re.compile(r"^-[A-Za-z0-9]*i")


def executable_index(tokens):
    index = 0
    while index < len(tokens) and ENVIRONMENT_ASSIGNMENT.match(tokens[index]):
        index += 1
    while index < len(tokens) and tokens[index] in WRAPPERS:
        index += 1
    return index


def parse_segment(segment):
    try:
        tokens = shlex.split(segment.strip(), comments=True)
    except ValueError:
        return (None, [])
    if not tokens:
        return (None, [])
    index = executable_index(tokens)
    if index >= len(tokens):
        return (None, tokens)
    return (os.path.basename(tokens[index]), tokens)


def get_redirect_at(tokens, index):
    match = REDIRECT_TOKEN.match(tokens[index])
    if not match:
        return None
    attached = match.group(2)
    if attached:
        # `2>&1` and `>&2` duplicate a file descriptor and
        # open no file.
        return (None if attached.startswith("&") else attached, index + 1)
    following = tokens[index + 1] if index + 1 < len(tokens) else "&"
    return (None if following.startswith("&") else following, index + 2)


def redirect_targets(tokens):
    targets = []
    index = 0
    while index < len(tokens):
        redirect = get_redirect_at(tokens, index)
        if redirect is None:
            index += 1
            continue
        target, index = redirect
        if target is not None:
            targets.append(target)
    return targets


def without_redirects(tokens):
    kept = []
    index = 0
    while index < len(tokens):
        match = REDIRECT_TOKEN.match(tokens[index])
        if match:
            index += 1 if match.group(2) else 2
            continue
        kept.append(tokens[index])
        index += 1
    return kept


def positional_arguments(tokens):
    return [token for token in without_redirects(tokens) if not token.startswith("-") or token == "-"]


def arguments_after(exe, tokens):
    if exe in tokens:
        return tokens[tokens.index(exe) + 1:]
    return tokens


def tokens_after_executable(exe, tokens):
    index = next(index for index, token in enumerate(tokens) if os.path.basename(token) == exe)
    return tokens[index + 1:]


def has_in_place_flag(tokens):
    return any(token.startswith("--in-place") or IN_PLACE_SWITCH_CLUSTER.match(token) for token in tokens)
