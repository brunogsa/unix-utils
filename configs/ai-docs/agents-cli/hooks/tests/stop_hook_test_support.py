import json


def reason_of(result):
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    return decision["reason"]


def assert_silent(result):
    assert (result.returncode, result.stdout) == (0, ""), result.stderr
