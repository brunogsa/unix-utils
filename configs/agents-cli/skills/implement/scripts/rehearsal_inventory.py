import json
import subprocess
import sys

from delivery_plan import git
from rehearsal_fixture import LIFE, index_path


def plant(repo, name):
    (repo / ".gitignore").write_text(".worktrees/\nnode_modules/\nignored-*\n")
    (repo / f"ignored-{name}").write_text(name)
    package = repo.parent.parent / "packages" / name
    package.mkdir(parents=True)
    (package / "marker").write_text(f"package-{name}")
    (repo / "node_modules").symlink_to(package, target_is_directory=True)
    (repo / f"{name}.py").write_text(f"def value():\n    return '{name}'\n")
    (repo / f"test_{name}.py").write_text(
        f"import {name}\n\ndef test_{name}():\n    assert {name}.value() == '{name}'\n"
    )
    git("add", f"{name}.py", cwd=repo)


def collect(repo):
    command = [sys.executable, "-B", "-m", "pytest", "-c", "/dev/null", "--rootdir", str(repo),
               "--confcutdir", str(repo), "--collect-only", "-q", "-p", "no:cacheprovider", "."]
    result = subprocess.run(command, cwd=repo, text=True, capture_output=True, timeout=25, check=True)
    return [line for line in result.stdout.splitlines() if "::" in line]


def trace_sources(repo, nodes):
    program = """import json, runpy, sys, trace
from pathlib import Path
meter = trace.Trace(count=True, trace=False)
for node in sys.argv[1:]:
    file, test = node.split("::")
    namespace = runpy.run_path(file)
    meter.runfunc(namespace[test])
paths = {Path(source).resolve() for source, line in meter.results().counts}
sources = [path.name for path in paths if path.parent == Path.cwd() and not path.name.startswith("test_")]
print(json.dumps(sorted(sources)))
"""
    output = subprocess.check_output([sys.executable, "-B", "-c", program, *nodes], cwd=repo, timeout=20)
    return json.loads(output)


def observe(repo):
    nodes = collect(repo)
    scanned = git("ls-files", "--cached", "--others", "--exclude-standard", "--", "*.py", cwd=repo)
    ignored = git("ls-files", "--others", "--ignored", "--exclude-standard", "--", "ignored-*", cwd=repo)
    return {"path": str(repo), "index": index_path(repo), "collected": nodes, "scanned": sorted(scanned.splitlines()),
            "covered": trace_sources(repo, nodes), "indexed": git("diff", "--cached", "--name-only", cwd=repo).splitlines(),
            "ignored": ignored.splitlines(), "dependency": (repo / "node_modules/marker").read_text()}


def inventory(root):
    root.mkdir()
    repo = LIFE["repository"](root / "primary")
    paths = {"primary": repo}
    for item in ("task", "sibling"):
        paths[item], _ = LIFE["checkout"](repo, item)
    for name, path in paths.items():
        plant(path, name)
    return {name: observe(path) for name, path in paths.items()}
