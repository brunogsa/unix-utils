import json
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock


SCRIPT = Path(__file__).parents[1] / "generate_review.py"


def test_should_render_outputs_and_benchmark_outside_the_skill_directory(tmp_path):
    outputs = tmp_path / "case" / "outputs"
    outputs.mkdir(parents=True)
    content = "café </script>"
    (outputs / "example.txt").write_text(content)
    benchmark = {"notes": ["one comparison"]}
    (tmp_path / "benchmark.json").write_text(json.dumps(benchmark))
    subprocess.run(
        [sys.executable, str(SCRIPT), ".", "--static", "viewer.html",
         "--skill-name", "example", "--benchmark", "benchmark.json"],
        cwd=tmp_path, check=True,
    )
    page = (tmp_path / "viewer.html").read_text()
    data = page.split("const EMBEDDED_DATA = ")[1].split(";\n")[0]
    assert "</script>" not in data
    result = json.loads(data)
    assert result["runs"][0]["outputs"][0]["content"] == content
    assert result["benchmark"] == benchmark
    assert result["skill_name"] == "example"


def test_should_open_a_free_port_when_the_requested_port_is_busy(tmp_path, monkeypatch):
    (tmp_path / "outputs").mkdir()
    main = runpy.run_path(str(SCRIPT))["main"]
    server = Mock(server_address=("127.0.0.1", 4242))
    bind = Mock(side_effect=[OSError(), server])
    browser = Mock()
    monkeypatch.setitem(main.__globals__, "HTTPServer", bind)
    monkeypatch.setitem(main.__globals__, "webbrowser", browser)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(tmp_path)])
    main()
    assert bind.call_args.args[0] == ("127.0.0.1", 0)
    browser.open.assert_called_once_with("http://localhost:4242")


def test_should_load_the_prompt_for_both_variants_from_the_eval_directory(tmp_path):
    case = tmp_path / "eval-1"
    for variant in ("with_skill", "without_skill"):
        (case / variant / "run-1" / "outputs").mkdir(parents=True)
    (case / "eval_metadata.json").write_text(json.dumps({"eval_id": 1, "prompt": "Review this"}))
    runs = runpy.run_path(str(SCRIPT))["find_runs"](tmp_path)
    assert [(run["eval_id"], run["prompt"]) for run in runs] == [(1, "Review this")] * 2


def test_should_require_explicit_review_and_confirm_a_successful_save():
    runs = [{"id": "one"}, {"id": "two"}]
    page = runpy.run_path(str(SCRIPT))["generate_html"](runs, "example")
    script = page.split("<script>")[-1].split("</script>")[0]
    browser = """
    const assert = require("node:assert/strict");
    const fields = {};
    const document = {
      addEventListener() {},
      getElementById(id) {
        return fields[id] ??= {
          value: "", checked: false,
          classList: {toggle() {}, add() { this.shown = true; }, remove() {}}
        };
      }
    };
    const window = {location: {protocol:"http:"}};
    const saves = [];
    let ok = true;
    const fetch = async (url, request) => {
      saves.push(JSON.parse(request.body));
      return {ok};
    };
    """
    exercise = """
    (async () => {
      document.getElementById("reviewed").checked = true;
      saveCurrentFeedback();
      await showDoneDialog();
      assert.equal(saves[1].status, "in_progress");
      assert.deepEqual(saves[1].reviews.map(r => r.reviewed), [true, false]);
      closeDoneDialog();
      currentIndex = 1;
      ok = false;
      fields["done-overlay"].classList.shown = false;
      await showDoneDialog();
      assert.equal(fields["done-overlay"].classList.shown, false);
      ok = true;
      await showDoneDialog();
      assert.equal(saves.at(-1).status, "complete");
      assert.equal(fields["done-overlay"].classList.shown, true);
    })();
    """
    subprocess.run(["node"], input=browser + script.split("    init();")[0] + exercise,
                   text=True, check=True)
