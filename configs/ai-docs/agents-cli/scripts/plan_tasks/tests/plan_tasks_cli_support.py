import importlib.util
import os
import subprocess
import sys
from pathlib import Path

from child_process_env import with_coverage_collector_variables

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
CHECKOUT_SCRIPTS = SCRIPTS_DIR.parent if SCRIPTS_DIR.name == "mutants" else SCRIPTS_DIR


def load_cli_module(spec, monkeypatch):
    assert spec is not None and spec.loader is not None and spec.origin is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(CHECKOUT_SCRIPTS / Path(spec.origin).name)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def load_cli(spec, *, monkeypatch, capsys):
    with monkeypatch.context() as imports:
        imports.syspath_prepend(str(CHECKOUT_SCRIPTS))
        module = load_cli_module(spec, monkeypatch)

    return cli_runner(module.main, capsys)


def cli_runner(main, capsys):
    def run(*args):
        arguments = list(map(str, args))
        status = main(arguments)
        output = capsys.readouterr()
        return subprocess.CompletedProcess(arguments, status, output.out, output.err)

    return run


def write_plan(tmp_path, name, section, body):
    path = tmp_path / f"{name}.md"
    path.write_text(f"## {section}\n\n{body}\n", encoding="utf-8")
    return path


def run_cli(tmp_path, script_name, *args):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    return subprocess.run(
        [str(CHECKOUT_SCRIPTS / script_name), *map(str, args)],
        capture_output=True,
        text=True,
        env=env,
    )
