import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from delivery_plan import Hold
from machine.resource_admission import resource_estimate


def task_estimate(request, task):
    if "estimates" not in request:
        return None
    estimates = request["estimates"]
    if not isinstance(estimates, dict) or not isinstance(estimates.get(str(task)), dict):
        raise Hold(f"Task {task} requires a resource estimate")
    try:
        return resource_estimate(estimates[str(task)])
    except ValueError as error:
        raise Hold(f"Task {task} requires {error}") from error
