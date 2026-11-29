#!/usr/bin/env python3
# claude_project_folders.py - Name a folder's Claude Code
# project directory under ~/.claude/projects.
#
# Usage:
#   import claude_project_folders
#   claude_project_folders.project_folder_name(path)
#
# stdin: none
# stdout: none; project_folder_name returns the name
# exit: not a CLI

import re

# Claude Code 2.1.332 builds the name with
# path.replace(/[^a-zA-Z0-9]/g, "-"): ASCII letters and
# digits only, so "_", " " and "ã" all become "-".
NON_ASCII_ALPHANUMERIC = re.compile(r"[^A-Za-z0-9]")


def project_folder_name(path):
    """The name Claude Code gives path's project directory."""
    return NON_ASCII_ALPHANUMERIC.sub("-", str(path))
