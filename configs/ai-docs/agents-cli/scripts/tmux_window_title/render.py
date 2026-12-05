"""Builds the window name from a label, a counter and a root,
inside the 16-char root room and the 16-char tail room."""

import re

from .counter import ROOT_SEPARATOR

MAX_LEN_PLAIN = 16
TAIL_ROOM = 16
MIN_LABEL_ROOM = 2
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f]")
SPACE_RUN = re.compile(r" +")
HYPHEN_RUN = re.compile(r"-+")
LEADING_HYPHENS_AND_DOTS = re.compile(r"^[-.]+")
TRAILING_HYPHENS = re.compile(r"-+\Z")


def truncate_segment(text, max_length):
    """`text` cut to `max_length`, dropping one hyphen the cut
    leaves dangling at the end."""
    if len(text) <= max_length:
        return text
    return text[:max_length].removesuffix("-")


def render_title(base, counter, root=""):
    """The window name for `base`, with "[counter]" appended and
    "<root>/" in front once a root differs from the base.

    The counter always renders whole. A counter wider than the
    tail room takes room from the root too, and a label with
    under 2 chars of room is dropped rather than shown as
    "/"."""
    if not counter:
        return truncate_segment(base, MAX_LEN_PLAIN)
    suffix = f"[{counter}]"
    head_room = max(0, MAX_LEN_PLAIN - max(0, len(suffix) - TAIL_ROOM))
    if not root or base == root:
        return truncate_segment(base, head_room) + suffix
    label_room = max(0, TAIL_ROOM - len(suffix))
    focus = truncate_segment(ROOT_SEPARATOR + base, label_room) if label_room >= MIN_LABEL_ROOM else ""
    return truncate_segment(root, head_room) + focus + suffix


def adopt_root_name(name):
    """A hand-set window name as a root: "/" folded to "-" so it
    cannot split into root and label, cut to the root room."""
    return truncate_segment(name.replace(ROOT_SEPARATOR, "-"), MAX_LEN_PLAIN)


def sanitize_title(raw):
    """The title Claude passed, as one hyphenated word with no
    control characters and no leading dot, which only the user
    may write."""
    text = CONTROL_CHARACTERS.sub("", raw).replace(ROOT_SEPARATOR, "-")
    text = HYPHEN_RUN.sub("-", SPACE_RUN.sub("-", text))
    return TRAILING_HYPHENS.sub("", LEADING_HYPHENS_AND_DOTS.sub("", text))
