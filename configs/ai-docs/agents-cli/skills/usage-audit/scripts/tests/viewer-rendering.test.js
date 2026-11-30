const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');

const template = readFileSync(join(__dirname, '../../assets/viewer-template.html'), 'utf8');
const script = template.split('<script>')[1].split('</script>')[0];
const firstDay = '2026-11-28';
const lastDay = '2026-11-29';

function claude(overrides = {}) {
  return {
    coverage: 'complete',
    reconciliation: {status: 'ok'},
    total: 60,
    main_cost: 55,
    subagent_cost: 5,
    session_count: 2,
    compactions: 1,
    kpis: {user_messages: 4, interruptions: 0, session_hours: 2},
    tokens: {output: 600},
    by_family: {Opus: 60},
    by_subagent_type: {},
    by_repo_class: {work: {cost: 60, subagent_cost: 5, user_messages: 4}},
    by_skill: {},
    by_skill_marginal: {},
    top_sessions: [],
    merged_prs: 2,
    shipped_commits: 3,
    ...overrides,
  };
}

function codex(overrides = {}) {
  return {
    ...claude(),
    validation: {status: 'ok'},
    pricing_complete: true,
    message_coverage: 'complete',
    skill_coverage: 'unavailable',
    total: 20,
    main_cost: 17,
    subagent_cost: 3,
    kpis: {user_messages: 2, interruptions: 0, session_hours: 1},
    by_family: {GPT: 20},
    by_repo_class: {work: {cost: 20, subagent_cost: 3, user_messages: 2}},
    ...overrides,
  };
}

function render(hash, days) {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) {
      const events = {};
      elements.set(id, {
        innerHTML: '',
        textContent: '',
        value: '',
        events,
        addEventListener(name, fn) { events[name] = fn; },
        querySelectorAll() { return []; },
        classList: {toggle() {}},
      });
    }
    return elements.get(id);
  };
  const location = {hash};
  const context = {document: {getElementById: element}, window: {location, addEventListener() {}}};
  const data = {days, ledger: {}, skill_caps: {}, pull_requests: [], meta: {generated_at: 'test'}};
  runInNewContext(script.replace('__USAGE_DATA__', () => JSON.stringify(data)), context);
  return {element, location, context};
}

function hasValue({innerHTML}, label, value) {
  assert.ok(innerHTML.includes(`>${label}<`), `Missing ${label} in ${innerHTML}`);
  assert.ok(innerHTML.includes(`>${value}<`), `Missing ${value} in ${innerHTML}`);
}

test('all adds each tool and counts shared delivery once on a verified day', () => {
  const {element, context, location} = render('#all', {
    [firstDay]: claude({codex: codex()}),
  });
  assert.equal(element('tool').value, 'all');
  hasValue(element('totals'), 'Total', '$80.00');
  assert.match(element('chart').innerHTML, /2 PR\(s\) merged/);
  context.selectDay(firstDay);
  assert.match(element('detail').innerHTML, /Claude Code.*\$60\.00/s);
  assert.match(element('detail').innerHTML, /Codex CLI.*\$20\.00/s);
  element('tool').events.change({target: {value: 'codex'}});
  assert.equal(location.hash, 'codex');
});

test('all shows recorded spend and source coverage when there is no verified combined day', () => {
  const {element, context} = render('#all', {
    [firstDay]: claude(),
    [lastDay]: claude({reconciliation: {status: 'drift'}, codex: codex()}),
  });
  hasValue(element('totals'), 'Recorded priced spend', '$140.00');
  hasValue(element('totals'), 'Total', 'Unavailable');
  assert.match(element('chart').innerHTML, /Recorded priced spend: \$80\.00/);
  context.selectDay(lastDay);
  assert.match(element('detail').innerHTML, /token check drift/);
  assert.match(element('detail').innerHTML, /By model family/);
});

test('Codex shows verified spend, recorded skills, and shared sections with partial message coverage', () => {
  const {element} = render('#codex', {
    [firstDay]: claude(),
    [lastDay]: claude({codex: codex({
      message_coverage: 'partial',
      skill_coverage: 'partial',
      by_skill: {review: {by_repo_class: {work: {invocations: 1, sessions: 1}}}},
      by_skill_marginal: {review: {
        dedicated_cost: 8, mixed_cost_estimate: 0, by_repo_class: {work: {cost: 8, sessions: 1}},
      }},
    })}),
  });
  hasValue(element('totals'), 'Total', '$20.00');
  hasValue(element('totals'), 'User msgs', 'Unavailable');
  hasValue(element('goals'), 'Spend per 7 days, tooling included', '$140.00');
  assert.match(element('goals').innerHTML, /Work hours per merged PR/);
  assert.match(element('levertable').innerHTML, /Does leaning on subagents help\?/);
  assert.match(element('leverhint').textContent, /1 available/);
  hasValue(element('skilltable'), 'review', '$8.00');
  assert.match(element('skillhint').textContent, /partial skill coverage/i);
});

test('Codex ranks recorded subagent and skill spend even on days with some unpriced usage', () => {
  const {element} = render('#codex', {
    [firstDay]: claude({codex: codex({
      subagent_cost: 3,
      by_subagent_type: {reviewer: {cost: 3, runs: 1}},
    })}),
    [lastDay]: claude({codex: codex({
      pricing_complete: false,
      skill_coverage: 'partial',
      subagent_cost: 7,
      by_subagent_type: {reviewer: {cost: 7, runs: 2, unpriced_tokens: 500}},
      by_skill: {review: {by_repo_class: {work: {invocations: 2, sessions: 2}}}},
      by_skill_marginal: {review: {
        dedicated_cost: 0, mixed_cost_estimate: 8, by_repo_class: {work: {cost: 8, sessions: 2}},
      }},
    })}),
  });
  assert.match(element('subagenttable').innerHTML, /reviewer<.*\$10\.00<.*500</);
  assert.match(element('skilltable').innerHTML, /review<.*\$8\.00<.*\$4\.00</);
  assert.match(element('skillhint').textContent, /partial/i);
});
