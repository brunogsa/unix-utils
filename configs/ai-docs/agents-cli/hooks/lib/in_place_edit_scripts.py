import collections
import re

# `@` is here for perl, which interpolates arrays.
PATTERN_METACHARACTERS = set("^$.*+?()[]{}|@")

# The escapes every sed dialect and perl read as the literal
# character. Others, such as `\(` in a basic sed regex or `\d`,
# mean regex syntax in at least one of them.
LITERAL_PATTERN_ESCAPES = set(".*[]^$\\/@")

SED_REPLACEMENT_SPECIALS = set("&")
PERL_REPLACEMENT_SPECIALS = set("$@")

# BSD sed reads the token after a cluster ending in a bare `i`
# (`sed -i '' ...`, `sed -Ei .bak ...`) as the backup suffix.
BACKUP_SUFFIX_TOKEN = re.compile(r"^(?:|[.~][^/]*)$")

SED_SCRIPT_OPTIONS = ("-e", "--expression")
SED_EXPRESSION_PREFIX = "--expression="
SED_SCRIPT_HIDING_LONG_OPTIONS = ("--file", "--quiet", "--silent")
SED_FILE_PREFIX = "--file="

# `-n` keeps only the printed lines, and `-e` or `-f` fused into
# a cluster hides the script.
SED_SCRIPT_HIDING_SWITCHES = set("nef")

# perl switches that take the rest of their cluster as an
# argument, so no later letter in it is a switch.
PERL_SWITCHES_TAKING_REST = set("MmIFCdDxV")
PERL_SCRIPT_SWITCHES = "eE"
PERL_IN_PLACE_SWITCH = "i"
PERL_PRINTING_SWITCH = "p"

PerlSwitchCluster = collections.namedtuple("PerlSwitchCluster", "script prints_each_line takes_next_token")


def get_index_after_sed_switch_cluster(token, arguments, index):
    if set(token[1:].split("i", 1)[0]) & SED_SCRIPT_HIDING_SWITCHES:
        return None
    has_backup_suffix = token.endswith("i") and index < len(arguments) and BACKUP_SUFFIX_TOKEN.match(arguments[index])
    return index + 1 if has_backup_suffix else index


def get_index_after_sed_option(arguments, index, scripts):
    token = arguments[index]
    index += 1
    if token in SED_SCRIPT_OPTIONS:
        if index >= len(arguments):
            return None
        scripts.append(arguments[index])
        return index + 1
    if token.startswith(SED_EXPRESSION_PREFIX):
        scripts.append(token[len(SED_EXPRESSION_PREFIX):])
        return index
    if token.startswith("--"):
        is_script_hidden = token in SED_SCRIPT_HIDING_LONG_OPTIONS or token.startswith(SED_FILE_PREFIX)
        return None if is_script_hidden else index
    return get_index_after_sed_switch_cluster(token, arguments, index)


def get_sed_scripts(arguments):
    scripts = []
    positionals = []
    index = 0
    while index < len(arguments):
        token = arguments[index]
        if token == "-" or not token.startswith("-"):
            positionals.append(token)
            index += 1
            continue
        index = get_index_after_sed_option(arguments, index, scripts)
        if index is None:
            return None
    if not scripts and positionals:
        scripts.append(positionals[0])
    return scripts or None


def read_perl_switch_cluster(switches):
    prints_each_line = False
    for position, switch in enumerate(switches):
        if switch in PERL_SCRIPT_SWITCHES:
            code = switches[position + 1:]
            return PerlSwitchCluster(code or None, prints_each_line, not code)
        if switch == PERL_IN_PLACE_SWITCH or switch in PERL_SWITCHES_TAKING_REST:
            break
        prints_each_line = prints_each_line or switch == PERL_PRINTING_SWITCH
    return PerlSwitchCluster(None, prints_each_line, False)


def get_perl_scripts(arguments):
    scripts = []
    prints_each_line = False
    index = 0
    while index < len(arguments):
        token = arguments[index]
        index += 1
        if token in ("--", "-") or not token.startswith("-"):
            break
        cluster = read_perl_switch_cluster(token[1:])
        prints_each_line = prints_each_line or cluster.prints_each_line
        if cluster.takes_next_token:
            if index >= len(arguments):
                return None
            scripts.append(arguments[index])
            index += 1
        elif cluster.script is not None:
            scripts.append(cluster.script)
    return scripts if scripts and prints_each_line else None


def split_substitution(script):
    if len(script) < 2 or script[0] != "s":
        return None
    delimiter = script[1]
    if delimiter.isalnum() or delimiter in "\\\n ":
        return None
    parts = []
    current = ""
    index = 2
    while index < len(script) and len(parts) < 2:
        character = script[index]
        if character == "\\" and index + 1 < len(script):
            current += script[index:index + 2]
            index += 2
            continue
        if character == delimiter:
            parts.append(current)
            current = ""
        else:
            current += character
        index += 1
    if len(parts) < 2:
        return None
    return (delimiter, parts[0], parts[1], script[index:])


def is_literal_text(text, delimiter, specials, literal_escapes):
    index = 0
    while index < len(text):
        character = text[index]
        if character == "\\":
            escaped = text[index + 1:index + 2]
            if escaped != delimiter and escaped not in literal_escapes:
                return False
            index += 2
            continue
        if character in specials:
            return False
        index += 1
    return True


def get_single_script(exe, arguments):
    scripts = get_perl_scripts(arguments) if exe == "perl" else get_sed_scripts(arguments)
    if not scripts or len(scripts) != 1:
        return None
    script = scripts[0].strip()
    if exe == "perl" and script.endswith(";"):
        script = script[:-1].rstrip()
    return script


def is_plain_replace_all(exe, arguments):
    script = get_single_script(exe, arguments)
    substitution = None if script is None else split_substitution(script)
    if substitution is None:
        return False
    delimiter, pattern, replacement, flags = substitution
    if flags != "g" or not pattern:
        return False
    replacement_specials = PERL_REPLACEMENT_SPECIALS if exe == "perl" else SED_REPLACEMENT_SPECIALS
    is_literal_pattern = is_literal_text(pattern, delimiter, PATTERN_METACHARACTERS, LITERAL_PATTERN_ESCAPES)
    return is_literal_pattern and is_literal_text(replacement, delimiter, replacement_specials,
                                                  replacement_specials | {"\\"})
