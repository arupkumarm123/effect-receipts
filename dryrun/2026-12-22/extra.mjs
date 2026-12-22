// Self-checks for rules the corpus does not exercise. These compare the consumer with
// MY reading of the text, not with any authority. Usage: node extra.mjs
import { readFileSync } from 'node:fs';
import { answerDocument, answerText, validate, schemaFor, instant, Invalid } from './consumer.mjs';
const C = new URL('../../corpus/', import.meta.url).pathname;
const load = (f) => { const { expected, title, origin, ...d } = JSON.parse(readFileSync(C + f, 'utf8')); return d; };
const clone = (v) => JSON.parse(JSON.stringify(v));
let fail = 0;
const t = (name, cond, shown) => { if (!cond) fail++; console.log(`${cond ? 'ok  ' : 'FAIL'} ${name}${cond ? '' : ' :: ' + JSON.stringify(shown)}`); };
const rev = (d) => ({ ...d, records: [...d.records].reverse() });
const same = (d) => JSON.stringify(answerDocument(d)) === JSON.stringify(answerDocument(rev(d)));
const refuses = (d) => { try { answerDocument(d); return false; } catch (e) { return e instanceof Invalid; } };

// --- bundle.v2 schema against the corpus
{
  const full = JSON.parse(readFileSync(C + 'B01-native-aggregate.json', 'utf8'));
  t('bundle.v2 REJECTS a native corpus fixture as shipped (title/origin/expected)', validate(schemaFor('bundle.v2'), full) !== null);
  t('bundle.v2 accepts it once the fixture extras are stripped', validate(schemaFor('bundle.v2'), load('B01-native-aggregate.json')) === null);
}
// --- trace
const N = load('B01-native-aggregate.json'), A = load('A01-complete.json');
{ // conflicting bindings
  const d = clone(N); const b = clone(d.records[0]); b.producedBy = 'export-02'; d.records.push(b);
  const a = answerDocument(d);
  t('binding conflict -> unknown, stopsAt output, reason, key listed',
    a.grade === 'unknown' && a.stopsAt === 'output' && a.reads.length === 0 && a.reason === 'conflicting read bindings for this output' &&
    a.conflicts.length === 1 && a.conflicts[0].id === 'read-01' && !('binding' in a), a);
  t('  order-invariant', same(d));
}
{ // two distinct bindings match
  const d = clone(N); const b = clone(d.records[0]); b.id = 'read-02'; d.records.push(b);
  const a = answerDocument(d);
  t('two bindings match -> unknown with both keys', a.grade === 'unknown' && a.conflicts.map((c) => c.id).join() === 'read-01,read-02', a);
}
{ // observation conflict in trace
  const d = clone(N);
  const o = { type: 'observation.v1', id: 'obs-A', source: 'mock-bank-a/ledger', observer: 'x', stream: 's', observedAt: '2026-06-30T17:00:00Z', items: [{ record: 'A', version: 1, at: 1 }] };
  const o2 = clone(o); o2.items[0].value = 5; d.records.push(o, o2);
  const a = answerDocument(d);
  t('observation conflict -> read unknown, listed in conflicts; other read untouched',
    a.reads[0].grade === 'unknown' && a.reads[0].reason === 'conflicting observations for this record version' && a.reads[1].grade === 'produced' &&
    a.conflicts.length === 1 && a.conflicts[0].type === 'observation.v1' && a.grade === 'unknown', a);
  t('  order-invariant', same(d));
  // same conflict in another source does not count
  const e = clone(N); const p = clone(o), p2 = clone(o2); p.source = p2.source = 'elsewhere'; e.records.push(p, p2);
  t('observation conflict in another source is ignored', answerDocument(e).grade === 'produced');
}
{ // receipt conflict in trace
  const d = clone(N); const r = clone(d.records[1]); r.attempt = 'try-Z'; d.records.push(r);
  const a = answerDocument(d);
  t('receipt conflict -> read unknown, key in conflicts', a.reads[0].reason === 'conflicting receipts for this record version' && a.conflicts[0].id === 'receipt-A', a);
}
{ // available after cutoff but committed before -> rule 5, not rule 4
  const d = clone(N); d.records[2].availableAt = '2026-07-05T00:00:00Z';
  const a = answerDocument(d);
  t('late-available receipt -> contributed, missing effect-receipt.v2', a.reads[1].grade === 'contributed' && a.reads[1].missing === 'effect-receipt.v2' && a.grade === 'contributed', a);
}
{ // binding itself not yet available
  const d = clone(N); d.records[0].availableAt = '2026-07-05T00:00:00Z';
  const a = answerDocument(d);
  t('binding not yet available -> stops at output, missing read-binding.v2', a.stopsAt === 'output' && a.missing[0] === 'read-binding.v2', a);
}
{ // scalar and join
  const d = clone(N); d.records[0].kind = 'join'; delete d.records[0].membership;
  t('join binding with two reads is accepted', answerDocument(d).grade === 'produced');
  const s = clone(d); s.records[0].kind = 'scalar'; s.records[0].reads.pop();
  t('scalar binding with one read is accepted', answerDocument(s).grade === 'produced');
  const s2 = clone(s); s2.records[0].membership = { complete: true };
  t('scalar binding with membership is refused', refuses(s2));
  const j = clone(s); j.records[0].kind = 'join';
  t('join binding with one read is refused', refuses(j));
}
{ // incomplete membership never raises
  const d = clone(load('A02-missing.json')); d.records[0].membership.complete = false;
  const a = answerDocument(d);
  t('incomplete membership caps contributed at related', a.grade === 'related' && a.missing[0] === 'complete membership', a);
  const u = clone(load('A05-contradicted.json')); u.records[0].membership.complete = false;
  t('incomplete membership leaves unknown as unknown', answerDocument(u).grade === 'unknown');
}
{ // version types
  const d = clone(A); d.records[1].effect.version = '1';
  t('version "1" does not match version 1', answerDocument(d).reads[0].grade === 'contributed');
}
// --- effects
const E = load('02-receipts-on-each-movement.json');
const rc = (d) => d.records.filter((r) => r.type.startsWith('effect-receipt'));
{
  const d = clone(E); const r = clone(rc(d)[0]); r.id = 'rival'; r.operation.id = 'other'; d.records.push(r);
  const a = answerDocument(d);
  t('competing receipts -> two ambiguous entries with receipt, version not attributed, exact null',
    a.atLeast === 1 && a.exact === null && a.ambiguous.length === 2 && a.ambiguous.every((x) => x.reason === 'competing receipts for one record version' && x.receipt), a);
  t('  order-invariant', same(d));
}
{
  const d = clone(E); const r = rc(d)[0]; r.batch = { operations: [r.operation, { id: 'o2', revision: 1 }] }; delete r.operation;
  const a = answerDocument(d);
  t('batch receipt in effects -> ambiguous', a.atLeast === 1 && a.exact === null && a.ambiguous[0].reason === 'batch-level receipt', a);
}
{
  const d = clone(E); rc(d)[0].atomic = false;
  const a = answerDocument(d);
  t('non-atomic receipt in effects -> ambiguous', a.atLeast === 1 && a.exact === null && a.ambiguous[0].reason === 'non-atomic receipt', a);
}
{
  const d = clone(E); rc(d)[1].attempt = rc(d)[0].attempt;
  const a = answerDocument(d);
  t('reused attempt in effects -> both ambiguous', a.atLeast === 0 && a.ambiguous.length === 2 && a.ambiguous.every((x) => x.reason === 'reused attempt'), a);
}
{
  const d = clone(E); d.records.find((r) => r.type === 'observation.v1').items[0].value = 12345;
  const a = answerDocument(d);
  t('contradicted receipt in effects -> ambiguous', a.atLeast === 1 && a.ambiguous[0].reason === 'receipt contradicted by an observation', a);
}
{
  const d = clone(E); const o = clone(d.records.find((r) => r.type === 'observation.v1')); o.items[0].value = 12345; d.records.push(o);
  const a = answerDocument(d);
  t('observation conflict in effects -> one entry, contested versions lose attribution, no "no receipt" entries',
    a.atLeast === 0 && a.exact === null && a.ambiguousCount === 1 && a.ambiguous[0].reason === 'conflicting observations' && a.conflicts[0].type === 'observation.v1', a);
  t('  order-invariant', same(d));
}
{
  const d = clone(E); d.records.find((r) => r.type === 'coverage-declaration.v1').holes = [{ from: 60, through: 70 }, { from: 10, through: 12 }];
  const a = answerDocument(d);
  t('holes -> partial, hole ranges in position order', a.coverage === 'partial' && a.exact === null &&
    JSON.stringify(a.uncovered) === JSON.stringify([{ from: 10, through: 12, reason: 'hole' }, { from: 60, through: 70, reason: 'hole' }]), a);
}
{
  const d = clone(E); const c = d.records.find((r) => r.type === 'coverage-declaration.v1');
  c.holes = [{ from: 60, through: 70 }];
  const c2 = clone(c); c2.id = 'cov-0'; c2.holes = [{ from: 1, through: 50 }]; const c3 = clone(c); c3.id = 'cov-2'; c3.level = 'partial'; delete c3.holes;
  d.records.push(c2);
  t('fewest uncovered positions wins', answerDocument(d).uncovered[0].from === 60, answerDocument(d).uncovered);
  d.records.push(c3);
  const a = answerDocument(d);
  t('a gap-free partial declaration beats gapped settled ones: coverage partial, uncovered empty', a.coverage === 'partial' && a.uncovered.length === 0, a);
}
{
  const d = clone(E); delete d.question.operation.revision; rc(d)[1].operation.revision = 2;
  t('omitted revision counts every revision', answerDocument(d).atLeast === 2);
  d.question.operation.revision = 2;
  t('stated revision filters', answerDocument(d).atLeast === 1);
}
{
  const d = clone(load('B05-native-retry.json')); d.question.operation.source = 'someone-else';
  const a = answerDocument(d);
  t('native: same operation id from another issuer is not attributed', a.atLeast === 0 && a.exact === 0, a);
}
{
  const d = clone(E); rc(d)[0].effect.position.at = 500;
  const a = answerDocument(d);
  t('receipt positioned outside scope is not in the stream; its observed version becomes "no receipt"',
    a.atLeast === 1 && a.ambiguous.length === 1 && a.ambiguous[0].reason === 'observed effect with no receipt', a);
}
// --- time
t('offsets are applied', instant('2026-07-01T05:30:00+05:30') === instant('2026-07-01T00:00:00Z'));
t('microseconds are kept', instant('2026-07-01T00:00:00.000001Z') - instant('2026-07-01T00:00:00Z') === 1n);
t('invalid calendar date refused', instant('2026-02-30T00:00:00Z') === null);
// --- one native document per line
{
  const l1 = JSON.stringify(load('B01-native-aggregate.json')), l2 = JSON.stringify(load('B05-native-retry.json'));
  const r = answerText(l1 + '\n' + l2 + '\n');
  t('two native documents on two lines give two answers', r.many && r.many.length === 2 && r.many[0].ask === 'trace' && r.many[1].ask === 'effects');
  let refused = false; try { answerText(l1 + '\n' + JSON.stringify(E) + '\n'); } catch (e) { refused = e instanceof Invalid; }
  t('a legacy document inside a line-delimited file is refused', refused);
}
console.log(fail ? `\n${fail} self-check(s) failed` : '\nall self-checks passed');
process.exitCode = fail ? 1 : 0;
