from collections.abc import Mapping
from typing import NamedTuple

from .history import History


class Decision(NamedTuple):
    round: int
    result: str
    open_ids: tuple[str, ...]
    closed_ids: tuple[str, ...]
    stalls: Mapping[str, int]
    recurrences: Mapping[str, int]
    actions: Mapping[str, str]
    reasons: tuple[str, ...]
    pending_checks: tuple[str, ...]
    pending_work: tuple[str, ...]
    can_review: bool


def decide(history: History) -> Decision:
    return Decision(0, "", (), (), {}, {}, {}, (), (), (), False)
