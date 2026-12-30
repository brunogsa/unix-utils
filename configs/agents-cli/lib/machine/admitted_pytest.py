from pathlib import Path

import pytest


class Guard:
    def pytest_configure(self, config):
        expected = str(Path.cwd() / "conftest.py")
        hooks = config.pluginmanager.hook.pytest_cmdline_main.get_hookimpls()
        has_admission = any(hook.plugin_name == expected for hook in hooks)
        if not has_admission:
            raise pytest.UsageError(f"Worker admission requires the pytest hook in {expected}")


if __name__ == "__main__":
    raise SystemExit(pytest.main(plugins=[Guard()]))
