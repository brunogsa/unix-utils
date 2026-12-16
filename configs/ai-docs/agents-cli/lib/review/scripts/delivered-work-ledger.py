#!/usr/bin/env python3
# delivered-work-ledger - what SHIPPED per day, as a
# denominator for spend.
#
# Usage:
#
# - delivered-work-ledger.py
#   prints the ledger over the snapshot range.
#
# - delivered-work-ledger.py --since 2026-07-01
#   starts the range at a given day.
#
# - delivered-work-ledger.py --refresh
#   rewrites usage-history/delivered-work.json.
#
# - delivered-work-ledger.py --json
#   emits machine-readable output without writing.
#
# WHY THIS EXISTS: every other normalized metric in
# this skill divides cost by a proxy for INPUT effort -
# user messages, sessions, wall-clock hours.
#
# That makes "cheaper per message" indistinguishable
# from "I asked smaller questions". 2026-08-02 is the
# proof: $8.37/msg, the worst in the series, on
# 160,105 output tokens per message, 9x the median.
#
# The day was not inefficient, it was dense. Dividing
# by delivered work inverts that: a day that shipped
# three commits for $40 is legible in a way "$40
# across 12 messages" never is.
#
# WHAT COUNTS AS SHIPPED: a commit reachable from its
# repo's default branch, and a pull request GitHub
# reports as merged. Work sitting on an unmerged
# branch is not delivery, it is inventory.
#
# WHY BOTH COUNTERS: a commit attributes effort to the
# day it was WRITTEN (author date), while a pull
# request attributes value to the day it LANDED.
#
# Only the commit side lines up with a daily spend
# series, but the PR side is the unit a reader
# recognizes as delivery, so the page carries both.
#
# WHY AUTHOR DATE AND NOT MERGE DATE for commits: the
# spend series is per-day, so effort belongs on the
# day it was spent.
#
# Merge date would pile a week of work onto whichever
# day someone pressed the button, manufacturing the
# exact spurious correlation this denominator exists
# to remove.

import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

SKILL_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)),
                                        "../../../skills/usage-audit"))
SNAPSHOTS_DIR = os.path.join(SKILL_DIR, "usage-history", "snapshots")
LEDGER_PATH = os.path.join(SKILL_DIR, "usage-history", "delivered-work.json")
SNAPSHOT_DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")

HOME = os.path.expanduser("~")

# The five-repo tooling stack this config lives in.
# Excluded because editing your own environment is the
# ACTIVITY being measured, not the work it delivers, so
# counting it lets config churn look like shipped output.
PERSONAL_ENV = ("unix-utils", "neovim", "tmux", "oh-my-zsh", "ghostty")

# Repos whose real names may reach the written ledger, on
# top of any repo the developer's GitHub login owns.
#
# `brag` is the developer's own and still counts as
# delivery, which is why it sits here and not in
# PERSONAL_ENV.
#
# Never add a work repo here: this file is public, and the
# list exists so no employer term ever has to be written.
PERSONAL_REPOS = PERSONAL_ENV + ("brag",)

# What a work PR's branch and title read as once written.
WORK_REDACTED = "(work)"

# The owner and repo segments of an SSH or HTTPS GitHub
# remote URL.
REMOTE_REPO_RE = re.compile(r"[:/]([^/:]+)/([^/]+?)(?:\.git)?/?$")

# Vendored trees: plugin managers clone hundreds of
# repos whose commits belong to other people entirely.
VENDOR_DIRS = ("node_modules", "vendor", "pgFormatter")

# How deep to look for repos. The work repos sit at
# ~/workspace/code/<team>/<repo>, so a shallower bound
# finds nothing there and reports a confident zero.
MAX_DEPTH = 5

# Git matches --author against "Name <email>" and ORs
# repeated flags, so listing the identities beats one
# alternation regex.
#
# A shared repo carries other people's commits, so this
# filter decides whose output is being counted.
AUTHOR_PATTERNS = ("brunogsa", "Bruno G. Salomao Agostini", "brunoagostini")

FIELD_SEP = "\x1f"

# Where Claude Code writes one JSONL transcript per
# session. This is the only record of WHEN a branch was
# worked, since the checkout itself is gone by then.
TRANSCRIPTS_ROOT = os.path.join(HOME, ".claude", "projects")

# A gap longer than this reads as "walked away", not
# "thinking". Half an hour is long enough to cover a
# slow build or a code review and short enough that
# lunch never bills as work.
IDLE_CAP_SECONDS = 30 * 60


def git(path, *args):
    """Run git in `path`, returning stdout or "" when the
    command fails.
    """
    try:
        out = subprocess.run(["git", "-C", path, *args],
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return ""
    return out.stdout.strip()


def github_login():
    """The developer's GitHub login, or "" when gh cannot
    report it.

    Read at runtime rather than written down, so the rule
    that tells personal repos from work ones names no value
    at all.
    """
    cmd = ["gh", "api", "user", "--jq", ".login"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return ""
    return out.stdout.strip()


def remote_repo(path):
    """The `(owner, name)` of the GitHub repo a checkout
    clones.

    A ticket checkout or worktree is named after its ticket,
    so the name comes from the origin remote. With no remote,
    it falls back to the directory name and an empty owner.
    """
    match = REMOTE_REPO_RE.search(git(path, "remote", "get-url", "origin"))
    if not match:
        return "", os.path.basename(path)
    return match.group(1), match.group(2)


def is_personal_repo(owner, name, login):
    """Whether a repo's real name may be written to the
    ledger file.

    An empty login fails closed: with no login, no repo can
    be proven the developer's own, so every repo reads as
    work.

    A PERSONAL_REPOS name counts only for a checkout with no
    origin remote, since a known owner other than the login
    means someone else's repo that merely shares the name.
    """
    if not login:
        return False
    is_owned = owner.lower() == login.lower()
    return is_owned or (not owner and name in PERSONAL_REPOS)


def work_placeholder(name):
    """A stable stand-in for a work repo's name, derived from
    that name alone.

    Stable so the same repo reads the same across runs and
    across the ledger's fields, which keeps per-repo counts
    aggregating.
    """
    digest = hashlib.sha256(name.encode()).hexdigest()
    return f"work-{digest[:8]}"


class WorkNames:
    """Swaps work repo names for placeholders, and remembers
    each swap so free-text warnings can get the same ones."""

    def __init__(self, login):
        self.login = login
        self.replacements = {}

    def checkout(self, path, owner, name):
        """The name a checkout's commit count is written
        under.

        A personal checkout is written by its repo name, never
        its path, because the directories above it can name
        the employer.
        """
        if is_personal_repo(owner, name, self.login):
            return name
        placeholder = work_placeholder(name)
        self.replacements[path] = placeholder
        return placeholder

    def repo(self, full):
        """The name an `owner/repo` PR repo is written as."""
        owner, _, name = full.rpartition("/")
        if is_personal_repo(owner, name, self.login):
            return full
        placeholder = work_placeholder(name)
        self.replacements[full] = placeholder
        self.replacements[name] = placeholder
        if owner:
            self.replacements[owner] = WORK_REDACTED
        return placeholder

    def pull_request(self, row):
        """A PR row as written: a work PR loses its repo,
        branch and title."""
        shown = self.repo(row["repo"])
        if shown == row["repo"]:
            return row

        # An empty branch would blank out every warning.
        if row["branch"]:
            self.replacements[row["branch"]] = WORK_REDACTED
        return dict(row, repo=shown, branch=WORK_REDACTED,
                    title=WORK_REDACTED)

    def text(self, text):
        """`text` with every remembered real name swapped.

        Longest name first, so `owner/repo` is swapped whole
        before its `repo` part could leave the owner behind.
        """
        for real in sorted(self.replacements, key=len, reverse=True):
            text = text.replace(real, self.replacements[real])
        return text


def hide_work_names(ledger, login, checkout_repos):
    """The ledger with every work repo, branch and title
    replaced, ready for the public repo.

    Personal repos keep their real names. `checkout_repos`
    maps each `commit_repos` key to its `remote_repo()`.
    """
    names = WorkNames(login)

    commit_repos = Counter()
    for path, count in ledger["commit_repos"].items():
        commit_repos[names.checkout(path, *checkout_repos[path])] += count

    pr_repos = Counter()
    for full, count in ledger["pr_repos"].items():
        pr_repos[names.repo(full)] += count

    pull_requests = [names.pull_request(row)
                     for row in ledger["pull_requests"]]

    # Last, so every swap the fields above made is known.
    warnings = [names.text(w) for w in ledger["warnings"]]
    return dict(ledger,
                commit_repos=dict(commit_repos.most_common()),
                pr_repos=dict(pr_repos.most_common()),
                pull_requests=pull_requests, warnings=warnings)


def find_repos(root=HOME):
    """Every git checkout under `root` that is neither
    personal-env nor vendored.

    Discovery rather than a configured list: the user asked
    for "ALL repos I have worked on this machine", and a
    hardcoded list silently misses the next clone.
    """
    found = []
    for current, subdirs, _ in os.walk(root):
        rel = os.path.relpath(current, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= MAX_DEPTH:
            subdirs[:] = []
        subdirs[:] = [d for d in subdirs
                      if not d.startswith(".")
                      and d not in VENDOR_DIRS
                      and d not in PERSONAL_ENV]
        if os.path.isdir(os.path.join(current, ".git")):
            found.append(current)

            # A repo nested inside a repo is a vendored
            # dependency, not work.
            subdirs[:] = []
    return sorted(found)


def default_branch(path):
    """The repo's default branch ref, or "" when it has no
    remote to name one.
    """
    ref = git(path, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if ref:
        return ref
    for guess in ("origin/main", "origin/master"):
        if git(path, "rev-parse", "--verify", "--quiet", guess):
            return guess
    return ""


def last_fetch_day(path):
    """The day this repo last heard from its remote, or "" if
    it never did.

    FETCH_HEAD's mtime rather than a git query: git records
    no timestamp for the last fetch, and the reflog on the
    remote-tracking ref only moves when the fetch actually
    advanced it, so a quiet repo would read as never-fetched.
    """
    marker = os.path.join(path, ".git", "FETCH_HEAD")
    try:
        stamp = os.path.getmtime(marker)
    except OSError:
        return ""
    return date.fromtimestamp(stamp).isoformat()


def shipped_commits(path, branch, since_day, until_day):
    """This author's non-merge commits on `branch`, as
    (day, subject) pairs.

    Merge commits are excluded because a merge authors no
    work - counting it would credit the act of landing a
    branch as a second unit of delivery on top of the
    commits it brings.

    The window is applied here rather than by
    `git log --since/--until`, which filter on COMMITTER date
    while this ledger attributes by AUTHOR date. A rebased or
    cherry-picked commit carries those two dates weeks apart,
    so handing the window to git would file it under a day
    git never selected it for. Walking the full history
    instead costs ~0.1s on a 4,600-commit repo.
    """
    authors = [f"--author={who}" for who in AUTHOR_PATTERNS]
    fmt = FIELD_SEP.join(["%ad", "%s"])
    out = git(path, "log", branch, "--date=format:%Y-%m-%d", "--no-merges",
              *authors, f"--pretty=format:{fmt}")
    rows = []
    for line in out.splitlines():
        day, _, subject = line.partition(FIELD_SEP)
        if not since_day <= day <= until_day:
            continue
        if SNAPSHOT_DAY_RE.match(day + ".json"):
            rows.append((day, subject))
    return rows


def merged_pull_requests(since_day, until_day):
    """Merged PRs authored by this user, as (day, repo, title)
    triples.

    `gh search prs` exposes no mergedAt field, so this reads
    closedAt - for a PR whose state is merged the two are the
    same instant.

    Returns (rows, warning): a missing or unauthenticated gh
    yields no rows and a warning rather than an exception, so
    the commit half of the ledger still builds on a machine
    without the CLI.
    """
    cmd = ["gh", "search", "prs", "--author=@me", "--merged",
           f"--merged-at={since_day}..{until_day}", "--limit", "200",
           "--json", "repository,closedAt,title"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True)
        payload = json.loads(out.stdout)
    except (OSError, subprocess.CalledProcessError) as err:
        return [], f"gh unavailable, PR counts omitted: {err}"
    except ValueError as err:
        return [], f"gh returned unparseable JSON, PR counts omitted: {err}"

    rows = []
    for pr in payload:
        name = (pr.get("repository") or {}).get("name", "")
        if name in PERSONAL_ENV:
            continue
        closed = pr.get("closedAt") or ""
        if len(closed) < 10:
            continue
        full = (pr.get("repository") or {}).get("nameWithOwner", name)
        rows.append((closed[:10], full, pr.get("title", "")))
    return rows, ""


def pull_request_branches(repos, since_day, until_day):
    """Merged PRs with their head branch, as dicts, plus a
    warning string.

    A second gh call rather than a field on
    merged_pull_requests()' search: `gh search prs` exposes no
    headRefName at all, so the head branch has to be read per
    repo. The search still decides WHICH repos are asked, so a
    repo with no merged PR in the window is never queried.
    """
    rows = []
    failures = []
    for full in repos:
        cmd = ["gh", "pr", "list", "--repo", full, "--state", "merged",
               "--author", "@me", "--limit", "200",
               "--json", "number,headRefName,mergedAt,title"]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, check=True)
            payload = json.loads(out.stdout)
        except (OSError, subprocess.CalledProcessError, ValueError) as err:
            failures.append(f"{full} ({err})")
            continue
        for pr in payload:
            merged = pr.get("mergedAt") or ""
            if len(merged) < 10 or not since_day <= merged[:10] <= until_day:
                continue
            rows.append({
                "repo": full,
                "number": pr.get("number"),
                "branch": pr.get("headRefName") or "",
                "title": pr.get("title", ""),
                "merged_day": merged[:10],
                "merged_epoch": parse_epoch(merged),
            })
    warning = ""
    if failures:
        warning = ("head branches unavailable, work time omitted for: "
                   + ", ".join(failures))
    return rows, warning


def parse_epoch(stamp):
    """An ISO-8601 timestamp as a UTC epoch, or None when it
    will not parse.
    """
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return parsed.astimezone(timezone.utc).timestamp()


def branch_epoch(line, wanted):
    # Cheap reject before the JSON parse: most
    # records carry no branch, and parsing all
    # of them costs minutes over ~1 GB.
    if '"gitBranch"' not in line:
        return None
    try:
        record = json.loads(line)
    except ValueError:
        return None
    if not isinstance(record, dict):
        return None
    branch = record.get("gitBranch")
    if branch not in wanted or is_personal_env(record.get("cwd") or ""):
        return None
    epoch = parse_epoch(record.get("timestamp") or "")
    return (branch, epoch) if epoch is not None else None


def record_branch_epochs(lines, wanted, epochs):
    for line in lines:
        if (activity := branch_epoch(line, wanted)) is not None:
            branch, epoch = activity
            epochs[branch].append(epoch)


def branch_activity(branches, root=TRANSCRIPTS_ROOT):
    """Record timestamps per branch name, over every
    transcript on this machine.

    Keyed on the branch name ALONE, and deliberately so. Each
    ticket is worked in its own checkout (`integrator-3280`,
    not `acme-repo`) which is deleted once the PR
    merges, so neither the directory name nor its git remote
    can name the repo by the time this runs. The branch name
    is the only join key that outlives the work.

    That narrowness is also the tooling filter: `master` in
    this config repo is nobody's pull-request head ref, so
    only branches that actually shipped a PR can match, and no
    cwd check is needed to keep tooling time out.

    Personal-environment records are still dropped, for the
    one case the join key cannot resolve: the same branch name
    used in both a work repo and this one.
    """
    wanted = set(branches)
    epochs = defaultdict(list)
    if not wanted:
        return epochs
    pattern = os.path.join(root, "**", "*.jsonl")
    for path in glob.glob(pattern, recursive=True):
        try:
            handle = open(path)
        except OSError:
            continue
        with handle:
            record_branch_epochs(handle, wanted, epochs)
    return epochs


def is_personal_env(cwd):
    """Whether a working directory sits inside the five
    tooling repos.
    """
    return any(part in PERSONAL_ENV for part in cwd.split("/"))


def active_seconds(epochs, cap=IDLE_CAP_SECONDS):
    """Summed gaps between consecutive records, dropping gaps
    over the cap.

    Summed gaps rather than last-minus-first, because a
    branch is worked in several sittings across days: its span
    would count the nights between them.

    The cap is what makes the sum mean attention rather than
    elapsed time. It barely moves the total - the same series
    reads 51.6h at a 5-minute cap and 67.8h at 60 minutes - so
    the metric is not an artifact of where it is set.
    """
    ordered = sorted(epochs)
    total = 0.0
    for earlier, later in zip(ordered, ordered[1:]):
        gap = later - earlier
        if gap <= cap:
            total += gap
    return total


def attribute_work_time(prs, activity):
    """Per-PR work and lead time, plus the branches that could
    not be joined.

    A branch that shipped two PRs has its time SPLIT between
    them rather than counted once per PR: the pooled
    `work hours / merged PR` divides by every merged PR, so
    crediting one branch's hours twice would inflate the KPI
    by exactly the amount of the double-count.

    Lead time is not split, because elapsed calendar time is
    not additive - both PRs really did wait that long.
    """
    sharers = Counter(pr["branch"] for pr in prs)

    # A branch name two repos both merged cannot be
    # resolved: the deleted checkout is what would have
    # said which repo a session was in.
    #
    # Attributing nothing is the honest answer, and the
    # PR still counts in the denominator.
    ambiguous = {branch for branch in sharers
                 if len({pr["repo"] for pr in prs
                         if pr["branch"] == branch}) > 1}

    rows = []
    warnings = []
    for pr in sorted(prs, key=lambda p: (p["merged_day"], p["number"] or 0)):
        branch = pr["branch"]
        times = [] if branch in ambiguous else activity.get(branch, [])
        row = {
            "repo": pr["repo"],
            "number": pr["number"],
            "branch": branch,
            "title": pr["title"],
            "merged_day": pr["merged_day"],
            "records": len(times),
            "work_minutes": 0.0,
            "lead_hours": 0.0,
        }
        if times:
            shared_by = sharers[branch]
            row["work_minutes"] = round(
                active_seconds(times) / 60 / shared_by, 1)
            if pr["merged_epoch"] is not None:
                elapsed = pr["merged_epoch"] - min(times)
                row["lead_hours"] = round(max(0.0, elapsed) / 3600, 1)
        rows.append(row)

    for branch in sorted(ambiguous):
        warnings.append(f"branch {branch} was merged in more than one repo - "
                        f"its work time is unattributable")
    missing = [row for row in rows
               if not row["records"] and row["branch"] not in ambiguous]
    if missing:
        warnings.append(
            f"{len(missing)} of {len(rows)} merged PR(s) have no transcript "
            f"records on their branch - transcripts aged out, so they are "
            f"excluded from work time rather than read as zero")
    return rows, warnings


def count_shipped_commits(since_day, until_day, root):
    """Shipped commits per repo and per day, plus each
    checkout's last fetch day.

    Returns `(commits_by_day, per_repo, fetched_by_repo)`.
    """
    commits_by_day = Counter()
    per_repo = {}

    # Keyed by the checkout's own directory name, which is
    # what the PR half's "owner/repo" can be matched on.
    fetched_by_repo = {}

    for path in find_repos(root):
        branch = default_branch(path)
        name = os.path.relpath(path, root)
        if not branch:
            # No remote means nothing to ship to, so its
            # commits are local notes.
            continue
        fetched_by_repo[os.path.basename(path)] = last_fetch_day(path)
        rows = shipped_commits(path, branch, since_day, until_day)
        if not rows:
            continue
        per_repo[name] = len(rows)
        commits_by_day.update(day for day, _ in rows)
    return commits_by_day, per_repo, fetched_by_repo


def missing_commit_warnings(per_repo, pr_repos, fetched_by_repo):
    """One warning per PR repo that has merged PRs but no
    shipped commits.

    A merged PR proves work landed on the default branch,
    so finding none of its commits means this clone never
    pulled them.

    Checked against the PR half rather than against each
    repo's fetch date, because most checkouts here are
    dormant and would warn every run about work that does
    not exist.
    """
    warnings = []
    counted = {os.path.basename(name) for name in per_repo}
    for full, count in pr_repos.items():
        short = full.split("/")[-1]
        if short in counted:
            continue
        seen = fetched_by_repo.get(short)
        where = (f"last fetched {seen or 'never'}" if seen is not None
                 else "no local checkout found")
        warnings.append(
            f"{full}: {count} merged PR(s) but no shipped commits - {where}")
    return warnings


def daily_rows(commits_by_day, prs_by_day, pull_requests):
    """The per-day counts: shipped commits, merged PRs and
    the work minutes of the PRs that landed that day."""
    minutes_by_day = Counter()
    for row in pull_requests:
        minutes_by_day[row["merged_day"]] += row["work_minutes"]

    days = {}
    for day in sorted(set(commits_by_day) | set(prs_by_day)):
        days[day] = {"shipped_commits": commits_by_day[day],
                     "merged_prs": prs_by_day[day],
                     "pr_work_minutes": round(minutes_by_day[day], 1)}
    return days


def build(since_day, until_day, root=HOME):
    """The whole ledger: per-day counts, the repos behind
    them, and caveats.
    """
    warnings = []
    commits_by_day, per_repo, fetched_by_repo = count_shipped_commits(
        since_day, until_day, root)

    pr_rows, pr_warning = merged_pull_requests(since_day, until_day)
    if pr_warning:
        warnings.append(pr_warning)
    prs_by_day = Counter(day for day, _, _ in pr_rows)
    pr_repos = Counter(repo for _, repo, _ in pr_rows)
    warnings.extend(
        missing_commit_warnings(per_repo, pr_repos, fetched_by_repo))

    branch_rows, branch_warning = pull_request_branches(
        sorted(pr_repos), since_day, until_day)
    if branch_warning:
        warnings.append(branch_warning)
    activity = branch_activity({row["branch"] for row in branch_rows})
    pull_requests, time_warnings = attribute_work_time(branch_rows, activity)
    warnings.extend(time_warnings)

    days = daily_rows(commits_by_day, prs_by_day, pull_requests)

    attributed = [row for row in pull_requests if row["records"]]
    work_hours = sum(row["work_minutes"] for row in attributed) / 60

    return {
        "window": {"since": since_day, "until": until_day},
        "days": days,
        "commit_repos": dict(sorted(per_repo.items(),
                                    key=lambda kv: -kv[1])),
        "pr_repos": dict(pr_repos.most_common()),
        "pull_requests": pull_requests,
        "work_time": {
            "idle_cap_minutes": IDLE_CAP_SECONDS // 60,
            "attributed_prs": len(attributed),
            "unattributed_prs": len(pull_requests) - len(attributed),

            # Divided by the ATTRIBUTED count, not every
            # merged PR: a PR whose transcripts aged out
            # contributed real hours nobody can read, so
            # counting it would understate the true cost.
            "work_hours": round(work_hours, 1),
            "hours_per_merged_pr": (round(work_hours / len(attributed), 2)
                                    if attributed else 0.0),
        },
        "excluded_personal_env": list(PERSONAL_ENV),
        "warnings": warnings,
    }


def snapshot_days():
    """Local days that already have a usage snapshot."""
    try:
        names = os.listdir(SNAPSHOTS_DIR)
    except OSError:
        return []
    return sorted(m.group(1) for m in
                  (SNAPSHOT_DAY_RE.match(n) for n in names) if m)


def load(path=LEDGER_PATH):
    """The whole committed ledger, or {} when it has not been
    built yet.

    Returns the full payload rather than just `days` so a
    caller can check the declared window: a run of days that
    shipped nothing is real data, and inferring coverage from
    the last delivered day would call it staleness.
    """
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def write_ledger(ledger, root=HOME, path=LEDGER_PATH):
    """Write `ledger` to `path` with every work name hidden.

    Only this file is committed to the public repo, so the
    scrub runs here and nowhere else: the printed ledger keeps
    the real names a warning needs to say which repo to
    fetch.

    `root` is the directory build() walked, which its
    `commit_repos` keys are relative to.
    """
    checkout_repos = {name: remote_repo(os.path.join(root, name))
                      for name in ledger["commit_repos"]}
    public = hide_work_names(ledger, github_login(), checkout_repos)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(public, fh, indent=2, sort_keys=True)
        fh.write("\n")


def render_text(ledger):
    days = ledger["days"]
    window = ledger["window"]
    commits = sum(d["shipped_commits"] for d in days.values())
    prs = sum(d["merged_prs"] for d in days.values())

    print(f"delivered-work ledger · {window['since']}..{window['until']}\n")
    print(f"{commits} shipped commit(s) and {prs} merged PR(s) "
          f"on {len(days)} day(s)\n")

    if ledger["commit_repos"]:
        print("commits by repo:")
        for name, count in ledger["commit_repos"].items():
            print(f"  {count:>5}  {name}")
        print()
    if ledger["pr_repos"]:
        print("merged PRs by repo:")
        for name, count in ledger["pr_repos"].items():
            print(f"  {count:>5}  {name}")
        print()

    work = ledger.get("work_time") or {}
    if work.get("attributed_prs"):
        print(f"work time (idle gaps over "
              f"{work['idle_cap_minutes']}min dropped):")
        print(f"  {work['work_hours']}h across "
              f"{work['attributed_prs']} attributable PR(s)"
              f"  ->  {work['hours_per_merged_pr']}h per merged PR")
        if work.get("unattributed_prs"):
            print(f"  {work['unattributed_prs']} PR(s) had no transcript "
                  f"records and are excluded")
        print()

    print("per day:")
    for day in sorted(days):
        row = days[day]
        print(f"  {day}  {row['shipped_commits']:>4} commit(s)"
              f"  {row['merged_prs']:>3} PR(s)"
              f"  {row.get('pr_work_minutes', 0.0):>7.1f} PR-min")

    for warning in ledger["warnings"]:
        print(f"\nWARNING  {warning}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(
        description="Day-grouped log of work that shipped, as a delivered-work "
                    "denominator for the usage snapshots.")
    parser.add_argument("--since", help="earliest day (default: oldest snapshot)")
    parser.add_argument("--until", help="latest day (default: yesterday)")
    parser.add_argument("--refresh", action="store_true",
                        help=f"rewrite {os.path.basename(LEDGER_PATH)}")
    parser.add_argument("--json", action="store_true",
                        help="emit machine-readable output without writing")
    args = parser.parse_args()

    days = snapshot_days()
    since_day = args.since or (days[0] if days else None)
    until_day = args.until or (date.today() - timedelta(days=1)).isoformat()
    if not since_day:
        print("no --since given and no snapshots exist to infer one from",
              file=sys.stderr)
        sys.exit(1)

    ledger = build(since_day, until_day)

    if args.refresh:
        write_ledger(ledger, path=LEDGER_PATH)
        print(f"wrote {LEDGER_PATH}")

    if args.json:
        print(json.dumps(ledger, indent=2, sort_keys=True))
    else:
        render_text(ledger)


if __name__ == "__main__":
    main()
