"""Show pytest's operand diff for failed asserts in this repo's
`<stem>.test.py` suites.

Under `--import-mode=importlib` pytest names a module from its
path under the rootdir, dots between the parts: `x.test.py` at
the rootdir is "x_test", and `a/b/x.test.py` is "a.b.x_test"
(dots in the stem become underscores). Its assertion-rewrite
hook then looks for `x_test.py` beside it, finds none, and
leaves the asserts unrewritten: a failure prints a bare
AssertionError.

This finder matches the last dotted part of the module name
("x_test") to the `x.test.py` in the directory pytest searches,
and hands that file to pytest's own rewrite hook.
"""

import errno
import fcntl
import functools
import importlib.util
from importlib import import_module
import os
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from stat import S_ISREG

import pytest


def drop_inherited_git_variables():
    """Remove every GIT_* variable from this process.

    A run started inside a git hook, or by a caller with
    GIT_DIR set, would point every fixture repo's git, and
    each script under test, at the caller's repo instead."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        del os.environ[name]


drop_inherited_git_variables()

MODULE_NAME_SUFFIX = "_test"
DOTTED_TEST_FILE_GLOB = "*.test.py"
REWRITE_HOOK_CLASS_NAME = "AssertionRewritingHook"


def find_rewrite_hook():
    """pytest's assertion-rewrite hook, or None before it is
    installed."""
    for finder in sys.meta_path:
        if type(finder).__name__ == REWRITE_HOOK_CLASS_NAME:
            return finder
    return None


def find_dotted_test_file(directories, module_name):
    """The `<stem>.test.py` file that pytest names
    `module_name`, or None."""
    for directory in directories:
        for test_file in Path(directory).glob(DOTTED_TEST_FILE_GLOB):
            if test_file.stem.replace(".", "_") == module_name.rpartition(".")[2]:
                return test_file
    return None


class DottedTestStemFinder:
    """Meta-path finder for `<stem>.test.py` files, loading
    them through pytest's assertion-rewrite hook."""

    def find_spec(self, name, path=None, target=None):
        if path is None or not name.endswith(MODULE_NAME_SUFFIX):
            return None
        rewrite_hook = find_rewrite_hook()
        test_file = find_dotted_test_file(path, name)
        if rewrite_hook is None or test_file is None:
            return None
        return importlib.util.spec_from_file_location(name, test_file, loader=rewrite_hook)


sys.meta_path.append(DottedTestStemFinder())

WORKER_SLOT_WAIT_SECONDS = 300
WORKER_SLOTS = "UNIX_UTILS_WORKER_SLOTS"
WORKER_SLOT_DIR = "UNIX_UTILS_WORKER_SLOT_DIR"
AVAILABLE_CLAIMS = pytest.StashKey[list[str]]()


def worker_budget():
    if (SHARED_LIB_DIR / "machine/machine_capacity.py").is_file() or "machine.machine_capacity" in sys.modules:
        sys.path.insert(0, str(SHARED_LIB_DIR))
        return import_module("machine.machine_capacity").worker_budget()
    count = getattr(os, "process_cpu_count", os.cpu_count)
    cores = count() or 1
    affinity = getattr(os, "sched_getaffinity", None)
    if affinity:
        cores = min(cores, len(affinity(0)))
    ceiling = max(0, cores - 2)
    if os.environ.get("UNIX_UTILS_AWAY") == "1":
        return ceiling
    return min(ceiling, cores * 3 // 4)


def requested_workers(*, requested, maximum, budget):
    if requested in ("auto", "logical"):
        try:
            requested = max(1, int(os.environ["PYTEST_XDIST_AUTO_NUM_WORKERS"]))
        except (KeyError, ValueError):
            requested = budget
    return min(requested, maximum or budget, budget)


def lock_worker_slot(path):
    slot = path.open("a")
    try:
        fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        slot.close()
        if error.errno in (errno.EACCES, errno.EAGAIN):
            return None
        raise
    return slot


def reserve_standalone(*, count, budget, locks):
    directory = Path.home() / ".unix-utils-pytest-slots"
    directory.mkdir(mode=0o700, exist_ok=True)
    decision = lock_worker_slot(directory / "allocation")
    if decision is None:
        return 0
    allocated = 0
    with decision:
        for index in range(budget):
            slot = lock_worker_slot(directory / str(index))
            if slot is not None:
                locks.enter_context(slot)
                allocated += 1
            if allocated == count:
                break
    return allocated


def reserve_workers(*, count, budget, locks):
    deadline = time.monotonic() + WORKER_SLOT_WAIT_SECONDS
    capacity = sys.modules.get("machine.machine_capacity")
    if capacity is None:
        while time.monotonic() < deadline:
            allocated = reserve_standalone(count=count, budget=budget, locks=locks)
            if allocated:
                return allocated, {}
            time.sleep(0.2)
        raise pytest.UsageError("No shared pytest slots became available within 300 seconds")
    waits = capacity.WaitTimes()
    request = capacity.CpuRequest(count=count, offer=budget, partial=True)
    while True:
        try:
            claims, descriptors = capacity.admit(leases=locks, request=request, waits=waits)
            return len(descriptors), capacity.slot_environment(claims)
        except (BlockingIOError, capacity.DecisionBusy) as error:
            if time.monotonic() >= deadline:
                raise pytest.UsageError(str(error)) from error
            waits.retry(error, 0.2)
        except (OSError, ValueError) as error:
            raise pytest.UsageError(str(error)) from error


def assign_worker_slots(*, config, variables):
    if WORKER_SLOTS in variables:
        prefix, indices = variables[WORKER_SLOTS].rsplit("/", 1)
        config.stash[AVAILABLE_CLAIMS] = [f"{prefix}/{index}" for index in indices.split(",")]


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node):
    if AVAILABLE_CLAIMS in node.config.stash:
        node.workerinput[WORKER_SLOTS] = node.config.stash[AVAILABLE_CLAIMS].pop()
        node.workerinput[WORKER_SLOT_DIR] = os.environ[WORKER_SLOT_DIR]


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node):
    if WORKER_SLOTS in node.workerinput:
        node.config.stash[AVAILABLE_CLAIMS].append(node.workerinput[WORKER_SLOTS])


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    worker = getattr(config, "workerinput", {})
    if WORKER_SLOTS in worker:
        environment = pytest.MonkeyPatch()
        config.add_cleanup(environment.undo)
        for name in (WORKER_SLOTS, WORKER_SLOT_DIR):
            environment.setenv(name, worker[name])


def managed_worker_limit(config):
    maximum = config.getoption("maxprocesses", None)
    if os.environ.pop("UNIX_UTILS_MANAGED_PYTEST", None) != "1" or maximum is None:
        return maximum
    capacity = import_module("machine.machine_capacity")
    return capacity.worker_limit(options=config.getini("addopts"), reserved=maximum)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_cmdline_main(config):
    if hasattr(config, "workerinput"):
        return (yield)
    if config.option.collectonly:
        with pytest.MonkeyPatch.context() as environment:
            environment.delenv(WORKER_SLOTS, raising=False)
            environment.delenv(WORKER_SLOT_DIR, raising=False)
            return (yield)
    requested = config.getoption("numprocesses", None)
    if config.getoption("tx", []):
        raise pytest.UsageError("Use -n to request local pytest workers")
    budget = worker_budget()
    if budget <= 0:
        raise pytest.UsageError("Two logical CPUs must stay free")
    parallel = requested and not config.option.usepdb
    maximum = managed_worker_limit(config)
    count = requested_workers(requested=requested, maximum=maximum, budget=budget) if parallel else 1
    with ExitStack() as locks, pytest.MonkeyPatch.context() as environment:
        granted, variables = reserve_workers(count=count, budget=budget, locks=locks)
        for name, value in variables.items():
            environment.setenv(name, value)
        if parallel:
            config.option.numprocesses = granted
            assign_worker_slots(config=config, variables=variables)
        return (yield)

SHARED_SCRIPTS_DIR = Path(__file__).resolve().parent / "scripts"
SHARED_LIB_DIR = SHARED_SCRIPTS_DIR.with_name("lib")
SHARED_TEST_SUPPORT_DIR = Path(__file__).resolve().parent / "tests/support"
sys.path.insert(0, str(SHARED_TEST_SUPPORT_DIR))
IGNORED_DIRECTORIES = pytest.StashKey[dict[Path, bool]]()
EXPLICIT_FILES_ONLY = pytest.StashKey[bool]()


def is_explicit_file_run(config):
    if EXPLICIT_FILES_ONLY not in config.stash:
        directory = config.invocation_params.dir
        paths = [directory / arg.partition("::")[0] for arg in config.args]
        has_file_paths = bool(paths) and all(path.is_file() for path in paths)
        config.stash[EXPLICIT_FILES_ONLY] = not config.option.pyargs and has_file_paths
    return config.stash[EXPLICIT_FILES_ONLY]


@functools.lru_cache(maxsize=None)
def find_rootdir_worktree(rootdir, find_worktree_root):
    """The git work tree holding the rootdir, asked once per
    run, not once per folder."""
    return find_worktree_root(rootdir)


def is_gitignored_directory(collection_path, config, worktree, drop_ignored):
    ignored = config.stash.setdefault(IGNORED_DIRECTORIES, {})
    if collection_path in ignored:
        return ignored[collection_path]
    siblings = [collection_path]
    if collection_path.parent.is_relative_to(config.rootpath):
        try:
            siblings = [path for path in collection_path.parent.iterdir() if path.is_dir()]
        except OSError:
            pass
    try:
        kept = set(drop_ignored(siblings, worktree))
    except UnicodeError:
        return not drop_ignored([collection_path], worktree)
    ignored.update((path, path not in kept) for path in siblings)
    if collection_path not in ignored:
        return not drop_ignored([collection_path], worktree)
    return ignored[collection_path]


def pytest_ignore_collect(collection_path, config):
    """Skip a folder git ignores, so no test file inside it is
    collected. A file in a kept folder is never ignored by
    its folder, so only folders are asked."""
    if not collection_path.is_dir():
        return None
    if str(SHARED_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SHARED_SCRIPTS_DIR))
    if is_explicit_file_run(config):
        return True
    from git_ignored import drop_ignored, find_worktree_root

    worktree = find_rootdir_worktree(config.rootpath, find_worktree_root)
    if worktree is None:
        return None
    return True if is_gitignored_directory(collection_path, config, worktree, drop_ignored) else None


@pytest.fixture
def child_process_env():
    from child_process_env import with_coverage_collector_variables

    return with_coverage_collector_variables


CACHE_DIRECTORY_DISCOVERY = pytest.StashKey[bool]()
DIRECTORY_REPORT = pytest.StashKey[pytest.CollectReport]()


def has_distinct_file_arguments(config):
    if len(config.args) < 2:
        return False

    file_identities = set()
    for arg in config.args:
        if "::" in arg:
            return False
        path = config.invocation_params.dir / arg
        try:
            file_stat = path.stat()
        except OSError:
            return False
        if not S_ISREG(file_stat.st_mode):
            return False
        file_identities.add((file_stat.st_dev, file_stat.st_ino))

    return len(file_identities) == len(config.args)


def pytest_sessionstart(session):
    config = session.config
    requires_default_collection = (
        config.option.pyargs or config.option.keepduplicates or config.getoption("lf", False)
    )
    if not requires_default_collection and has_distinct_file_arguments(config):
        config.stash[CACHE_DIRECTORY_DISCOVERY] = True


@pytest.hookimpl(tryfirst=True)
def pytest_make_collect_report(collector):
    return collector.stash.get(DIRECTORY_REPORT, None)


@pytest.hookimpl(wrapper=True, tryfirst=True, specname="pytest_make_collect_report")
def pytest_save_directory_report(collector):
    report = yield
    can_cache = (
        type(collector) is pytest.Dir
        and report.passed
        and CACHE_DIRECTORY_DISCOVERY in collector.config.stash
    )
    if can_cache:
        collector.stash[DIRECTORY_REPORT] = report
    return report
