import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_metrics_support import GIT_ENV, SCRIPTS_DIR, commit_all, head_of, make_repo


def test_selects_only_changed_and_related_tests_in_the_approved_workspace_and_class(tmp_path):
    paths = ['packages/api/src/cart.ts', 'packages/api/src/cart.spec.ts',
             'packages/api/src/payment.spec.ts', 'packages/api/src/unrelated.spec.ts',
             'packages/api/src/cart.e2e.spec.ts', 'packages/job/src/payment.spec.ts']
    repo = make_repo(tmp_path, {path: "import './cart'\n" for path in paths})
    base = head_of(repo)
    for index in (0, 2, 5):
        (repo / paths[index]).write_text('export const changed = 1;\n')
    commit_all(repo, 'change source and test files')
    command = [sys.executable, str(SCRIPTS_DIR / 'select-pr-jest-tests.py'), '--repo', str(repo),
               '--base', base, '--head', head_of(repo)]

    def selected(workspace, kind):
        result = subprocess.run([*command, '--workspace', workspace, '--kind', kind],
                                env=GIT_ENV, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        return set(result.stdout.splitlines())

    assert selected('packages/api', 'unit') == {paths[1], paths[2]}
    assert selected('packages/api', 'integration') == {paths[4]}
    assert selected('packages/job', 'integration') == set()
