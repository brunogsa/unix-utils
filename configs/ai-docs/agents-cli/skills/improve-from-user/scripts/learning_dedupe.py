"""One learning per defect, whichever records reported it.

merge_learnings takes the learnings learning_sources lists and
keeps the latest of each group sharing a proof key. It only
reports what the developer must approve; it never writes to
the learning store.
"""

import learning_sources

ONE_OFF_OUTCOME_PREFIX = "no change, because one-off"


def proof_key_of(learning):
    """The (finding id, catch position) pair that identifies the
    defect, or None when the learning names no defect and so
    stays on its own."""
    if learning.get("proof_key"):
        finding_id, catch_position = learning["proof_key"]
        return (finding_id, catch_position)
    if learning.get("finding_id") is None:
        return None
    return (learning["finding_id"], learning.get("catch_position"))


def group_by_proof_key(learnings):
    """The learnings grouped by proof key, each group oldest
    first. A learning with no proof key forms a group of one."""
    groups = {}
    for position, learning in enumerate(learnings):
        key = proof_key_of(learning) or ("unkeyed", position)
        groups.setdefault(key, []).append(learning)
    result = []
    for group in groups.values():
        ordered = sorted(group, key=lambda each: each.get("captured_at") or "")
        result.extend(separate_thread_feedback(ordered))
    return result


def separate_thread_feedback(ordered):
    """Keep distinct human marks while joining a thread's escape
    record once."""
    marked = [row for row in ordered if row.get("proof_key") and row.get("feedback_text")]
    if not marked:
        return [ordered]
    latest_mark = marked[-1]["feedback_text"]
    groups = {}
    for row in ordered:
        mark = row.get("feedback_text") or latest_mark
        groups.setdefault(mark, []).append(row)
    return list(groups.values())


def merge_learnings(learnings):
    """{"queued": one learning per defect, "not_queued": the
    older records of a defect.

    The latest record is the one queued. When it carries no
    learning_outcome of its own and an older record was already
    decided, it names that outcome and the covered mark that
    outcome would give, with covered_written False until the
    developer approves it. An older one-off closure gives no
    covered mark: the escape is proposed afresh."""
    queued = []
    not_queued = []
    for group in group_by_proof_key(learnings):
        latest = _latest_with_feedback(group)
        older = group[:-1]
        earlier_decided = [each for each in older
                           if each.get("learning_outcome")]
        if earlier_decided and not latest.get("learning_outcome"):
            earlier_outcome = earlier_decided[-1]["learning_outcome"]
            latest["earlier_outcome"] = earlier_outcome
            if not earlier_outcome.startswith(ONE_OFF_OUTCOME_PREFIX):
                latest["covered_mark"] = f"covered by {earlier_outcome}"
                latest["covered_written"] = False
        queued.append(latest)
        not_queued.extend(older)
    return {"queued": queued, "not_queued": not_queued}


def _latest_with_feedback(group):
    latest = dict(group[-1])
    if not latest.get("proof_key") or latest.get("feedback_text"):
        return latest
    for previous in reversed(group):
        if previous.get("feedback_text"):
            for field in ("finding_id", "feedback_text", "original_finding", "answer", "note"):
                latest[field] = previous.get(field)
            break
    return latest


def latest_learnings(folder):
    """The latest queued learning of each defect over the whole
    store, in its day order."""
    learnings, _ = learning_sources.list_learnings(folder)
    return merge_learnings(learnings)["queued"]
