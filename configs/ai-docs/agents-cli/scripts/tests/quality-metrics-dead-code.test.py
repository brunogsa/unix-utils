"""dead_code: soft candidates, only in changed files."""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SCRIPTS_DIR, make_repo

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

from quality_metrics import dead_code
from quality_metrics.dead_code import dead_code_records
from quality_metrics.static_run import StaticRun, type_check_target
from quality_metrics.tools import ToolError
from quality_metrics.touched import Target

GO_MODULE = "module example\n\ngo 1.21\n"


def _target(path):
    return Target(Path(path), None, None)


def _write(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


def _track(root):
    for command in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", "-C", str(root), *command], check=True)


def test_vulture_reports_only_the_changed_file(tmp_path):
    _write(tmp_path, {
        "changed.py": "def unused_in_changed():\n    return 1\n",
        "unchanged.py": "def unused_elsewhere():\n    return 2\n",
    })
    _track(tmp_path)

    records = dead_code_records(tmp_path, [_target(tmp_path / "changed.py")])

    assert len(records) == 1
    assert records[0] == {
        "file": str(tmp_path / "changed.py"),
        "line": 1,
        "function": None,
        "scope": "file",
        "metric": "dead_code",
        "value": 1,
        "limit": 0,
        "name": "unused_in_changed",
        "kind": "function",
        "tool": "vulture",
    }


def test_vulture_skips_test_functions_pytest_collects_but_reports_unused_helpers(tmp_path_factory):
    # tmp_path sits under a test_* directory, which vulture's
    # own test-file rule matches, so the probe tree gets a
    # neutral name.
    tree = tmp_path_factory.mktemp("probe_tree")
    _write(tree, {
        "probe_codex_replies.py": (
            "def unused_probe_helper():\n    return 1\n\n\n"
            "def test_should_reply_with_the_canary():\n    assert True\n\n\n"
            "class TestCodexReplies:\n"
            "    def test_should_quote_the_last_section(self):\n        assert True\n"
        ),
    })

    records = dead_code_records(tree, [_target(tree / "probe_codex_replies.py")])

    assert [(r["name"], r["kind"]) for r in records] == [("unused_probe_helper", "function")]


def test_knip_runs_in_the_package_holding_the_file_so_its_entry_imports_count(tmp_path):
    _write(tmp_path, {
        "scripts/package.json": '{"name": "checker-scripts", "version": "1.0.0"}\n',
        "scripts/knip.json": '{"entry": ["check-format.js"]}\n',
        "scripts/check-format.js": 'const { lexComments } = require("./lexing");\n\nlexComments();\n',
        "scripts/lexing.js": "function lexComments() {}\n\nmodule.exports = { lexComments };\n",
        "scripts/orphan.js": "module.exports = { alone: 1 };\n",
    })

    records = dead_code_records(
        tmp_path, [_target(tmp_path / "scripts/lexing.js"), _target(tmp_path / "scripts/orphan.js")]
    )

    assert [(Path(r["file"]).name, r["kind"], r["tool"]) for r in records] == [
        ("orphan.js", "file", "knip"),
    ]


def test_knip_flags_a_js_file_with_no_package_above_it_as_pessimistic(tmp_path):
    _write(tmp_path, {"loose.js": "module.exports = { loose: 1 };\n"})

    records = dead_code_records(tmp_path, [_target(tmp_path / "loose.js")])

    assert len(records) == 1
    assert records[0]["file"] == str(tmp_path / "loose.js")
    assert records[0]["metric"] == "dead_code"
    assert records[0]["value"] == 1
    assert records[0]["pessimistic"] is True
    assert records[0]["tool"] == "knip"


def test_knip_reports_unused_exports_and_files_but_not_public_ones(tmp_path):
    _write(tmp_path, {
        "package.json": '{"name": "fixture", "version": "1.0.0"}\n',
        "tsconfig.json": '{"include": ["src"]}\n',
        "knip.json": '{"entry": ["src/index.ts"], "project": ["src/**/*.ts"]}\n',
        "src/index.ts": 'import { used } from "./lib";\n\nconsole.log(used);\n',
        "src/lib.ts": (
            "export const used = 1;\n"
            "export const unusedExport = 2;\n"
            "/** @public */\n"
            "export const publicExport = 3;\n"
        ),
        "src/orphan.ts": "export const alone = 1;\n",
    })

    records = dead_code_records(
        tmp_path, [_target(tmp_path / "src/lib.ts"), _target(tmp_path / "src/orphan.ts")]
    )

    found = {(Path(r["file"]).name, r["name"], r["kind"], r["line"]) for r in records}
    assert found == {
        ("lib.ts", "unusedExport", "export", 2),
        ("orphan.ts", "src/orphan.ts", "file", 1),
    }
    assert {r["tool"] for r in records} == {"knip"}
    assert {r["metric"] for r in records} == {"dead_code"}


def test_deadcode_reports_unreachable_function_in_changed_file(tmp_path):
    _write(tmp_path, {
        "go.mod": GO_MODULE,
        "main.go": "package main\n\nfunc unreachable() int { return 1 }\n\nfunc main() { println(1) }\n",
        "other.go": "package main\n\nfunc alsoUnreachable() int { return 2 }\n",
    })

    records = dead_code_records(tmp_path, [_target(tmp_path / "main.go")])

    assert len(records) == 1
    assert records[0]["file"] == str(tmp_path / "main.go")
    assert records[0]["line"] == 3
    assert records[0]["name"] == "unreachable"
    assert records[0]["kind"] == "function"
    assert records[0]["tool"] == "deadcode"
    assert "pessimistic" not in records[0]


def test_deadcode_without_a_main_package_flags_every_changed_go_file(tmp_path):
    _write(tmp_path, {
        "go.mod": GO_MODULE,
        "a.go": "package lib\n\nfunc A() int { return 1 }\n",
        "b.go": "package lib\n\nfunc B() int { return 2 }\n",
    })

    records = dead_code_records(
        tmp_path, [_target(tmp_path / "a.go"), _target(tmp_path / "b.go")]
    )

    assert [r["file"] for r in records] == [str(tmp_path / "a.go"), str(tmp_path / "b.go")]
    for record in records:
        assert record["metric"] == "dead_code"
        assert record["value"] == 1
        assert record["limit"] == 0
        assert record["pessimistic"] is True
        assert record["tool"] == "deadcode"


CRASHING_KNIP_STUB = "#!/bin/sh\necho 'Error: Cannot find module knip/dist/cli.js' >&2\nexit 2\n"


class TestOneToolFailingInAMixedChange:
    """A change touching Python and JS files runs vulture and
    knip in one measuring run."""

    @pytest.fixture
    def run_with_crashing_knip(self, tmp_path, monkeypatch):
        repo = make_repo(tmp_path, {
            "cart.py": "def unused_cart_total():\n    return 1\n",
            "web/package.json": '{"name": "checkout-web", "version": "1.0.0"}\n',
            "web/checkout.js": "module.exports = { checkout: 1 };\n",
        })
        bin_dir = tmp_path / "node_bin"
        bin_dir.mkdir()
        (bin_dir / "knip").write_text(CRASHING_KNIP_STUB)
        (bin_dir / "knip").chmod(0o755)
        monkeypatch.setattr(dead_code, "NODE_TOOLS_BIN", bin_dir)
        static_run = StaticRun(repo, "HEAD", None, {"cart.py": "python", "web/checkout.js": "js"})
        yield repo, static_run
        static_run.close()

    def test_keeps_the_vulture_findings_of_a_python_file_when_knip_crashes(self, run_with_crashing_knip):
        repo, static_run = run_with_crashing_knip

        records = static_run.dead_code_records_for(type_check_target(repo / "cart.py", "python"))

        assert [(record["name"], record["tool"]) for record in records] == [("unused_cart_total", "vulture")]

    def test_fails_a_js_file_with_the_knip_error_when_knip_crashes(self, run_with_crashing_knip):
        repo, static_run = run_with_crashing_knip

        with pytest.raises(ToolError, match="knip"):
            static_run.dead_code_records_for(type_check_target(repo / "web/checkout.js", "js"))


# Real knip 6.45.1 output when a package's cucumber.js config
# cannot load: an empty JSON report on stdout, the error on
# stderr, exit 2. Packages without that config report a finding.
KNIP_CRASHING_ON_CUCUMBER_CONFIG_STUB = """#!/bin/sh
if [ -f cucumber.js ]; then
  echo '{"issues":[]}'
  echo "ERROR: Error loading cucumber.js (Cannot find module 'dotenv')" >&2
  echo "ERROR: Please fix or visit https://knip.dev/reference/known-issues" >&2
  exit 2
fi
echo '{"issues":[{"file":"src/sku-mapper.ts","exports":[{"name":"unusedSkuMapper","line":3}]}]}'
"""


class TestKnipCrashingInOnePackageOfAMonorepo:
    """A change touching the core and uat packages, where knip
    cannot load uat's cucumber.js config."""

    @pytest.fixture
    def monorepo_run(self, tmp_path, monkeypatch):
        repo = make_repo(tmp_path, {
            "core/package.json": '{"name": "core", "version": "1.0.0"}\n',
            "core/src/sku-mapper.ts": "export const mapSku = 1;\n\nexport const unusedSkuMapper = 2;\n",
            "uat/package.json": '{"name": "uat", "version": "1.0.0"}\n',
            "uat/cucumber.js": "require('dotenv').config();\nmodule.exports = {};\n",
            "uat/src/sync-orders-steps.ts": "export const syncOrdersStep = 1;\n",
        })
        bin_dir = tmp_path / "node_bin"
        bin_dir.mkdir()
        (bin_dir / "knip").write_text(KNIP_CRASHING_ON_CUCUMBER_CONFIG_STUB)
        (bin_dir / "knip").chmod(0o755)
        monkeypatch.setattr(dead_code, "NODE_TOOLS_BIN", bin_dir)
        static_run = StaticRun(repo, "HEAD", None, {
            "core/src/sku-mapper.ts": "ts",
            "uat/src/sync-orders-steps.ts": "ts",
        })
        yield repo, static_run
        static_run.close()

    def test_keeps_the_real_findings_of_a_package_whose_knip_run_succeeded(self, monorepo_run):
        repo, static_run = monorepo_run

        records = static_run.dead_code_records_for(type_check_target(repo / "core/src/sku-mapper.ts", "ts"))

        assert [(record["name"], record["line"], record["tool"]) for record in records] == [
            ("unusedSkuMapper", 3, "knip"),
        ]
        assert "pessimistic" not in records[0]

    def test_fails_a_file_of_the_crashed_package_as_a_work_repo_harness_gap_naming_that_package(self, monorepo_run):
        repo, static_run = monorepo_run

        with pytest.raises(ToolError) as raised:
            static_run.dead_code_records_for(type_check_target(repo / "uat/src/sync-orders-steps.ts", "ts"))

        message = str(raised.value)
        assert "package uat" in message
        assert "work-repo harness gap" in message
        assert "Error loading cucumber.js (Cannot find module 'dotenv')" in message
        assert str(Path(static_run.tree()).resolve()) not in message
