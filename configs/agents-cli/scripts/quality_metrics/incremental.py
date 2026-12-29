import hashlib
import json
import shutil
from pathlib import Path

from quality_metrics.tools import ToolError
from quality_metrics.touched import FULL_COMMIT_ID, GitError, all_changes_between, merge_base


def file_digest(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as error:
        raise ToolError(f"cannot read report input {path}: {error}") from error


def _documentation(path):
    return path == "README.md" or path.startswith("docs/") and path.endswith(".md")


def digest(value):
    normalized = json.loads(json.dumps(value))
    return hashlib.sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()


def tool_identity(name):
    path = shutil.which(str(name))
    if path:
        try:
            return [path, file_digest(path)]
        except (OSError, ToolError):
            pass
    return None


def _repair_changes(inputs, previous, base):
    keys = ("base", "checkout", "scope", "declaration_digest", "session_id", "map_dir")
    if any(previous[key] != inputs[key] for key in keys):
        return None
    if not all(data["decision"]["trusted"] is True and data["decision"]["assessment"] == "confirmed"
               for data in (previous, inputs)):
        return None
    old_head = previous["head"]
    if not FULL_COMMIT_ID.fullmatch(old_head) or old_head == inputs["head"]:
        return None
    if merge_base(old_head, inputs["head"]) != old_head or merge_base(inputs["base"], old_head) != base:
        return None
    changes = all_changes_between(old_head, inputs["head"])
    return {path for change in changes for path in (change.old_path, change.new_path) if path}


def _prior_measurements(report, inputs, base):
    if not report or not inputs:
        return {}, set(), "first measurement"
    try:
        if report.pop("metrics_digest", None) == digest(report):
            previous = report["report_inputs"]
            changes = _repair_changes(inputs, previous, base)
            if changes is not None:
                return report, changes, "inputs changed or evidence incomplete"
    except (GitError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return {}, set(), "incompatible or invalid prior report"


class IncrementalMetrics:
    def __init__(self, report, inputs, base):
        self.inputs = inputs
        self.previous, self.changes, self.reason = _prior_measurements(report, inputs, base)
        self.results = {}
        self.actions = {"reused": [], "recomputed": []}
        self.tools = {}
        self.runtime_changes = {path for path in self.changes if not _documentation(path)}

    def tool(self, name):
        if name not in self.tools:
            self.tools[name] = tool_identity(name)
        return self.tools[name]

    def engine(self, *modules):
        if modules not in self.tools:
            paths = [Path(__file__).with_name(name + ".py") for name in modules]
            self.tools[modules] = [file_digest(path) for path in paths if path.is_file()]
        return self.tools[modules]

    def lookup(self, family, path, key):
        prior = self.previous.get("metric_results", {}).get(family, {}).get(path, {})
        entry = prior.get(digest(key))
        return entry["value"] if entry else None

    def record(self, unit, value, reason=None):
        family, path, key = unit
        reused = reason is None
        action = "reused" if reused else "recomputed"
        identity = digest(key)
        if reused:
            head = self.previous["metric_results"][family][path][identity]["head"]
        else:
            head = self.inputs["head"]
        self.actions[action].append({"family": family, "file": path, "head": head,
                                     "reason": reason or "matching completed evidence"})
        if value is not None:
            entries = self.results.setdefault(family, {}).setdefault(path, {})
            entries[identity] = {"head": head, "value": value}

    def attach(self, report):
        if self.inputs:
            report["incremental_metrics"] = self.actions
            report["metric_results"] = self.results
            report["metrics_digest"] = digest(report)
