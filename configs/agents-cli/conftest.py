from stat import S_ISREG

import pytest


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
