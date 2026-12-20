import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_metrics_support import (
    SCRIPTS_DIR, commit_all, head_of, make_changed_repo, make_repo, run_measure_in_process,
)

sys.path.insert(0, str(SCRIPTS_DIR))
from quality_metrics.collection import CoverageRun
from quality_metrics.coverage_result import imported_lcov_hits
from quality_metrics.declaration import load_declaration
from quality_metrics.measuring import MeasureSetup, measure_files, measure_target
from quality_metrics.touched import Target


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

    result = run_measure_in_process(
        repo, declaration, '--source-only', '--diff', f'{base}...{head}',
        '--coverage-commit', head, '--coverage-lcov', str(report), '/ci/checkout',
    )

    payload = json.loads(result.stdout or '{}')
    coverage = {row['file']: row['value'] for row in payload.get('measurements', [])
                if row['metric'] == 'coverage'}
    assert coverage == {'src/cart.js': 100, 'src/shipping.js': None}, result.stderr
    assert payload['unmeasured_coverage_files'] == ['src/shipping.js']

    mismatch = run_measure_in_process(
        repo, declaration, '--source-only', '--diff', f'{base}...{head}',
        '--coverage-commit', base, '--coverage-lcov', str(report), '/ci/checkout',
    )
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

    result = run_measure_in_process(
        repo, declaration, '--source-only', '--diff', f'{base}...{head}',
        '--coverage-commit', head, '--coverage-lcov', str(report), 'core',
    )

    assert result.returncode == 0, result.stderr
    coverage = [row for row in json.loads(result.stdout)['measurements'] if row['metric'] == 'coverage']
    assert [(row['file'], row['value']) for row in coverage] == [('core/src/cart.js', 100)]


@pytest.mark.parametrize(('hits', 'expected', 'exit_code'), [(0, 0, 1), (1, 100, 0), (None, None, 1)])
def test_source_only_reports_coverage_for_changed_code_but_not_link_text(tmp_path, hits, expected, exit_code):
    source = 'def total(items):\n    amount = sum(items)\n    return 0\n'
    repo, base = make_changed_repo(
        tmp_path, {'cart.py': source}, {'cart.py': source.replace('return 0', 'return amount')},
        'change returned value and add alias', links=(('alias.py', 'cart.py'),),
    )
    head = head_of(repo)
    declaration = tmp_path / 'declaration.yaml'
    declaration.write_text(
        'excluded_paths: []\nper_unit: []\nlanguages:\n  python:\n    extensions: [.py]\n    metrics: [coverage, crap]\n'
    )
    report = tmp_path / 'lcov.info'
    report.write_text(f'SF:cart.py\nDA:1,1\nDA:3,{hits}\nend_of_record\n' if hits is not None else '')

    result = run_measure_in_process(
        repo, declaration, '--source-only', '--diff', f'{base}...{head}',
        '--coverage-commit', head, '--coverage-lcov', str(report), '/ci/checkout',
    )

    payload = json.loads(result.stdout)
    coverage = {row['file']: row for row in payload['measurements'] if row['metric'] == 'coverage'}
    assert coverage['alias.py']['value'] is None
    assert coverage['alias.py']['status'] == 'not applicable: symbolic link has no source lines'
    assert coverage['cart.py']['value'] == expected
    assert payload['unmeasured_coverage_files'] == (['cart.py'] if hits is None else [])
    assert not any(row['file'] == 'alias.py' and row['metric'] == 'crap' for row in payload['measurements'])
    assert result.returncode == exit_code, result.stderr


def test_imported_reports_merge_normalized_sources_and_discard_unusable_paths(tmp_path):
    absolute = tmp_path / 'absolute.info'
    absolute.write_text(
        'SF:/ci/checkout/src/cart.py\nDA:1,2\nend_of_record\n'
        'SF:src/cart.py\nDA:1,3\nDA:2,0\nend_of_record\n'
        'SF:src/empty.py\nend_of_record\n'
        'SF:/ci/checkout\nDA:1,7\nend_of_record\n'
        'SF:/outside/other.py\nDA:1,7\nend_of_record\n'
        'SF:../outside.py\nDA:1,7\nend_of_record\n'
    )
    relative = tmp_path / 'relative.info'
    relative.write_text('SF:cart.py\nDA:1,4\nend_of_record\n')

    assert imported_lcov_hits([(absolute, '/ci/checkout'), (relative, 'src')]) == {
        'src/cart.py': {1: 9, 2: 0},
    }


def python_declaration(tmp_path, metrics):
    path = tmp_path / 'declaration.yaml'
    path.write_text(
        'excluded_paths: []\nper_unit: []\nlanguages:\n  python:\n'
        f'    extensions: [.py]\n    metrics: [{", ".join(metrics)}]\n'
    )
    return load_declaration(path)


@pytest.mark.parametrize('pinned', [False, True])
@pytest.mark.parametrize('metrics', [('size', 'coverage'), ('coverage', 'size')])
def test_symlink_coverage_does_not_drop_other_measurements(tmp_path, monkeypatch, pinned, metrics):
    repo, _ = make_changed_repo(
        tmp_path, {'cart.py': 'amount = 1\n'}, {}, 'add symbolic link',
        links=(('alias.py', 'cart.py'),),
    )
    monkeypatch.chdir(repo)
    setup = MeasureSetup(
        python_declaration(tmp_path, metrics), 'batch-end', CoverageRun(repo), None,
        source_only=True, imported_coverage={'cart.py': {1: 1}},
    )

    measurements, unclaimed = measure_files(
        setup, {'cart.py': {1}, 'alias.py': {1}}, head_of(repo) if pinned else None,
    )

    assert unclaimed == []
    file_rows = {(row['file'], row['metric']): row for row in measurements if row['scope'] == 'file'}
    assert {key: row['value'] for key, row in file_rows.items()} == {
        ('cart.py', 'coverage'): 100, ('cart.py', 'size'): 1,
        ('alias.py', 'coverage'): None, ('alias.py', 'size'): 1,
    }
    assert file_rows['alias.py', 'coverage']['status'] == 'not applicable: symbolic link has no source lines'


@pytest.mark.parametrize(('metrics', 'imported'), [
    (('coverage',), None),
    (('crap',), {}),
])
def test_source_only_link_omits_coverage_without_report_or_coverage_metric(tmp_path, metrics, imported):
    setup = MeasureSetup(
        python_declaration(tmp_path, metrics), 'batch-end', None, None,
        source_only=True, imported_coverage=imported, symbolic_links=frozenset({'alias.py'}),
    )
    target = Target(tmp_path / 'alias.py', 'python', {1}, repo_path='alias.py')

    assert measure_target(setup, target) == []


def test_full_measurement_reports_link_coverage_as_inapplicable_without_imported_report(tmp_path):
    setup = MeasureSetup(
        python_declaration(tmp_path, ('coverage',)), 'batch-end', None, None,
        symbolic_links=frozenset({'alias.py'}),
    )
    target = Target(Path('alias.py'), 'python', {1}, repo_path='alias.py')

    rows = measure_target(setup, target)

    assert [(row['file'], row['metric'], row['value'], row['status']) for row in rows] == [
        ('alias.py', 'coverage', None, 'not applicable: symbolic link has no source lines'),
    ]
