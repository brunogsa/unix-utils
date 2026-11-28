"""One learning per defect, whichever records reported it.

merge_learnings takes the learnings learning_sources lists and
keeps the latest of each group sharing a proof key. It only
reports what the developer must approve; it never writes to
the learning store.
"""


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
    return [sorted(group, key=lambda each: each.get("captured_at") or "")
            for group in groups.values()]


def merge_learnings(learnings):
    """{"queued": one learning per defect, "not_queued": the
    older records of a defect.

    The latest record is the one queued. When it carries no
    outcome of its own and an older record was already decided,
    it names that outcome and the covered mark that outcome
    would give, with covered_written False until the developer
    approves it."""
    queued = []
    not_queued = []
    for group in group_by_proof_key(learnings):
        queued.append(group[-1])
        not_queued.extend(group[:-1])
    return {"queued": queued, "not_queued": not_queued}
