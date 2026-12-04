from collections import namedtuple

AtomicWrite = namedtuple("AtomicWrite", ["target", "stdin_files", "has_typed_stdin"])
CopyArguments = namedtuple("CopyArguments", ["operands", "flag_arguments", "target_directory", "is_recursive"])


def atomic_write(arguments):
    return AtomicWrite(None, [], False)


def copy_arguments(exe, arguments):
    return CopyArguments([], [], None, False)


def landed_path(destination, source, lands_inside):
    return ""
