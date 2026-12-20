import json
import re
import subprocess
from pathlib import Path


VIEWER_TEMPLATE = Path(__file__).resolve().parents[2] / "assets" / "viewer-template.html"
FIRST_DAY = "2026-11-28"
LAST_DAY = "2026-11-29"

RUN_VIEWER = """
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {script, data, hash, selectedDay, changedTool} = JSON.parse(readFileSync(0, 'utf8'));
const elements = new Map();
const getElementById = id => {
  if (!elements.has(id)) {
    const events = {};
    elements.set(id, {
      innerHTML: '', textContent: '', value: '', events,
      addEventListener(name, fn) { events[name] = fn; },
      querySelectorAll() { return []; },
      classList: {toggle() {}},
    });
  }
  return elements.get(id);
};
const location = {hash};
const context = {document: {getElementById}, window: {location, addEventListener() {}}};
runInNewContext(script.replace('__USAGE_DATA__', () => JSON.stringify(data)), context);
if (selectedDay !== null) context.selectDay(selectedDay);
if (changedTool !== null) getElementById('tool').events.change({target: {value: changedTool}});
process.stdout.write(JSON.stringify({elements: Object.fromEntries(elements), hash: location.hash}));
"""


def claude_day(**overrides):
    return {
        "coverage": "complete",
        "reconciliation": {"status": "ok"},
        "total": 60,
        "main_cost": 55,
        "subagent_cost": 5,
        "session_count": 2,
        "compactions": 1,
        "kpis": {"user_messages": 4, "interruptions": 0, "session_hours": 2},
        "tokens": {"output": 600},
        "by_family": {"Opus": 60},
        "by_subagent_type": {},
        "by_repo_class": {"work": {"cost": 60, "subagent_cost": 5, "user_messages": 4}},
        "by_skill": {},
        "by_skill_marginal": {},
        "top_sessions": [],
        "merged_prs": 2,
        "shipped_commits": 3,
        **overrides,
    }


def codex_day(**overrides):
    return {
        **claude_day(),
        "validation": {"status": "ok"},
        "pricing_complete": True,
        "message_coverage": "complete",
        "skill_coverage": "unavailable",
        "total": 20,
        "main_cost": 17,
        "subagent_cost": 3,
        "kpis": {"user_messages": 2, "interruptions": 0, "session_hours": 1},
        "by_family": {"GPT": 20},
        "by_repo_class": {"work": {"cost": 20, "subagent_cost": 3, "user_messages": 2}},
        **overrides,
    }


def rendered_viewer(*, hash_value, days, selected_day=None, changed_tool=None):
    template = VIEWER_TEMPLATE.read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    data = {
        "days": days,
        "ledger": {},
        "skill_caps": {},
        "pull_requests": [],
        "meta": {"generated_at": "test"},
    }
    request = {
        "script": script,
        "data": data,
        "hash": hash_value,
        "selectedDay": selected_day,
        "changedTool": changed_tool,
    }
    result = subprocess.run(
        ["node", "-e", RUN_VIEWER],
        input=json.dumps(request),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def assert_value(*, element, label, value):
    html = element["innerHTML"]
    assert f">{label}<" in html
    assert f">{value}<" in html


def test_all_adds_each_tool_and_counts_shared_delivery_once_on_a_verified_day():
    render = rendered_viewer(
        hash_value="#all",
        days={FIRST_DAY: claude_day(codex=codex_day())},
        selected_day=FIRST_DAY,
        changed_tool="codex",
    )
    elements = render["elements"]
    assert elements["tool"]["value"] == "all"
    assert_value(element=elements["totals"], label="Total", value="$80.00")
    assert "2 PR(s) merged" in elements["chart"]["innerHTML"]
    detail = elements["detail"]["innerHTML"]
    assert re.search(r"Claude Code.*\$60\.00", detail, re.DOTALL)
    assert re.search(r"Codex CLI.*\$20\.00", detail, re.DOTALL)
    assert render["hash"] == "codex"


def test_all_shows_recorded_spend_and_coverage_without_a_verified_combined_day():
    render = rendered_viewer(
        hash_value="#all",
        days={
            FIRST_DAY: claude_day(),
            LAST_DAY: claude_day(reconciliation={"status": "drift"}, codex=codex_day()),
        },
        selected_day=LAST_DAY,
    )
    elements = render["elements"]
    assert_value(element=elements["totals"], label="Recorded priced spend", value="$140.00")
    assert_value(element=elements["totals"], label="Total", value="Unavailable")
    assert "Recorded priced spend: $80.00" in elements["chart"]["innerHTML"]
    detail = elements["detail"]["innerHTML"]
    assert "token check drift" in detail
    assert "By model family" in detail


def test_codex_shows_verified_spend_and_recorded_skills_with_partial_message_coverage():
    recorded_codex = codex_day(
        message_coverage="partial",
        skill_coverage="partial",
        by_skill={"review": {"by_repo_class": {"work": {"invocations": 1, "sessions": 1}}}},
        by_skill_marginal={
            "review": {
                "dedicated_cost": 8,
                "mixed_cost_estimate": 0,
                "by_repo_class": {"work": {"cost": 8, "sessions": 1}},
            },
        },
    )
    render = rendered_viewer(
        hash_value="#codex",
        days={FIRST_DAY: claude_day(), LAST_DAY: claude_day(codex=recorded_codex)},
    )
    elements = render["elements"]
    assert_value(element=elements["totals"], label="Total", value="$20.00")
    assert_value(element=elements["totals"], label="User msgs", value="Unavailable")
    assert_value(
        element=elements["goals"], label="Spend per 7 days, tooling included", value="$140.00"
    )
    assert "Work hours per merged PR" in elements["goals"]["innerHTML"]
    assert "Does leaning on subagents help?" in elements["levertable"]["innerHTML"]
    assert "1 available" in elements["leverhint"]["textContent"]
    assert_value(element=elements["skilltable"], label="review", value="$8.00")
    assert "partial skill coverage" in elements["skillhint"]["textContent"].lower()


def test_codex_ranks_recorded_subagent_and_skill_spend_on_partially_priced_days():
    priced_codex = codex_day(by_subagent_type={"reviewer": {"cost": 3, "runs": 1}})
    partly_priced_codex = codex_day(
        pricing_complete=False,
        skill_coverage="partial",
        subagent_cost=7,
        by_subagent_type={"reviewer": {"cost": 7, "runs": 2, "unpriced_tokens": 500}},
        by_skill={"review": {"by_repo_class": {"work": {"invocations": 2, "sessions": 2}}}},
        by_skill_marginal={
            "review": {
                "dedicated_cost": 0,
                "mixed_cost_estimate": 8,
                "by_repo_class": {"work": {"cost": 8, "sessions": 2}},
            },
        },
    )
    render = rendered_viewer(
        hash_value="#codex",
        days={
            FIRST_DAY: claude_day(codex=priced_codex),
            LAST_DAY: claude_day(codex=partly_priced_codex),
        },
    )
    elements = render["elements"]
    assert re.search(r"reviewer<.*\$10\.00<.*500<", elements["subagenttable"]["innerHTML"])
    assert re.search(r"review<.*\$8\.00<.*\$4\.00<", elements["skilltable"]["innerHTML"])
    assert "partial" in elements["skillhint"]["textContent"].lower()
