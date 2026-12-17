import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOOK = Path(__file__).resolve().parent.parent / "check-new-typescript-casts.py"
ESLINT_OVERRIDE_VARIABLE = "TYPE_CAST_GUARD_ESLINT"
LOCAL_NODE_MODULES = HOOK.parent.parent / "scripts" / "quality_metrics" / "node_tools" / "node_modules"


def load_tool_paths():
    path = HOOK.parent / "lib" / "installed_tool_paths.py"
    spec = importlib.util.spec_from_file_location("installed_tool_paths", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DEFAULT_ESLINT = load_tool_paths().installed_path(LOCAL_NODE_MODULES) / ".bin" / "eslint"
HAS_ESLINT = bool(os.environ.get(ESLINT_OVERRIDE_VARIABLE)) or DEFAULT_ESLINT.is_file()
HOOK_TIMEOUT_SECONDS = 60
CRASH_MESSAGE = "simulated crash reading the call"

ORDER_SERVICE = (
    "interface Order {\n"
    "  id: string;\n"
    "}\n"
    "\n"
    "export function loadOrder(raw: unknown): Order {\n"
    "  return parseOrder(raw);\n"
    "}\n"
)


def run_hook(payload, env_overrides=None, hook=HOOK):
    env = dict(os.environ, **(env_overrides or {}))
    return subprocess.run(
        [sys.executable, str(hook)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=HOOK_TIMEOUT_SECONDS,
        env=env,
    )


def decision(result):
    """Return the parsed decision object, or None when the hook
    stayed silent."""
    assert result.returncode == 0, result.stderr
    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)["hookSpecificOutput"]


def edit_payload(path, old, new, **extra):
    return {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(path), "old_string": old, "new_string": new},
        **extra,
    }


def write_payload(path, content):
    return {"tool_name": "Write", "tool_input": {"file_path": str(path), "content": content}}


def codex_patch_payload(cwd, patch):
    return {
        "turn_id": "turn-7f3a",
        "cwd": str(cwd),
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    }


class TypeCastGuardTestCase(unittest.TestCase):
    run_hook = staticmethod(run_hook)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def write_file(self, name, text):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def assert_allowed(self, payload, env_overrides=None):
        result = self.run_hook(payload, env_overrides)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def assert_denied(self, payload, env_overrides=None):
        out = decision(self.run_hook(payload, env_overrides))
        assert out is not None, "expected a deny decision"
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertEqual(out["permissionDecision"], "deny")
        return out["permissionDecisionReason"]

    def assert_edit_denied(self, name, old, new):
        path = self.write_file(name, ORDER_SERVICE)
        return self.assert_denied(edit_payload(path, old, new))


class DeniedCastsTestCase(TypeCastGuardTestCase):
    @unittest.skipUnless(
        HAS_ESLINT, "the line number needs the pinned ESLint from `npm ci` in quality_metrics/node_tools"
    )
    def test_should_deny_an_edit_that_adds_an_as_cast_naming_its_count_and_line(self):
        reason = self.assert_edit_denied(
            "order-service.ts", "  return parseOrder(raw);", "  return raw as Order;")

        self.assertIn("1 new type cast", reason)
        self.assertIn("line 6", reason)

    def test_should_name_the_fixes_and_the_banned_workarounds_in_the_deny_reason(self):
        reason = self.assert_edit_denied(
            "order-service.ts", "  return parseOrder(raw);", "  return raw as Order;")

        for fix in ("type guard", "zod", "annotate", "generic", "satisfies"):
            self.assertIn(fix, reason)
        for workaround in ("any", "@ts-ignore", "@ts-expect-error", "eslint-disable", "Bash"):
            self.assertIn(workaround, reason)

    def test_should_deny_a_cast_added_to_a_spec_file(self):
        self.assert_edit_denied(
            "order-service.spec.ts", "  return parseOrder(raw);", "  return raw as Order;")

    def test_should_deny_a_cast_added_to_a_tsx_test_file(self):
        self.assert_edit_denied(
            "order-card.test.tsx", "  return parseOrder(raw);", "  return raw as Order;")

    def test_should_deny_a_write_that_creates_a_ts_file_with_a_cast(self):
        self.assert_denied(write_payload(
            self.tmp / "invoice.ts", "export const total = (input as Invoice).total;\n"))

    def test_should_deny_an_angle_bracket_cast(self):
        self.assert_edit_denied(
            "order-service.ts", "  return parseOrder(raw);", "  return <Order>raw;")

    def test_should_deny_a_double_cast_through_unknown(self):
        self.assert_edit_denied(
            "order-service.ts", "  return parseOrder(raw);", "  return raw as unknown as Order;")

    def test_should_deny_a_multi_edit_whose_second_edit_adds_a_cast(self):
        path = self.write_file("order-service.ts", ORDER_SERVICE)

        self.assert_denied({
            "tool_name": "MultiEdit",
            "tool_input": {
                "file_path": str(path),
                "edits": [
                    {"old_string": "  id: string;", "new_string": "  id: string;\n  total: number;"},
                    {"old_string": "  return parseOrder(raw);", "new_string": "  return raw as Order;"},
                ],
            },
        })

    def test_should_deny_a_cast_from_a_subagent_edit(self):
        path = self.write_file("order-service.ts", ORDER_SERVICE)

        self.assert_denied(edit_payload(
            path, "  return parseOrder(raw);", "  return raw as Order;",
            agent_id="a1b2c3d4e5f6", agent_type="tdd-coder"))


class AllowedCodeTestCase(TypeCastGuardTestCase):
    def test_should_allow_as_const(self):
        self.assert_allowed(write_payload(
            self.tmp / "statuses.ts", "export const STATUSES = ['open', 'paid'] as const;\n"))

    def test_should_allow_satisfies(self):
        self.assert_allowed(write_payload(
            self.tmp / "config.ts",
            "interface Config { port: number }\n"
            "export const config = { port: 8080 } satisfies Config;\n"))

    def test_should_allow_as_inside_a_string_or_a_comment(self):
        self.assert_allowed(write_payload(
            self.tmp / "labels.ts",
            "// keep raw as Order until the parser lands\n"
            "export const label = 'treat a as b';\n"
            "export const hint = `cast x as Y`;\n"))

    def test_should_allow_a_generic_function_call(self):
        self.assert_allowed(write_payload(
            self.tmp / "orders.ts",
            "declare function fetchAll<T>(url: string): T[];\n"
            "export const orders = fetchAll<Order>('/orders');\n"))

    def test_should_not_start_eslint_for_an_edit_that_adds_no_cast_token(self):
        marker = self.tmp / "eslint-ran"
        stub = self.tmp / "stub-eslint"
        stub.write_text(f"#!/bin/sh\ntouch {marker}\necho '[]'\n", encoding="utf-8")
        stub.chmod(0o755)
        path = self.write_file(
            "order-list.ts", "export const names: Array<string> = [];\nexport const size = 1;\n")

        self.assert_allowed(
            edit_payload(path, "size = 1;", "size = 1 + 0;"),
            env_overrides={ESLINT_OVERRIDE_VARIABLE: str(stub)})

        self.assertFalse(marker.exists(), "ESLint ran for an edit with no new cast token")

    def test_should_start_eslint_when_an_edit_joins_existing_text_into_a_cast_token(self):
        marker = self.tmp / "eslint-ran"
        stub = self.tmp / "stub-eslint"
        stub.write_text(f"#!/bin/sh\ntouch {marker}\necho '[]'\n", encoding="utf-8")
        stub.chmod(0o755)
        path = self.write_file("joined.ts", 'export const note = "x a" + "s y";\n')

        self.assert_allowed(
            edit_payload(path, '" + "', ""),
            env_overrides={ESLINT_OVERRIDE_VARIABLE: str(stub)})

        self.assertTrue(marker.exists(), "ESLint skipped an edit whose result gains a cast token")

    def test_should_start_eslint_when_one_edit_adds_a_cast_and_another_removes_one(self):
        marker = self.tmp / "eslint-ran"
        stub = self.tmp / "stub-eslint"
        stub.write_text(f"#!/bin/sh\ntouch {marker}\necho '[]'\n", encoding="utf-8")
        stub.chmod(0o755)
        path = self.write_file(
            "swap.ts", "export const a = y as U;\nexport const b = 1;\n")

        self.assert_allowed(
            {
                "tool_name": "MultiEdit",
                "tool_input": {
                    "file_path": str(path),
                    "edits": [
                        {"old_string": "y as U", "new_string": "y"},
                        {"old_string": "b = 1", "new_string": "b = x as T"},
                    ],
                },
            },
            env_overrides={ESLINT_OVERRIDE_VARIABLE: str(stub)})

        self.assertTrue(marker.exists(), "ESLint skipped an edit that adds a cast beside a removed one")

    def test_should_allow_an_edit_that_removes_a_cast(self):
        path = self.write_file("order-service.ts", ORDER_SERVICE.replace(
            "parseOrder(raw)", "raw as Order"))

        self.assert_allowed(edit_payload(path, "  return raw as Order;", "  return parseOrder(raw);"))

    def test_should_allow_an_edit_elsewhere_in_a_file_that_already_holds_casts(self):
        path = self.write_file("order-service.ts", ORDER_SERVICE.replace(
            "parseOrder(raw)", "raw as Order"))

        self.assert_allowed(edit_payload(path, "  id: string;", "  id: string;\n  total: number;"))

    def test_should_allow_a_cast_in_a_javascript_file(self):
        self.assert_allowed(write_payload(self.tmp / "legacy.js", "const a = b as string;\n"))


class CodexApplyPatchTestCase(TypeCastGuardTestCase):
    def test_should_deny_a_single_hunk_patch_that_adds_a_cast_to_a_relative_path(self):
        self.write_file("order-service.ts", ORDER_SERVICE)
        patch = (
            "*** Begin Patch\n"
            "*** Update File: order-service.ts\n"
            "@@\n"
            " export function loadOrder(raw: unknown): Order {\n"
            "-  return parseOrder(raw);\n"
            "+  return raw as Order;\n"
            " }\n"
            "*** End Patch\n"
        )

        self.assert_denied(codex_patch_payload(self.tmp, patch))

    def test_should_deny_a_multi_hunk_patch_that_adds_a_cast_in_its_second_hunk(self):
        self.write_file("order-service.ts", ORDER_SERVICE)
        patch = (
            "*** Begin Patch\n"
            "*** Update File: order-service.ts\n"
            "@@\n"
            " interface Order {\n"
            "-  id: string;\n"
            "+  id: string;\n"
            "+  total: number;\n"
            "@@\n"
            " export function loadOrder(raw: unknown): Order {\n"
            "-  return parseOrder(raw);\n"
            "+  return raw as Order;\n"
            " }\n"
            "*** End Patch\n"
        )

        self.assert_denied(codex_patch_payload(self.tmp, patch))

    def test_should_deny_a_codex_patch_when_the_guard_crashes(self):
        hooks = self.tmp / "hooks"
        (hooks / "lib").mkdir(parents=True)
        shutil.copy(HOOK, hooks / HOOK.name)
        adapter = HOOK.parent / "lib" / "hook_vendor_adapter.py"
        crashing = adapter.read_text(encoding="utf-8") + (
            "\n\ndef _crash(self):\n"
            f"    raise RuntimeError({CRASH_MESSAGE!r})\n"
            "\n\nHookCall.edit_calls = _crash\n"
        )
        (hooks / "lib" / adapter.name).write_text(crashing, encoding="utf-8")
        shutil.copy(HOOK.parent / "lib" / "codex_apply_patch.py", hooks / "lib")
        shutil.copy(HOOK.parent / "lib" / "lib_modules.py", hooks / "lib")
        shutil.copy(HOOK.parent / "lib" / "eslint_flat_config.py", hooks / "lib")
        patch = "*** Begin Patch\n*** Add File: a.ts\n+export const a = 1;\n*** End Patch\n"

        out = decision(run_hook(codex_patch_payload(self.tmp, patch), hook=hooks / HOOK.name))

        assert out is not None, "expected a deny decision"
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn(CRASH_MESSAGE, out["permissionDecisionReason"])


class TextScanFallbackTestCase(TypeCastGuardTestCase):
    @staticmethod
    def run_hook(payload, env_overrides=None):
        stdin = io.StringIO(json.dumps(payload))
        stdout = io.StringIO()
        stderr = io.StringIO()
        spec = importlib.util.spec_from_file_location("hooks.check-new-typescript-casts", HOOK)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        with (
            mock.patch.object(sys, "path", [str(HOOK.parent), *sys.path]),
            mock.patch.object(sys, "stdin", stdin),
            mock.patch.object(sys, "stdout", stdout),
            mock.patch.object(sys, "stderr", stderr),
            mock.patch.dict(os.environ, env_overrides or {}),
        ):
            spec.loader.exec_module(module)
            exit_code = module.main() or 0
        return subprocess.CompletedProcess([str(HOOK)], exit_code, stdout.getvalue(), stderr.getvalue())

    def test_should_deny_a_cast_in_code_eslint_cannot_parse(self):
        reason = self.assert_denied(write_payload(
            self.tmp / "broken.ts", "export const a = b as string;\nfunction (\n"))

        self.assertIn("text scan", reason)

    def test_should_deny_a_cast_when_the_eslint_binary_is_missing(self):
        reason = self.assert_denied(
            write_payload(self.tmp / "invoice.ts", "export const total = (input as Invoice).total;\n"),
            env_overrides={ESLINT_OVERRIDE_VARIABLE: str(self.tmp / "no-such-eslint")})

        self.assertIn("text scan", reason)

    def test_should_allow_a_generic_call_when_the_eslint_binary_is_missing(self):
        self.assert_allowed(
            write_payload(
                self.tmp / "orders.ts",
                "import { fetchAll as loadAll } from './api';\n"
                "export const orders = loadAll<Order>('/orders');\n"
                "export const STATUSES = ['open'] as const;\n"),
            env_overrides={ESLINT_OVERRIDE_VARIABLE: str(self.tmp / "no-such-eslint")})


def test_eslint_runs_the_cast_rule_with_inline_configuration_disabled(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(HOOK.parent))
    spec = importlib.util.spec_from_file_location("hooks.check-new-typescript-casts", HOOK)
    assert spec is not None and spec.loader is not None
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)

    node_tools = tmp_path / "node-tools"
    config_path = tmp_path / "eslint.config.mjs"
    source_path = tmp_path / "invoice.ts"
    source = "export const invoice = input as Invoice;\n"
    rule = "@typescript-eslint/consistent-type-assertions"
    message = {"ruleId": rule, "line": 1}
    response = subprocess.CompletedProcess([], 1, json.dumps([{"messages": [message]}]))
    monkeypatch.delenv(ESLINT_OVERRIDE_VARIABLE, raising=False)
    monkeypatch.setattr(hook, "installed_node_tools", lambda: node_tools)

    config = mock.MagicMock()
    config.return_value.__enter__.return_value = config_path
    monkeypatch.setattr(hook, "eslint_flat_config", config)
    run = mock.Mock(return_value=response)
    monkeypatch.setattr(hook.subprocess, "run", run)

    assert hook.eslint_messages(source, source_path) == [message]
    config.assert_called_once_with(rule=rule, node_tools=node_tools)
    command = [
        str(node_tools / "node_modules" / ".bin" / "eslint"),
        "-c", str(config_path), "--no-inline-config", "-f", "json",
        "--stdin", "--stdin-filename", str(source_path),
    ]
    run.assert_called_once_with(
        command, input=source, capture_output=True, text=True, cwd="/", timeout=20,
    )


if __name__ == "__main__":
    unittest.main()
