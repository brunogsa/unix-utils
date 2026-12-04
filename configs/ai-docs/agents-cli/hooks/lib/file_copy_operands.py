import collections
import os
import re

STDIN_REDIRECT = re.compile(r"^0?<(<{0,2})(.*)$")

FLAGS_TAKING_THE_NEXT_TOKEN_ON_BSD_AND_GNU = {
    "cp": ("-S",),
    "mv": ("-S",),
    "install": ("-m", "-o", "-g"),
}

TARGET_DIRECTORY_OPTIONS = ("-t", "--target-directory")
TARGET_DIRECTORY_PREFIX = "--target-directory="
SHORT_TARGET_DIRECTORY_PREFIX = "-t"
END_OF_OPTIONS = "--"
STDIN_OPERAND = "-"

RECURSIVE_COPY_LONG_OPTIONS = ("--recursive", "--archive")
RECURSIVE_COPY_SWITCH_CLUSTER = re.compile(r"-[A-Za-z]*[rRa][A-Za-z]*")
RECURSIVE_COPIER = "cp"

AtomicWrite = collections.namedtuple("AtomicWrite", "target stdin_files has_typed_stdin")

CopyArguments = collections.namedtuple("CopyArguments", "operands flag_arguments target_directory is_recursive")


def is_operand(token):
    return token == STDIN_OPERAND or not token.startswith("-")


def atomic_write(arguments):
    operands = []
    stdin_files = []
    has_typed_stdin = False
    index = 0
    while index < len(arguments):
        token = arguments[index]
        index += 1
        match = STDIN_REDIRECT.match(token)
        if not match:
            if is_operand(token):
                operands.append(token)
            continue
        operand = match.group(2)
        if not operand and index < len(arguments):
            operand = arguments[index]
            index += 1
        if match.group(1):
            has_typed_stdin = True
        else:
            stdin_files.append(operand)
    return AtomicWrite(operands[0] if operands else None, stdin_files, has_typed_stdin)


def is_recursive_copy_flag(exe, token):
    if exe != RECURSIVE_COPIER:
        return False
    return token in RECURSIVE_COPY_LONG_OPTIONS or RECURSIVE_COPY_SWITCH_CLUSTER.fullmatch(token) is not None


def get_attached_target_directory(token):
    if token.startswith(TARGET_DIRECTORY_PREFIX):
        return token[len(TARGET_DIRECTORY_PREFIX):]
    if token.startswith(SHORT_TARGET_DIRECTORY_PREFIX) and token not in TARGET_DIRECTORY_OPTIONS:
        return token[len(SHORT_TARGET_DIRECTORY_PREFIX):]
    return None


def get_next_token(arguments, index):
    return arguments[index] if index < len(arguments) else None


def copy_arguments(exe, arguments):
    operands = []
    flag_arguments = []
    target_directory = None
    is_recursive = False
    is_past_options = False
    index = 0
    while index < len(arguments):
        token = arguments[index]
        index += 1
        attached_directory = get_attached_target_directory(token)
        if is_past_options or is_operand(token):
            operands.append(token)
        elif token == END_OF_OPTIONS:
            is_past_options = True
        elif token in TARGET_DIRECTORY_OPTIONS or token in FLAGS_TAKING_THE_NEXT_TOKEN_ON_BSD_AND_GNU[exe]:
            next_token = get_next_token(arguments, index)
            index += 1
            if token in TARGET_DIRECTORY_OPTIONS:
                target_directory = next_token
            elif next_token is not None:
                flag_arguments.append(next_token)
        elif attached_directory is not None:
            target_directory = attached_directory
        else:
            is_recursive = is_recursive or is_recursive_copy_flag(exe, token)
    return CopyArguments(operands, flag_arguments, target_directory, is_recursive)


def landed_path(destination, source, lands_inside):
    if lands_inside:
        return os.path.join(destination, os.path.basename(source.rstrip("/")))
    return destination
