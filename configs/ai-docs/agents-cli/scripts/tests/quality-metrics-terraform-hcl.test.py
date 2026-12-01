import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SHIPPED_DECLARATION, make_repo, run_measure


def test_terraform_configuration_and_variables_report_an_exact_token_clone(tmp_path):
    configuration = "terraform/locals.tf"
    variables = "terraform/qa.tfvars"
    tags = """\
    application = "integrator"
    environment = "qa"
    owner       = "engineering"
    component   = "routing"
    managed_by  = "terraform"
"""
    repo = make_repo(tmp_path, {
        configuration: 'locals {\n  tags = {\n' + tags + '  }\n}\n',
        variables: 'deployment_tags = {\n' + tags + '}\n',
    })

    result = run_measure(repo, SHIPPED_DECLARATION, "--files", configuration, variables)

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["unclaimed_files"] == []
    assert {
        (record["metric"], record["file"], record["other_file"], record["value"])
        for record in report["duplication_candidates"]
    } == {
        ("code_duplication", configuration, variables, 1.0),
        ("code_duplication", variables, configuration, 1.0),
    }
