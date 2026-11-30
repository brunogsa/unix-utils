"""Detects the repo's own measuring tools and keeps the
per-session tool map.

Detection reads the repo's file list at the base ref, never the
working tree, so a branch cannot add a config and have it
measured.

Most tools are detected from the root file list only. A rule
marked `config_in_any_folder` (jest) reads the whole file list,
because monorepos keep that config per workspace folder, with
none at the root.
"""

import fcntl
import importlib
import json
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from quality_metrics.atomic_write import write_text_atomically
from quality_metrics.tools import ToolError, run_tool

TOOL_MAP_DIR = Path("/tmp")
DETECTOR_RULES_PATH = Path(__file__).resolve().parents[1] / "quality-metrics-detectors.yaml"


def load_detector_rules(path):
    try:
        yaml = importlib.import_module("yaml")
    except ImportError as error:
        raise ToolError(
            "pyyaml is required to read the detector rules; "
            "run install.sh, or: python3 -m pip install --user pyyaml"
        ) from error
    with open(path) as rules_file:
        return yaml.safe_load(rules_file)["tools"]


def detect_tools(repo, base_sha, rules):
    """The rules whose config file is at `base_sha`: in the repo
    root, or, for a rule marked `config_in_any_folder`, in any
    folder.
    """
    root_files = _listed_files(repo, base_sha, ["ls-tree", "--name-only"])
    all_files = None
    detected = []
    for rule in rules:
        has_config = _config_in_root(rule, root_files)
        if not has_config and rule.get("config_in_any_folder"):
            if all_files is None:
                all_files = _listed_files(repo, base_sha, ["ls-tree", "-r", "--name-only"])
            has_config = _config_in_any_folder(rule, all_files)
        if has_config:
            detected.append(_detected_tool(rule))
    return detected


def _listed_files(repo, base_sha, ls_tree_args):
    return set(run_tool(["git", "-C", str(repo), *ls_tree_args, base_sha]).splitlines())


def _config_in_root(rule, root_files):
    return any(name in root_files for name in rule["configs"])


def _config_in_any_folder(rule, all_files):
    """Whether any folder holds one of the rule's config names,
    skipping anything under `node_modules`, which holds
    installed packages' files and never the repo's own."""
    config_names = set(rule["configs"])
    return any(
        PurePosixPath(path).name in config_names
        and "node_modules" not in PurePosixPath(path).parts
        for path in all_files
    )


def _detected_tool(rule):
    return {
        "tool": rule["tool"], "metric": rule["metric"],
        "languages": rule["languages"],
    }


def tool_map_key(repo, base_sha):
    return f"{Path(repo).resolve()}@{base_sha}"


def tool_map_path(session_id, map_dir=TOOL_MAP_DIR):
    return Path(map_dir) / f"quality-metrics_{session_id}.json"


def build_tool_map_entry(repo, base_sha, rules, session_id, map_dir=TOOL_MAP_DIR):
    """Detect the repo's tools and store them under the
    repo-and-base key."""
    detected = detect_tools(repo, base_sha, rules)
    path = tool_map_path(session_id, map_dir)
    key = tool_map_key(repo, base_sha)
    with _locked_map(path):
        tool_map = _read_map(path)
        deferred = tool_map.get(key, {}).get("deferred", [])
        entry = {"tools": detected, "deferred": deferred}
        tool_map[key] = entry
        _write_atomically(path, tool_map)
    return entry


def record_deferred_tool(repo, base_sha, tool, session_id, map_dir=TOOL_MAP_DIR):
    """Note that the user deferred fixing `tool` for this batch.

    The batch is the repo-and-base entry; later units read its
    `deferred` list to skip asking about the same tool again.
    """
    path = tool_map_path(session_id, map_dir)
    with _locked_map(path):
        tool_map = _read_map(path)
        entry = tool_map.setdefault(tool_map_key(repo, base_sha), {})
        deferred = entry.setdefault("deferred", [])
        if tool not in deferred:
            deferred.append(tool)
        _write_atomically(path, tool_map)


def _read_map(path):
    return json.loads(path.read_text()) if path.exists() else {}


@contextmanager
def _locked_map(path):
    # A separate lock file: the rename replaces the map file's
    # inode, so a lock on the map itself would not hold.
    lock_path = path.with_name(path.name + ".lock")
    with open(lock_path, "a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        yield


class LazyToolMap:
    def __init__(self, repo, base_sha, rules, session_id, map_dir=TOOL_MAP_DIR):
        self.repo = repo
        self.base_sha = base_sha
        self.rules = rules
        self.session_id = session_id
        self.map_dir = map_dir

    def entry(self):
        """The stored entry, built only when the map lacks its
        tools.

        An entry holding only a deferral has no `tools` yet, so
        it is built, keeping the deferral.
        """
        path = tool_map_path(self.session_id, self.map_dir)
        stored = _read_map(path).get(tool_map_key(self.repo, self.base_sha))
        if stored is not None and "tools" in stored:
            return stored
        return build_tool_map_entry(
            self.repo, self.base_sha, self.rules, self.session_id, self.map_dir
        )


def _write_atomically(path, content):
    write_text_atomically(path, json.dumps(content), temp_prefix=path.name)
