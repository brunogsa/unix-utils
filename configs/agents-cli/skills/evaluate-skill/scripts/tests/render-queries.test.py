import json
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = Path(__file__).parents[1] / "render-queries.py"


def render(workspace, queries):
    (workspace / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Read <docs> & report\n---\n"
    )
    (workspace / "queries.json").write_text(json.dumps(queries))
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--eval-set", "queries.json",
         "--skill-path", ".", "--output", "editor.html"],
        cwd=workspace, capture_output=True, text=True,
    )


def test_should_render_the_skill_and_round_trip_query_text(tmp_path):
    queries = [{"query": "</script> café", "should_trigger": False}]
    result = render(tmp_path, queries)
    assert result.returncode == 0, result.stderr
    page = (tmp_path / "editor.html").read_text()
    assert "PLACEHOLDER__" not in page
    assert "Read &lt;docs&gt; &amp; report" in page
    assert "demo" in page
    data = page.split("const EVAL_DATA = ")[1].split(";\n")[0]
    assert "</script>" not in data
    assert json.loads(data) == queries


@pytest.mark.parametrize("queries", [{}, [None], [{"query": "x", "should_trigger": "no"}]])
def test_should_reject_invalid_queries_without_creating_a_page(tmp_path, queries):
    result = render(tmp_path, queries)
    assert result.returncode == 1
    assert "should_trigger" in result.stderr
    assert not (tmp_path / "editor.html").exists()
