"""Count a PR's in-session catches against its review runs."""

from pathlib import Path

import review_runs

CLASSIFICATIONS_KIND = "catch_classifications"


def said_done_before(runs, moment):
    return any(
        run.done_marker_found and run.catch_end < moment for run in runs)


def is_inside_run(runs, moment):
    return any(
        run.done_marker_found and run.start <= moment < run.catch_end
        for run in runs)


def is_code_reviewed_by(run, catch):
    """A catch's optional code_pushed_at says when the code it
    lands on was pushed; a run reviewed that code only if it
    started after the push. Absent means the code predates
    every run."""
    code_pushed_at = catch.get("code_pushed_at")
    return code_pushed_at is None or code_pushed_at <= run.start


def reviewed_before(run, catch):
    """True when the run said done before the catch and
    reviewed the code the catch lands on."""
    return (run.done_marker_found and run.catch_end < catch["at"]
            and is_code_reviewed_by(run, catch))


def said_done_after_reviewing_code(runs, catch):
    return any(reviewed_before(run, catch) for run in runs)


def is_before_merge(catch, merged_at):
    return merged_at is None or catch["at"] < merged_at


def is_caught_after_review(catch, runs, merged_at):
    return (is_before_merge(catch, merged_at)
            and said_done_after_reviewing_code(runs, catch)
            and not catch["asks_new_requirement"])


JUDGED_FIELDS = (
    "changes_behavior", "names_stated_requirement",
    "asks_new_requirement", "matches_ai_finding")


def lacks_requirement_source(catch):
    """A PR with no spec, no plan and no source stating its
    requirements sets has_requirement_source False on its
    catches (absent reads True). Such a catch that changes
    no behavior can only be a missed requirement, which no
    source can confirm or refute."""
    return (not catch.get("has_requirement_source", True)
            and not catch["changes_behavior"]
            and not catch.get("asks_new_requirement", False))


def is_undecided(catch):
    """A judged field set to None means the agent could not
    decide it. An absent field reads as decided. A missed
    requirement with no source stating it is also undecided."""
    return (any(catch.get(field, False) is None for field in JUDGED_FIELDS)
            or lacks_requirement_source(catch))


def decided_catches(catches):
    """Every count but the unclassified one reads only these, so
    an undecided catch is never read as a non-escape."""
    return [catch for catch in catches if not is_undecided(catch)]


def is_escape(catch):
    return catch["changes_behavior"] or catch["names_stated_requirement"]


def count_catches(catches, runs, merged_at):
    """Escapes, style suggestions and unclassified catches
    among a PR's catches.

    Each catch carries the fields an agent judged elsewhere:
    changes_behavior, names_stated_requirement,
    asks_new_requirement and matches_ai_finding. Four may
    be absent: matches_ai_finding (reads decided),
    is_fixed_only_in_later_pr (reads False),
    has_requirement_source (reads True) and code_pushed_at
    (reads as code that predates every run).
    A judged field left None is undecided: that catch is
    unclassified, never an escape or a style suggestion.
    Only a catch made after a run said done and before the
    merge counts at all. An escape fixed only in a later PR
    is also counted as unfixed."""
    counted = [
        catch for catch in catches
        if is_caught_after_review(catch, runs, merged_at)]
    unclassified = [catch for catch in counted if is_undecided(catch)]
    decided = [catch for catch in counted if not is_undecided(catch)]
    escapes = [catch for catch in decided if is_escape(catch)]
    unfixed_escapes = [
        catch for catch in escapes
        if catch.get("is_fixed_only_in_later_pr", False)]
    return {
        "escapes": len(escapes),
        "unfixed_escapes": len(unfixed_escapes),
        "style_suggestions": len(decided) - len(escapes),
        "unclassified": len(unclassified),
        "unclassified_catches": unclassified,
    }


def is_no_review_run_catch(catch, runs, merged_at):
    """True for a decided, behavior-changing catch with no run
    that said done before it on the PR.

    A catch made while a run is still in progress (after its
    start, before its done end) is no catch at all, so it is
    not one here either."""
    return (not is_undecided(catch)
            and catch["changes_behavior"]
            and not catch["asks_new_requirement"]
            and is_before_merge(catch, merged_at)
            and not said_done_before(runs, catch["at"])
            and not is_inside_run(runs, catch["at"]))


def count_no_review_run(catches, runs, merged_at):
    """Behavior-changing catches with no run that said done
    before them on the PR.

    These sit outside every escape rate: count_catches counts
    none of them as an escape. runs holds every review run of
    the PR, whatever its skill."""
    return sum(
        1 for catch in catches
        if is_no_review_run_catch(catch, runs, merged_at))


def is_chargeable_escape(catch, merged_at):
    return (is_escape(catch)
            and not catch["asks_new_requirement"]
            and is_before_merge(catch, merged_at))


def count_unreviewed_code_bugs(catches, runs, merged_at):
    """Defects found in code pushed after every earlier run
    started.

    A run said done before the catch, yet none reviewed the
    code, so the defect is no escape of any run. This is one
    count for the PR, never one per skill."""
    return sum(
        1 for catch in decided_catches(catches)
        if is_chargeable_escape(catch, merged_at)
        and said_done_before(runs, catch["at"])
        and not said_done_after_reviewing_code(runs, catch))


def count_catches_by_skill(catches, runs_by_skill, merged_at):
    """The same counts, once per review skill.

    runs_by_skill maps a skill name to that skill's runs, so a
    catch counts against every skill with a run that said done
    before it."""
    return {
        skill: count_catches(catches, runs, merged_at)
        for skill, runs in runs_by_skill.items()}


def holds_caught_code(scope, catch):
    """A run's scope is None for a full run, or the set of files
    its diff touched for a diff-only re-review. A catch carries
    the optional file its code lives in."""
    return scope is None or catch.get("file") in scope


def latest_run_holding_code(catch, runs, run_scopes):
    """Index of the latest run that said done before the catch
    and whose reviewed scope held the caught code, else None."""
    holding = [
        index for index, run in enumerate(runs)
        if reviewed_before(run, catch)
        and holds_caught_code(run_scopes[index], catch)]
    return max(holding, key=lambda index: runs[index].catch_end,
               default=None)


def charge_catches_to_runs(catches, runs, run_scopes, merged_at):
    """Charge each escape to the latest run whose scope held it.

    run_scopes is parallel to runs: None for a full run, or the
    set of files a diff-only re-review touched. An escape no run
    held, though one said done before it, is an unreviewed-code
    bug of the PR. A catch left undecided is charged to no run
    and counted as unclassified, once a run said done before
    it and before the merge."""
    per_run = [0] * len(runs)
    unreviewed_code_bugs = 0
    unclassified = sum(
        1 for catch in catches
        if is_undecided(catch)
        and is_before_merge(catch, merged_at)
        and said_done_before(runs, catch["at"]))
    for catch in decided_catches(catches):
        if not is_chargeable_escape(catch, merged_at):
            continue
        index = latest_run_holding_code(catch, runs, run_scopes)
        if index is not None:
            per_run[index] += 1
        elif said_done_before(runs, catch["at"]):
            unreviewed_code_bugs += 1
    return {
        "per_run": per_run,
        "escapes": sum(per_run),
        "unreviewed_code_bugs": unreviewed_code_bugs,
        "unclassified": unclassified,
    }


def find_stored_classification(pr_id, learning_folder):
    """The stored catch_classifications record of a PR, read
    through the learning store's own reader, else None."""
    learning_store = review_runs.learning_store()
    for day_file in sorted(Path(learning_folder).glob("*.jsonl")):
        for record in learning_store.read_learning_records(day_file):
            if (record.get("kind") == CLASSIFICATIONS_KIND
                    and record.get("pr_id") == pr_id):
                return record
    return None


def classify_pr_catches(*, pr_id, raw_catches, classifier,
                        classifier_version, learning_folder):
    """A merged PR's classified catches.

    A PR whose record is stored keeps the classifications
    it was stored with, whatever classifier_version runs now,
    and the classifier (the agent) is never asked about it.
    The result names the version that judged them and, when
    it differs from classifier_version, the change from it
    to the new one."""
    stored = find_stored_classification(pr_id, learning_folder)
    if stored is None:
        return {
            "catches": classifier(raw_catches),
            "classifier_version": classifier_version,
            "classifier_version_change": None,
        }
    judged_by = stored["classifier_version"]
    version_change = None
    if judged_by != classifier_version:
        version_change = {"from": judged_by, "to": classifier_version}
    return {
        "catches": stored["catches"],
        "classifier_version": judged_by,
        "classifier_version_change": version_change,
    }
