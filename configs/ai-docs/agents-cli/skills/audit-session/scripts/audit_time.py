def merge_intervals(intervals):
    """Union of possibly-overlapping (start, end) pairs into the
    fewest non-overlapping spans, so a bucket never
    double-counts time two parallel calls of the SAME kind both
    occupied."""
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def percentages_summing_to_100(seconds_by_bucket, total_seconds):
    """Round each bucket's share of total_seconds to a whole
    percent so the buckets sum to exactly 100 (the
    largest-remainder method) whenever total_seconds is
    nonzero.

    A zero-duration or single-record session has no span to
    take a share of at all, so a percentage of it is undefined
    rather than "100 split some way" - this deliberately
    returns all-zero (summing to 0, not 100) for that one case
    instead of dividing by zero."""
    if not total_seconds:
        return {name: 0.0 for name in seconds_by_bucket}
    raw = {name: (seconds / total_seconds) * 100 for name, seconds in seconds_by_bucket.items()}
    floors = {name: int(value) for name, value in raw.items()}
    remainder = 100 - sum(floors.values())
    order = sorted(raw, key=lambda name: raw[name] - floors[name], reverse=True)
    for name in order[:remainder]:
        floors[name] += 1
    return {name: float(floors[name]) for name in seconds_by_bucket}
