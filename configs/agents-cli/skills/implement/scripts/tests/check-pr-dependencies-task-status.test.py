import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path


def test_should_read_real_task_statuses_around_a_fenced_sample(tmp_path):
    plan = tmp_path / "plan_dependency_guard.md"
    plan.write_text("""\
## Task Breakdown

### 1. [Done] Add the validators

```markdown
### 2. [Blocked] Example task quoted in the documentation
```

### 2. [Done] Wire the guard into the workflow
### 3. Review the resulting guard

## PR Breakdown

1. **PR-1** - Naming and validators. Tasks: 1, 2. Depends on: none.
""", encoding="utf-8")
    scripts = Path(__file__).resolve().parents[1]
    source = scripts / "check-pr-dependencies-ready.py"
    spec = importlib.util.spec_from_file_location("check-pr-dependencies-ready", source)
    assert spec is not None and isinstance(spec.loader, SourceFileLoader)
    code = spec.loader.get_code(spec.name)
    assert code is not None
    guard = importlib.util.module_from_spec(spec)
    checkout_scripts = scripts.parent if scripts.name == "mutants" else scripts
    guard.__file__ = str(checkout_scripts / source.name)
    exec(code, vars(guard))

    read_task_statuses = vars(guard)["read_task_statuses"]
    assert read_task_statuses(plan) == {"1": "Done", "2": "Done", "3": ""}
