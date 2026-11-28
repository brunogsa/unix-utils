"""The batch window of /improve-from-user.

read_window lists the learnings the batch run may propose: those
no run has decided yet. A learning captured before the window
opens is reported apart and stays queued, since it carries no
outcome. It only reads the learning store.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import learning_dedupe
import learning_sources


def captured_before(learning, cutoff):
    """True when the learning names a capture time earlier than
    cutoff; a learning with no capture time never is."""
    captured_at = learning.get("captured_at")
    if not captured_at:
        return False
    return datetime.fromisoformat(captured_at) < cutoff


def read_window(folder, *, pr=None, weeks=None, now=None):
    """{"queued": the undecided learnings inside the window,
    "outside_window": the undecided ones captured before it,
    "complete": True when the store was read whole}. A missing
    store is complete False with a "failure" text, never an
    empty window.

    With no weeks, the window holds every learning. A learning
    that carries an outcome was decided by an earlier run and is
    in neither list."""
    now = now or datetime.now(timezone.utc)
    if not Path(folder).is_dir():
        return {"queued": [], "outside_window": [], "complete": False,
                "failure": f"learning store {folder} is missing"}
    learnings = learning_sources.list_learnings(folder, pr=pr)
    merged = learning_dedupe.merge_learnings(learnings)
    undecided = [each for each in merged["queued"]
                 if not each.get("outcome")]
    if weeks is None:
        return {"queued": undecided, "outside_window": [],
                "complete": True}
    cutoff = now - timedelta(weeks=weeks)
    outside = [each for each in undecided if captured_before(each, cutoff)]
    inside = [each for each in undecided if each not in outside]
    return {"queued": inside, "outside_window": outside,
            "complete": True}
