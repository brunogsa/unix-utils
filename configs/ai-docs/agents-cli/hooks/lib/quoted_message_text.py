import re

# The shell expands nothing inside single quotes, so a quoted
# -m value holding a backtick, #, $, a glob or && stages
# nothing.
#
# Any $(, backtick or $' that could make such a span non-literal
# sits outside it, so the masked text still shows it.
MESSAGE_OPTION_BEFORE = re.compile(r"(?:^|[ \t])(?:-m[ \t]+|--message[ \t]+|--message=)\Z")
MESSAGE_PLACEHOLDER = "'message'"
WORD_END = ("", " ", "\t")


def is_message_value(*, command: str, start: int, end: int) -> bool:
    is_single_quoted = command[start] == "'"
    follows_message_option = MESSAGE_OPTION_BEFORE.search(command[:start]) is not None
    return is_single_quoted and follows_message_option and command[end + 1 : end + 2] in WORD_END


def get_command_with_masked_messages(command: str) -> str:
    """Return `command` with each single-quoted `-m`/`--message`
    value replaced by `'message'`, or `command` unchanged when
    it holds a backslash or an unclosed quote."""
    if "\\" in command:
        return command
    pieces = []
    index = 0
    while index < len(command):
        if command[index] not in "'\"":
            pieces.append(command[index])
            index += 1
            continue
        end = command.find(command[index], index + 1)
        if end == -1:
            return command
        is_message = is_message_value(command=command, start=index, end=end)
        pieces.append(MESSAGE_PLACEHOLDER if is_message else command[index : end + 1])
        index = end + 1
    return "".join(pieces)
