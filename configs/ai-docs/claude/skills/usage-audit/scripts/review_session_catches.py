"""Count a PR's in-session catches against its review runs."""


def said_done_before(runs, moment):
    return any(
        run.done_marker_found and run.catch_end < moment for run in runs)


def is_inside_run(runs, moment):
    return any(
        run.done_marker_found and run.start <= moment < run.catch_end
        for run in runs)


def is_caught_after_review(catch, runs, merged_at):
    is_before_merge = merged_at is None or catch["at"] < merged_at
    return (is_before_merge and said_done_before(runs, catch["at"])
            and not catch["asks_new_requirement"])


def is_escape(catch):
    return catch["changes_behavior"] or catch["names_stated_requirement"]


def count_catches(catches, runs, merged_at):
    """Escapes and style suggestions among a PR's catches.

    Each catch carries the classification an agent judged
    elsewhere: changes_behavior, names_stated_requirement,
    and is_fixed_only_in_later_pr (absent reads as False).
    Only a catch made after a run said done and before the
    merge counts at all. An escape fixed only in a later PR
    is also counted as unfixed."""
    counted = [
        catch for catch in catches
        if is_caught_after_review(catch, runs, merged_at)]
    escapes = [catch for catch in counted if is_escape(catch)]
    unfixed_escapes = [
        catch for catch in escapes
        if catch.get("is_fixed_only_in_later_pr", False)]
    return {
        "escapes": len(escapes),
        "unfixed_escapes": len(unfixed_escapes),
        "style_suggestions": len(counted) - len(escapes),
    }


def count_no_review_run(catches, runs, merged_at):
    """Behavior-changing catches with no run that said done
    before them on the PR.

    These sit outside every escape rate: count_catches counts
    none of them as an escape. A catch made while a run is
    still in progress (after its start, before its done end)
    is no catch at all, so it is not counted here either.
    runs holds every review run of the PR, whatever its
    skill."""
    return sum(
        1 for catch in catches
        if catch["changes_behavior"]
        and not catch["asks_new_requirement"]
        and (merged_at is None or catch["at"] < merged_at)
        and not said_done_before(runs, catch["at"])
        and not is_inside_run(runs, catch["at"]))


def count_catches_by_skill(catches, runs_by_skill, merged_at):
    """The same counts, once per review skill.

    runs_by_skill maps a skill name to that skill's runs, so a
    catch counts against every skill with a run that said done
    before it."""
    return {
        skill: count_catches(catches, runs, merged_at)
        for skill, runs in runs_by_skill.items()}
