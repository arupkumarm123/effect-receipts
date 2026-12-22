// Conformance runner. Usage: node run.mjs [--first-run]
// For every case it writes a copy WITHOUT `expected` to a temporary file and runs the
// consumer on that copy as a separate process, so `expected` cannot reach the consumer.
import { readFileSync, readdirSync, writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join, resolve } from 'node:path';
import { validate, schemaFor } from './consumer.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const CORPUS = resolve(HERE, '..', '..', 'corpus');
const TMP = join(HERE, 'tmp');
const CONSUMER = join(HERE, 'consumer.mjs');
mkdirSync(TMP, { recursive: true });

let seq = 0;
function runDoc(doc) {
  const f = join(TMP, `in-${process.pid}-${seq++}.json`);
  writeFileSync(f, typeof doc === 'string' ? doc : JSON.stringify(doc));
  const p = spawnSync(process.execPath, [CONSUMER, f], { encoding: 'utf8' });
  rmSync(f);
  return { code: p.status, stdout: p.stdout, stderr: p.stderr.trim() };
}

// Acceptance item 1 and 4: every member of expected appears with the same value,
// type-sensitive, lists by position and length. Returns a list of differences.
function diff(exp, got, path = '') {
  if (Array.isArray(exp)) {
    if (!Array.isArray(got)) return [`${path}: expected a list, got ${JSON.stringify(got)}`];
    if (exp.length !== got.length) return [`${path}: expected ${exp.length} entries, got ${got.length}: ${JSON.stringify(got)}`];
    return exp.flatMap((e, i) => diff(e, got[i], `${path}[${i}]`));
  }
  if (exp !== null && typeof exp === 'object') {
    if (got === null || typeof got !== 'object' || Array.isArray(got)) return [`${path}: expected an object, got ${JSON.stringify(got)}`];
    return Object.keys(exp).flatMap((k) => (Object.prototype.hasOwnProperty.call(got, k)
      ? diff(exp[k], got[k], `${path}.${k}`) : [`${path}.${k}: absent, expected ${JSON.stringify(exp[k])}`]));
  }
  return exp === got ? [] : [`${path}: expected ${JSON.stringify(exp)}, got ${JSON.stringify(got)}`];
}

function check(input, expected) {
  const r = runDoc(input);
  if (r.code !== 0) return [`exit ${r.code}: ${r.stderr}`];
  const ans = JSON.parse(r.stdout);
  const d = diff(expected, ans);
  const se = validate(schemaFor('answer.v2'), ans);
  if (se) d.push('answer does not match answer.v2: ' + se);
  return d;
}

const files = readdirSync(CORPUS).filter((f) => f.endsWith('.json')).sort();
const rows = [];
let fails = 0;
for (const f of files) {
  const full = JSON.parse(readFileSync(join(CORPUS, f), 'utf8'));
  const { expected, ...input } = full; // only the runner sees `expected`
  const plain = check(input, expected);
  const reversed = check({ ...input, records: [...input.records].reverse() }, expected);
  const doubled = check({ ...input, records: [...input.records, ...input.records] }, expected);
  rows.push({ f, plain, reversed, doubled });
  for (const [name, d] of [['plain', plain], ['reversed', reversed], ['doubled', doubled]]) {
    if (d.length) { fails++; console.log(`FAIL ${f} [${name}]\n    ` + d.join('\n    ')); }
  }
}
const mark = (d) => (d.length ? 'FAIL' : 'pass');
console.log('\n| Case | Plain | Reversed | Doubled |\n| --- | --- | --- | --- |');
for (const r of rows) console.log(`| ${r.f.replace('.json', '')} | ${mark(r.plain)} | ${mark(r.reversed)} | ${mark(r.doubled)} |`);
const count = (k) => rows.filter((r) => r[k].length === 0).length;
console.log(`\nplain ${count('plain')}/${rows.length}, reversed ${count('reversed')}/${rows.length}, doubled ${count('doubled')}/${rows.length}`);

// Acceptance item 3: malformed input gives no answer and exit 2.
const load = (f) => { const { expected, ...input } = JSON.parse(readFileSync(join(CORPUS, f), 'utf8')); return input; };
const clone = (v) => JSON.parse(JSON.stringify(v));
const firstReceipt = (d) => d.records.find((r) => r.type.startsWith('effect-receipt'));
const mal = [];
const add = (name, base, mutate) => { const d = clone(load(base)); const out = mutate(d); mal.push([name, out === undefined ? d : out]); };
const L = '02-receipts-on-each-movement.json', N = 'B01-native-aggregate.json', B = '13-batch-commit.json', E = '08-empty-lookup-settled.json';
add('legacy receipt, atomic removed', L, (d) => { delete firstReceipt(d).atomic; });
add('legacy receipt, unknown member', L, (d) => { firstReceipt(d).note = 'x'; });
add('legacy receipt, both operation and batch', B, (d) => { firstReceipt(d).operation = { id: 'op', revision: 1 }; });
add('native receipt, atomic removed', N, (d) => { delete firstReceipt(d).atomic; });
add('native receipt, unknown member', N, (d) => { firstReceipt(d).note = 'x'; });
add('native receipt, both operation and batch', N, (d) => { const r = firstReceipt(d); r.batch = { operations: [r.operation, { ...r.operation, id: 'other' }] }; });
add('receipt with neither operation nor batch', L, (d) => { delete firstReceipt(d).operation; });
add('native receipt, availableAt before occurredAt', N, (d) => { firstReceipt(d).availableAt = '2020-01-01T00:00:00Z'; });
add('timestamp without offset', L, (d) => { firstReceipt(d).occurredAt = '2026-06-30T18:00:02'; });
add('timestamp with lowercase z', L, (d) => { firstReceipt(d).occurredAt = '2026-06-30T18:00:02z'; });
add('timestamp with seven fractional digits', L, (d) => { firstReceipt(d).occurredAt = '2026-06-30T18:00:02.1234567Z'; });
add('invalid record that is also after the cutoff', N, (d) => { const r = firstReceipt(d); r.occurredAt = r.availableAt = '2030-01-01T00:00:00Z'; delete r.attempt; });
add('unknown format', N, (d) => { d.format = 'effect-receipts/0.3'; });
add('native document with unknown member', N, (d) => { d.extra = 1; });
add('v1 receipt in a native document', N, (d) => { d.records.push(firstReceipt(load(L))); });
add('v2 receipt in a legacy document', L, (d) => { d.records.push(firstReceipt(load(N))); });
add('unknown record type', L, (d) => { d.records.push({ type: 'mystery.v1', id: 'x', source: 's' }); });
add('native trace question without source', N, (d) => { delete d.question.source; });
add('question with unknown ask', L, (d) => { d.question.ask = 'why'; });
add('question with unknown member', L, (d) => { d.question.extra = 1; });
add('effects scope with from after through', E, (d) => { d.question.scope.from = 11; });
add('binding with a repeated read', N, (d) => { const b = d.records.find((r) => r.type === 'read-binding.v2'); b.reads.push(b.reads[0]); });
add('v2 aggregate binding without membership', N, (d) => { delete d.records.find((r) => r.type === 'read-binding.v2').membership; });
add('v2 scalar binding with two reads', N, (d) => { const b = d.records.find((r) => r.type === 'read-binding.v2'); b.kind = 'scalar'; delete b.membership; });
add('declaration with observedAt not before expires', E, (d) => { const c = d.records.find((r) => r.type === 'coverage-declaration.v1'); c.expires = c.observedAt; });
add('declaration with a hole outside its interval', E, (d) => { d.records.find((r) => r.type === 'coverage-declaration.v1').holes = [{ from: 5, through: 50 }]; });
add('declaration with overlapping holes', E, (d) => { d.records.find((r) => r.type === 'coverage-declaration.v1').holes = [{ from: 2, through: 5 }, { from: 5, through: 6 }]; });
add('duplicate member in an object', L, (d) => JSON.stringify(d).replace('"records":', '"records":[],"records":'));
add('non-finite number', L, (d) => JSON.stringify(d).replace(/"revision":\d+/, '"revision":1e999'));
add('not JSON', L, () => '{"records": [');
add('records is not a list', L, (d) => { d.records = {}; });

console.log('\n| Malformed input | Exit | Stdout empty | Result |\n| --- | --- | --- | --- |');
let malFail = 0;
for (const [name, doc] of mal) {
  const r = runDoc(doc);
  const ok = r.code === 2 && r.stdout === '';
  if (!ok) malFail++;
  console.log(`| ${name} | ${r.code} | ${r.stdout === ''} | ${ok ? 'pass' : 'FAIL'} |`);
}
console.log(`\nmalformed refused ${mal.length - malFail}/${mal.length}`);

// Acceptance item 4: null and 0 are different in the comparison itself.
const nz = [diff({ exact: 0 }, { exact: null }).length === 1, diff({ exact: null }, { exact: 0 }).length === 1,
  diff({ exact: 0 }, { exact: 0 }).length === 0, diff({ v: 1 }, { v: '1' }).length === 1, diff({ v: false }, { v: 0 }).length === 1];
console.log(`null/0 comparison self-check: ${nz.every(Boolean) ? 'pass' : 'FAIL'}`);

rmSync(TMP, { recursive: true, force: true });
process.exitCode = fails || malFail || !nz.every(Boolean) ? 1 : 0;
