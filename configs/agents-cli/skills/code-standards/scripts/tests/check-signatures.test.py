import json
import subprocess
from pathlib import Path

import pytest

CONFIG = Path(__file__).resolve().parents[2] / "sgconfig.yml"


def _scan(path: Path, *, source: str) -> list[tuple[str, str, int]]:
    path.write_text(source + "\n", encoding="utf-8")
    result = subprocess.run(
        ["ast-grep", "scan", "-c", CONFIG, "--json=compact", path],
        cwd=path.parent,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return [
        (match["ruleId"], match["severity"], match["range"]["start"]["line"])
        for match in json.loads(result.stdout)
    ]


@pytest.mark.parametrize("extension, source", [
    ("js", "function resize(width, height) {}"),
    ("js", "const resize = (width, height) => width * height;"),
    ("ts", "function resize(width: number, height: number) {}"),
    ("tsx", "const Box = (width: number, height: number) => <div />;"),
    ("py", "def resize(width, height): pass"),
    ("py", "def register(cls, name): pass"),
    ("py", "def register(self, name): pass"),
    ("py", "def register(name, cls): pass"),
    ("py", "class Registry:\n    @staticmethod\n    def register(cls, name): pass"),
    ("py", "class Registry:\n    def register(self, cls, name): pass"),
    ("py", "class Box:\n    def resize(self, width, height): pass"),
    ("py", "class Box:\n    @classmethod\n    def create(cls, width, height): pass"),
    ("go", "package box\nfunc resize(width, height int) {}"),
    ("go", "package box\nfunc resize(width int, height int) {}"),
])
def test_should_warn_for_multiple_inputs(tmp_path, extension, source):
    matches = _scan(tmp_path / f"box.{extension}", source=source)
    assert [(rule, severity) for rule, severity, _ in matches] == [(f"named-inputs-{extension}", "warning")]


@pytest.mark.parametrize("extension, source", [
    ("js", "function resize({ width, height }) {}"),
    ("ts", "const resize = ({ width, height }: Size) => width * height;"),
    ("tsx", "function Box({ width, height }: Size) { return <div />; }"),
    ("py", "class Box:\n    def resize(self, size): pass"),
    ("py", "class Box:\n    def resize(self: 'Box', size): pass"),
    ("py", "class Box:\n    @classmethod\n    def create(cls, size): pass"),
    ("py", "class Box:\n    @classmethod\n    def create(cls: 'type[Box]', size): pass"),
    ("go", "package box\nfunc dimensions(size Size) (int, int) { return size.width, size.height }"),
])
def test_should_allow_one_input_even_with_multiple_fields_or_results(tmp_path, extension, source):
    assert _scan(tmp_path / f"box.{extension}", source=source) == []


@pytest.mark.parametrize("extension", ["js", "ts", "tsx"])
@pytest.mark.parametrize("source", [
    "async function count() { return 42; }",
    "const count = async () => 42;",
    "async function setup() {\n  const load = async () => await fetch('/items');\n}",
])
def test_should_warn_for_async_functions_without_their_own_await(tmp_path, extension, source):
    assert _scan(tmp_path / f"items.{extension}", source=source) == [
        (f"unnecessary-async-{extension}", "warning", 0)
    ]


@pytest.mark.parametrize("source", [
    "async def count(): return 42",
    "async def setup():\n    async def load():\n        return await fetch_items()",
])
def test_should_warn_for_async_python_functions_without_their_own_async_work(tmp_path, source):
    assert _scan(tmp_path / "items.py", source=source) == [("unnecessary-async-py", "warning", 0)]


@pytest.mark.parametrize("extension, source", [
    ("js", "async function load() { return await fetch('/items'); }"),
    ("ts", "const load = async () => await fetch('/items');"),
    ("tsx", "async function Items() { const items = await load(); return <div>{items}</div>; }"),
    ("py", "async def load(): return await fetch_items()"),
    ("py", "async def load():\n    async with session() as client:\n        return client.items"),
    ("py", "async def load():\n    async for item in stream():\n        process(item)"),
])
def test_should_allow_functions_with_local_async_work(tmp_path, extension, source):
    assert _scan(tmp_path / f"items.{extension}", source=source) == []


@pytest.mark.parametrize("extension", ["js", "ts"])
def test_should_warn_when_a_function_wraps_a_plain_return_value_in_a_promise(tmp_path, extension):
    source = "function count() { return Promise.resolve(42); }"
    assert _scan(tmp_path / f"items.{extension}", source=source) == [
        (f"wrapped-value-{extension}", "warning", 0)
    ]


@pytest.mark.parametrize("extension", ["js", "ts"])
def test_should_allow_returning_a_plain_value_directly(tmp_path, extension):
    assert _scan(tmp_path / f"items.{extension}", source="function count() { return 42; }") == []
