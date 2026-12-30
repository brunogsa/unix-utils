import json
import os
import sys
import time
from contextlib import chdir, contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rehearsal_capacity
import rehearsal_cleanup
import rehearsal_comparison as checks
import rehearsal_publication
from rehearsal_capture import clean_worker
from rehearsal_delivery import git_read
from rehearsal_fixture import isolate
from rehearsal_inventory import inventory as collect_inventory
from rehearsal_observations import CHECKS, pinned_checkout, record_observation, reserve_output
from rehearsal_runs import run_mode


@pytest.fixture(scope="module")
def rehearsal(tmp_path_factory):
    settings = os.environ.get("WORKTREE_REHEARSAL")
    if settings is None:
        parent = tmp_path_factory.mktemp("rehearsal")
        candidate = pinned_checkout(parent)
        revision = git_read(candidate, "rev-parse", "HEAD")
        identity = dict(output=str(parent / "observations"), run=CHECKS["RUN"], checkout=str(candidate), commit=revision)
    else:
        identity = json.loads(settings)
    reserve_output(**identity)
    return identity


@contextmanager
def sandbox(root):
    root.mkdir(mode=0o700)
    with patch.dict(os.environ), chdir(root):
        isolate(root)
        yield root


@pytest.fixture(scope="module")
def capture_start():
    return time.monotonic_ns()


@pytest.fixture
def capture_window(capture_start):
    return capture_start, time.monotonic_ns()


@pytest.fixture(scope="module")
def worker_capture(rehearsal, capture_start):
    workers = Path(rehearsal["output"]) / "workers"
    workers.mkdir(mode=0o700)
    with sandbox(workers / rehearsal["run"]) as root:
        observed = clean_worker(root, rehearsal["run"], Path(rehearsal["checkout"]), rehearsal["commit"])
    record_observation(**rehearsal, scenario="worker", observed=observed)
    checks.check_controls(observed["worker_controls"])
    return observed


@pytest.fixture
def control_worker(tmp_path, rehearsal):
    root = tmp_path / "control"
    with sandbox(root):
        checkout = pinned_checkout(root)
        revision = git_read(checkout, "rev-parse", "HEAD")
        with sandbox(root / CHECKS["RUN"]) as worker_root:
            observed = clean_worker(worker_root, CHECKS["RUN"], checkout, revision)
    checks.check_controls(observed["worker_controls"])
    return checkout, root, observed["worker"]


@pytest.fixture(scope="module")
def paired_runs(rehearsal, capture_start):
    with sandbox(Path(rehearsal["output"]) / "paired") as root:
        runs = {mode: run_mode(root, rehearsal["commit"], mode) for mode in ("serial", "parallel")}
        comparison = checks.compare_runs(runs)
    record_observation(**rehearsal, scenario="paired", observed={"runs": runs, "comparison": comparison})
    return runs


def observe(rehearsal, field, action, check):
    with sandbox(Path(rehearsal["output"]) / field) as root:
        result = action(root / field)
    record_observation(**rehearsal, scenario=field, observed={field: result})
    check(result)
    return result


@pytest.fixture(scope="module")
def recovery(rehearsal):
    return observe(rehearsal, "recovery", rehearsal_cleanup.recover, checks.check_recovery)


@pytest.fixture
def protected_trial(rehearsal, risk):
    name = f"protected-{risk}"
    with sandbox(Path(rehearsal["output"]) / name) as root:
        trial = rehearsal_cleanup.protected_checkout(root / risk, risk)
    record_observation(**rehearsal, scenario=name, observed={"protected": {risk: trial}})
    checks.check_retained(risk, trial)
    return trial


@pytest.fixture(scope="module")
def inventory(rehearsal):
    return observe(rehearsal, "inventory", collect_inventory, checks.check_inventory)


@pytest.fixture(scope="module")
def publication_repo(rehearsal):
    with sandbox(Path(rehearsal["output"]) / "publication") as root:
        return rehearsal_publication.prepare_drafts(root / "drafts")


@pytest.fixture(scope="module")
def approved_publications(rehearsal, publication_repo):
    trials = rehearsal_publication.publication_trials(
        repo=publication_repo, run=rehearsal["run"], operations=rehearsal_publication.OPERATIONS, defect=None,
    )
    record_observation(**rehearsal, scenario="approved", observed={"publication": {"approved": trials}})
    return trials


@pytest.fixture
def blocked_publications(rehearsal, publication_repo, operation, request):
    defect = request.getfixturevalue("defect") if "defect" in request.fixturenames else "late"
    trials = rehearsal_publication.publication_trials(
        repo=publication_repo, run=rehearsal["run"], operations=[operation], defect=defect,
    )
    record_observation(**rehearsal, scenario=f"{operation}-{defect}", observed={"publication": {"blocked": trials}})
    return trials


@pytest.fixture(scope="module")
def race(rehearsal):
    return observe(rehearsal, "race", rehearsal_capacity.last_slot, checks.check_race)


@pytest.fixture(scope="module")
def nested(rehearsal):
    return observe(rehearsal, "nested", rehearsal_capacity.nested, checks.check_nested)


@pytest.fixture
def capacity_trial(rehearsal, stage, resource, state):
    name = f"{stage}-{resource}-{state}"
    with sandbox(Path(rehearsal["output"]) / name) as root:
        trial = rehearsal_capacity.exercise_capacity(root / name, stage, resource, state)
    record_observation(**rehearsal, scenario=name, observed={"capacity": {name: trial}})
    checks.check_capacity(name, trial)
    return trial


@pytest.fixture(scope="module")
def shortage(rehearsal):
    return observe(rehearsal, "shortage", rehearsal_capacity.persistent_shortage, checks.check_shortage)
