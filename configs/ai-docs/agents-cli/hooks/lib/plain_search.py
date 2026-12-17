"""The search commands that run no program, so a git word in
their arguments is only the text they look for.

The git guard and the tdd-green-coder evidence hook share this one
rule, so a search one of them lets through is never denied by
the other for a different reason.
"""

import os
import re

# rg reads a config file only when RIPGREP_CONFIG_PATH names
# one, and that file can add a program option, so rg is a
# plain search only while the variable is unset.
RG_CONFIG_VARIABLE = "RIPGREP_CONFIG_PATH"
RG_COMMANDS = frozenset() if RG_CONFIG_VARIABLE in os.environ else frozenset({"rg"})
PLAIN_SEARCH_COMMANDS = frozenset({"grep", "egrep", "fgrep"}) | RG_COMMANDS

# rg runs the program these options name: --pre on every file
# it searches, --hostname-bin to read the host name.
RG_PROGRAM_OPTION = re.compile(r"--(?:pre|hostname-bin)(?![\w-])")


def is_plain_search(words: list[str]) -> bool:
    """True when one command's words run a search command by its
    bare name with no option that makes rg run a program.

    A path such as ./grep can name any script, so only the bare
    name counts."""
    if not words or words[0] not in PLAIN_SEARCH_COMMANDS:
        return False
    return not any(RG_PROGRAM_OPTION.match(word) for word in words)
