import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_metrics_support import commit_all, head_of, make_repo, run_measure


def test_source_only_import_measures_only_files_present_in_pinned_report(tmp_path):
    initial = 'export const amount = 0;\n'
    repo = make_repo(tmp_path, {f'src/{name}.js': initial for name in ['cart', 'shipping']})
    base = head_of(repo)
    for path in (repo / 'src').iterdir():
        path.write_text(path.read_text().replace('0', '1'))
    commit_all(repo, 'change both sources')
    head = head_of(repo)
    declaration = tmp_path / 'declaration.yaml'
    declaration.write_text('excluded_paths: []\nper_unit: []\nlanguages:\n  js:\n    extensions: [.js]\n    metrics: [coverage]\n')
    report = tmp_path / 'lcov.info'
    report.write_text('SF:/ci/checkout/src/cart.js\nDA:1,1\nend_of_record\n')

    result = run_measure(repo, declaration, '--source-only', '--diff', f'{base}...{head}',
                         '--coverage-commit', head, '--coverage-lcov', str(report), '/ci/checkout')

    payload = json.loads(result.stdout or '{}')
    coverage = {row['file']: row['value'] for row in payload.get('measurements', [])
                if row['metric'] == 'coverage'}
    assert coverage == {'src/cart.js': 100, 'src/shipping.js': None}, result.stderr
    assert payload['unmeasured_coverage_files'] == ['src/shipping.js']

    mismatch = run_measure(repo, declaration, '--source-only', '--diff', f'{base}...{head}',
                           '--coverage-commit', base, '--coverage-lcov', str(report), '/ci/checkout')
    assert mismatch.returncode == 2
    assert 'must match the full reviewed SHA' in mismatch.stderr


def test_source_only_import_maps_workspace_relative_coverage(tmp_path):
    repo = make_repo(tmp_path, {'core/src/cart.js': 'export const amount = 0;\n'})
    base = head_of(repo)
    (repo / 'core/src/cart.js').write_text('export const amount = 1;\n')
    commit_all(repo, 'change cart')
    head = head_of(repo)
    declaration = tmp_path / 'declaration.yaml'
    declaration.write_text('excluded_paths: []\nper_unit: []\nlanguages:\n  js:\n    extensions: [.js]\n    metrics: [coverage]\n')
    report = tmp_path / 'lcov.info'
    report.write_text('SF:src/cart.js\nDA:1,1\nend_of_record\n')

    result = run_measure(repo, declaration, '--source-only', '--diff', f'{base}...{head}',
                         '--coverage-commit', head, '--coverage-lcov', str(report), 'core')

    assert result.returncode == 0, result.stderr
    coverage = [row for row in json.loads(result.stdout)['measurements'] if row['metric'] == 'coverage']
    assert [(row['file'], row['value']) for row in coverage] == [('core/src/cart.js', 100)]


@pytest.mark.parametrize(('hits', 'expected', 'exit_code'), [(0, 0, 1), (1, 100, 0), (None, None, 1)])
def test_source_only_reports_coverage_for_changed_code_but_not_link_text(tmp_path, hits, expected, exit_code):
    repo = make_repo(tmp_path, {'cart.py': 'def total(items):\n    amount = sum(items)\n    return 0\n'})
    base = head_of(repo)
    cart = repo / 'cart.py'
    cart.write_text(cart.read_text().replace('return 0', 'return amount'))
    (repo / 'alias.py').symlink_to('cart.py')
    commit_all(repo, 'change returned value and add alias')
    head = head_of(repo)
    declaration = tmp_path / 'declaration.yaml'
    declaration.write_text(
        'excluded_paths: []\nper_unit: []\nlanguages:\n  python:\n    extensions: [.py]\n    metrics: [coverage, crap]\n'
    )
    report = tmp_path / 'lcov.info'
    report.write_text(f'SF:cart.py\nDA:1,1\nDA:3,{hits}\nend_of_record\n' if hits is not None else '')

    result = run_measure(repo, declaration, '--source-only', '--diff', f'{base}...{head}',
                         '--coverage-commit', head, '--coverage-lcov', str(report), '/ci/checkout')

    payload = json.loads(result.stdout)
    coverage = {row['file']: row for row in payload['measurements'] if row['metric'] == 'coverage'}
    assert coverage['alias.py']['value'] is None
    assert coverage['alias.py']['status'] == 'not applicable: symbolic link has no source lines'
    assert coverage['cart.py']['value'] == expected
    assert payload['unmeasured_coverage_files'] == (['cart.py'] if hits is None else [])
    assert not any(row['file'] == 'alias.py' and row['metric'] == 'crap' for row in payload['measurements'])
    assert result.returncode == exit_code, result.stderr
