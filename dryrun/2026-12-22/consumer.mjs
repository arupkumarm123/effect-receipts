// Effect Receipts 0.2 consumer. Node.js 22, standard library only.
// Usage: node consumer.mjs <case-file>
// Exit 0 with the answer as JSON on stdout; exit 2 for invalid input (nothing on stdout).
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join, resolve } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const SCHEMA_DIR = resolve(HERE, '..', '..', 'schemas');

export class Invalid extends Error {}
const bad = (m) => { throw new Invalid(m); };

// ---------------------------------------------------------------- strict JSON
// Rejects duplicate members and numbers that are not finite doubles.
export function parseStrict(text) {
  let i = 0;
  const n = text.length;
  const ws = () => { while (i < n && (text[i] === ' ' || text[i] === '\t' || text[i] === '\n' || text[i] === '\r')) i++; };
  const value = () => {
    ws();
    if (i >= n) bad('unexpected end of JSON');
    const c = text[i];
    if (c === '{') return object();
    if (c === '[') return array();
    if (c === '"') return string();
    if (c === 't') return lit('true', true);
    if (c === 'f') return lit('false', false);
    if (c === 'n') return lit('null', null);
    return number();
  };
  const lit = (w, v) => { if (text.startsWith(w, i)) { i += w.length; return v; } bad('bad literal at ' + i); };
  const number = () => {
    const m = /^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?/.exec(text.slice(i, i + 400));
    if (!m) bad('bad token at ' + i);
    i += m[0].length;
    const v = Number(m[0]);
    if (!Number.isFinite(v)) bad('non-finite number');
    return v;
  };
  const string = () => {
    i++;
    let out = '';
    for (;;) {
      if (i >= n) bad('unterminated string');
      const c = text[i];
      if (c === '"') { i++; return out; }
      if (c === '\\') {
        const e = text[i + 1];
        const map = { '"': '"', '\\': '\\', '/': '/', b: '\b', f: '\f', n: '\n', r: '\r', t: '\t' };
        if (e === 'u') {
          const h = text.slice(i + 2, i + 6);
          if (!/^[0-9a-fA-F]{4}$/.test(h)) bad('bad unicode escape');
          out += String.fromCharCode(parseInt(h, 16));
          i += 6;
        } else if (e in map) { out += map[e]; i += 2; } else bad('bad escape');
      } else {
        if (c.charCodeAt(0) < 0x20) bad('control character in string');
        out += c; i++;
      }
    }
  };
  const array = () => {
    i++;
    const out = [];
    ws();
    if (text[i] === ']') { i++; return out; }
    for (;;) {
      out.push(value());
      ws();
      if (text[i] === ',') { i++; continue; }
      if (text[i] === ']') { i++; return out; }
      bad('bad array at ' + i);
    }
  };
  const object = () => {
    i++;
    const out = Object.create(null);
    ws();
    if (text[i] === '}') { i++; return out; }
    for (;;) {
      ws();
      if (text[i] !== '"') bad('bad object key at ' + i);
      const k = string();
      if (k in out) bad('duplicate member ' + JSON.stringify(k));
      ws();
      if (text[i] !== ':') bad('missing colon at ' + i);
      i++;
      out[k] = value();
      ws();
      if (text[i] === ',') { i++; continue; }
      if (text[i] === '}') { i++; return out; }
      bad('bad object at ' + i);
    }
  };
  const v = value();
  ws();
  if (i !== n) bad('trailing content');
  return v;
}

// ---------------------------------------------------------------- JSON values
const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

export function deepEqual(a, b) {
  if (a === b) return true;
  if (typeof a !== typeof b || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  if (Array.isArray(a)) return a.length === b.length && a.every((x, k) => deepEqual(x, b[k]));
  if (typeof a === 'object') {
    const ka = Object.keys(a), kb = Object.keys(b);
    return ka.length === kb.length && ka.every((k) => has(b, k) && deepEqual(a[k], b[k]));
  }
  return false;
}
// Equality where "absent" equals only "absent".
const optEqual = (a, b) => (a === undefined || b === undefined ? a === b : deepEqual(a, b));

// Code-point string order.
function cmpStr(a, b) {
  const x = Array.from(a), y = Array.from(b);
  for (let k = 0; k < x.length && k < y.length; k++) {
    const d = x[k].codePointAt(0) - y[k].codePointAt(0);
    if (d) return d;
  }
  return x.length - y.length;
}
const cmpKey = (a, b) => cmpStr(a.type, b.type) || cmpStr(a.source, b.source) || cmpStr(a.id, b.id);
const keyOf = (r) => ({ type: r.type, source: r.source, id: r.id });
const vkey = (record, version) => JSON.stringify([record, version]); // type-sensitive

// ---------------------------------------------------------------- time (section 5)
const TS = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?(Z|[+-]\d{2}:\d{2})$/;
export function instant(s) {
  if (typeof s !== 'string') return null;
  const m = TS.exec(s);
  if (!m) return null;
  const [y, mo, d, h, mi, se] = m.slice(1, 7).map(Number);
  if (mo < 1 || mo > 12 || d < 1 || h > 23 || mi > 59 || se > 59) return null;
  const leap = (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
  const dim = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1];
  if (d > dim) return null;
  const dt = new Date(0);
  dt.setUTCFullYear(y, mo - 1, d);
  dt.setUTCHours(h, mi, se, 0);
  let us = BigInt(dt.getTime()) * 1000n + BigInt((m[7] || '').padEnd(6, '0'));
  if (m[8] !== 'Z') {
    const oh = Number(m[8].slice(1, 3)), om = Number(m[8].slice(4, 6));
    if (oh > 23 || om > 59) return null;
    const off = BigInt((oh * 60 + om) * 60) * 1000000n;
    us = m[8][0] === '+' ? us - off : us + off;
  }
  return us;
}

// ---------------------------------------------------------------- minimal JSON Schema
const schemas = new Map(); // $id -> schema
for (const f of readdirSync(SCHEMA_DIR)) {
  if (!f.endsWith('.schema.json')) continue;
  const s = JSON.parse(readFileSync(join(SCHEMA_DIR, f), 'utf8'));
  schemas.set(s.$id, s);
}
const SCHEMA_PREFIX = 'urn:effect-receipts:schema:';
export const schemaFor = (name) => schemas.get(`${SCHEMA_PREFIX}${name}.schema.json`);

const typeIs = (t, v) => {
  switch (t) {
    case 'object': return isObj(v);
    case 'array': return Array.isArray(v);
    case 'string': return typeof v === 'string';
    case 'boolean': return typeof v === 'boolean';
    case 'null': return v === null;
    case 'number': return typeof v === 'number';
    case 'integer': return typeof v === 'number' && Number.isInteger(v);
    default: throw new Error('unsupported schema type ' + t);
  }
};
const SUPPORTED = new Set(['$schema', '$id', '$defs', '$ref', 'title', 'description', 'type', 'const', 'enum',
  'required', 'properties', 'additionalProperties', 'minProperties', 'items', 'minItems', 'minLength',
  'minimum', 'format', 'oneOf']);

// Returns null when valid, otherwise a message.
export function validate(schema, v, root = schema, path = '$') {
  for (const k of Object.keys(schema)) if (!SUPPORTED.has(k)) throw new Error('unsupported schema keyword ' + k);
  if (schema.$ref !== undefined) {
    let target, troot = root;
    if (schema.$ref.startsWith('#/')) {
      target = root;
      for (const part of schema.$ref.slice(2).split('/')) target = target?.[part];
    } else { target = schemas.get(schema.$ref); troot = target; }
    if (!target) throw new Error('unresolved $ref ' + schema.$ref);
    const e = validate(target, v, troot, path);
    if (e) return e;
  }
  if (schema.type !== undefined) {
    const ts = Array.isArray(schema.type) ? schema.type : [schema.type];
    if (!ts.some((t) => typeIs(t, v))) return `${path}: wrong type`;
  }
  if (has(schema, 'const') && !deepEqual(schema.const, v)) return `${path}: not the required constant`;
  if (schema.enum && !schema.enum.some((e) => deepEqual(e, v))) return `${path}: not an allowed value`;
  if (typeof v === 'string') {
    if (schema.minLength !== undefined && Array.from(v).length < schema.minLength) return `${path}: too short`;
    if (schema.format === 'date-time' && instant(v) === null) return `${path}: not a valid timestamp`;
  } else if (schema.format !== undefined && schema.format !== 'date-time') throw new Error('unsupported format');
  if (typeof v === 'number' && schema.minimum !== undefined && v < schema.minimum) return `${path}: below minimum`;
  if (Array.isArray(v)) {
    if (schema.minItems !== undefined && v.length < schema.minItems) return `${path}: too few items`;
    if (schema.items) for (let k = 0; k < v.length; k++) {
      const e = validate(schema.items, v[k], root, `${path}[${k}]`);
      if (e) return e;
    }
  }
  if (isObj(v)) {
    for (const r of schema.required || []) if (!has(v, r)) return `${path}: missing ${r}`;
    if (schema.minProperties !== undefined && Object.keys(v).length < schema.minProperties) return `${path}: too few members`;
    const props = schema.properties || {};
    for (const k of Object.keys(v)) {
      if (has(props, k)) {
        const e = validate(props[k], v[k], root, `${path}.${k}`);
        if (e) return e;
      } else if (schema.additionalProperties === false) return `${path}: unknown member ${k}`;
      else if (isObj(schema.additionalProperties)) {
        const e = validate(schema.additionalProperties, v[k], root, `${path}.${k}`);
        if (e) return e;
      }
    }
  }
  if (schema.oneOf) {
    const okCount = schema.oneOf.filter((s) => validate(s, v, root, path) === null).length;
    if (okCount !== 1) return `${path}: matches ${okCount} of the oneOf alternatives, need exactly 1`;
  }
  return null;
}

// ---------------------------------------------------------------- sections 3, 4: document and records
const NATIVE_TYPES = ['effect-receipt.v2', 'read-binding.v2', 'coverage-declaration.v1', 'observation.v1'];
const LEGACY_TYPES = ['effect-receipt.v1', 'read-binding.v1', 'coverage-declaration.v1', 'observation.v1'];
const FIXTURE_EXTRAS = ['title', 'origin', 'expected'];

function semanticCheck(r) {
  const t = r.type;
  if (t === 'effect-receipt.v2') {
    if (instant(r.availableAt) < instant(r.occurredAt)) bad(`receipt ${r.id}: availableAt before occurredAt`);
  } else if (t === 'read-binding.v1' || t === 'read-binding.v2') {
    const seen = new Set();
    for (const rd of r.reads) {
      const k = JSON.stringify([rd.source, rd.record, rd.version]);
      if (seen.has(k)) bad(`binding ${r.id}: repeated read`);
      seen.add(k);
    }
    const hasM = has(r, 'membership');
    if (t === 'read-binding.v1') {
      if (r.reads.length > 1 && !hasM) bad(`binding ${r.id}: several reads need membership`);
    } else if (r.kind === 'scalar') {
      if (r.reads.length !== 1 || hasM) bad(`binding ${r.id}: scalar needs one read and no membership`);
    } else if (r.kind === 'join') {
      if (r.reads.length < 2 || hasM) bad(`binding ${r.id}: join needs two reads and no membership`);
    } else if (!hasM) bad(`binding ${r.id}: aggregate needs membership`);
  } else if (t === 'coverage-declaration.v1') {
    if (r.interval.from > r.interval.through) bad(`declaration ${r.id}: interval reversed`);
    if (!(instant(r.observedAt) < instant(r.expires))) bad(`declaration ${r.id}: observedAt not before expires`);
    const holes = [...(r.holes || [])];
    for (const h of holes) {
      if (h.from > h.through) bad(`declaration ${r.id}: hole reversed`);
      if (h.from < r.interval.from || h.through > r.interval.through) bad(`declaration ${r.id}: hole outside interval`);
    }
    holes.sort((a, b) => a.from - b.from);
    for (let k = 1; k < holes.length; k++) if (holes[k].from <= holes[k - 1].through) bad(`declaration ${r.id}: overlapping holes`);
  }
}

// ---------------------------------------------------------------- section 6: admission
function admit(doc, form) {
  const allowed = form === 'native' ? NATIVE_TYPES : LEGACY_TYPES;
  // Step 1: validate every record.
  for (const [k, r] of doc.records.entries()) {
    if (!isObj(r) || typeof r.type !== 'string') bad(`record ${k}: no type`);
    if (!allowed.includes(r.type)) bad(`record ${k}: type ${r.type} not allowed in a ${form} document`);
    const e = validate(schemaFor(r.type), r);
    if (e) bad(`record ${k}: ${e}`);
    semanticCheck(r);
  }
  const cutoff = instant(doc.question.asOf);
  const availability = (r) => {
    if (r.type === 'effect-receipt.v2' || r.type === 'read-binding.v2') return instant(r.availableAt);
    if (r.type === 'effect-receipt.v1') return instant(r.occurredAt);
    if (r.type === 'read-binding.v1') return null;
    return instant(r.observedAt);
  };
  // Step 2: exclude records not yet available.
  const available = [], excluded = [];
  for (const r of doc.records) {
    const a = availability(r);
    (a !== null && a > cutoff ? excluded : available).push(r);
  }
  // Steps 3 and 4: collapse identical records, set conflicts aside.
  const groups = new Map();
  for (const r of available) {
    const k = JSON.stringify([r.type, r.source, r.id]);
    if (!groups.has(k)) groups.set(k, []);
    const g = groups.get(k);
    if (!g.some((x) => deepEqual(x, r))) g.push(r);
  }
  const admitted = [], conflicts = [];
  for (const g of groups.values()) {
    if (g.length === 1) admitted.push(g[0]);
    else conflicts.push({ key: keyOf(g[0]), variants: g });
  }
  admitted.sort(cmpKey);
  conflicts.sort((a, b) => cmpKey(a.key, b.key));
  return { cutoff, admitted, conflicts, excluded };
}

// ---------------------------------------------------------------- 8.3 and 8.4
function reusedAttempts(receipts) {
  const groups = new Map();
  for (const r of receipts) {
    const k = JSON.stringify([r.source, r.attempt]);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(r);
  }
  const reused = new Set();
  for (const [k, g] of groups) {
    const f = g[0];
    if (g.some((r) => !optEqual(r.operation, f.operation) || !optEqual(r.batch, f.batch) ||
      !optEqual(r.inputEvent, f.inputEvent) || r.effect.commit !== f.effect.commit)) reused.add(k);
  }
  return (r) => reused.has(JSON.stringify([r.source, r.attempt]));
}

function contradiction(receipt, observations) {
  for (const o of observations) { // admission order
    if (o.source !== receipt.source) continue;
    for (const it of o.items) {
      if (it.record !== receipt.effect.record || !deepEqual(it.version, receipt.effect.version)) continue;
      const pairs = [['commit', it.commit, receipt.effect.commit], ['value', it.value, receipt.effect.value],
        ['inputEvent', it.inputEvent, receipt.inputEvent]];
      for (const [field, a, b] of pairs) {
        if (a !== undefined && b !== undefined && !deepEqual(a, b)) return { observation: o.id, field };
      }
    }
  }
  return null;
}

// ---------------------------------------------------------------- section 8: trace
const GRADES = ['unknown', 'related', 'contributed', 'produced'];

function trace(q, form, adm) {
  const bindingType = form === 'native' ? 'read-binding.v2' : 'read-binding.v1';
  const receiptType = form === 'native' ? 'effect-receipt.v2' : 'effect-receipt.v1';
  const bindMatches = (b) => deepEqual(b.output, q.output) && (!has(q, 'source') || b.source === q.source);

  const matching = adm.admitted.filter((r) => r.type === bindingType && bindMatches(r));
  const bConf = adm.conflicts.filter((c) => c.key.type === bindingType && c.variants.some(bindMatches));
  if (bConf.length > 0 || matching.length > 1) {
    const keys = [...bConf.map((c) => c.key), ...matching.map(keyOf)].sort(cmpKey);
    return { ask: 'trace', grade: 'unknown', stopsAt: 'output', reads: [],
      reason: 'conflicting read bindings for this output', conflicts: keys };
  }
  if (matching.length === 0) {
    return { ask: 'trace', grade: 'unknown', stopsAt: 'output', reads: [], missing: [bindingType], conflicts: [] };
  }
  const binding = matching[0];
  const receipts = adm.admitted.filter((r) => r.type === receiptType);
  const observations = adm.admitted.filter((r) => r.type === 'observation.v1');
  const isReused = reusedAttempts(receipts);
  const conflictKeys = new Map();
  const reads = [];
  for (const rd of binding.reads) {
    const rcptMatch = (r) => r.source === rd.source && r.effect.record === rd.record && deepEqual(r.effect.version, rd.version);
    const itemMatch = (o) => o.items.some((it) => it.record === rd.record && deepEqual(it.version, rd.version));
    const out = { source: rd.source, record: rd.record, version: rd.version };
    const rConf = adm.conflicts.filter((c) => c.key.type === receiptType && c.variants.some(rcptMatch));
    const oConf = adm.conflicts.filter((c) => c.key.type === 'observation.v1' && c.key.source === rd.source && c.variants.some(itemMatch));
    for (const c of [...rConf, ...oConf]) conflictKeys.set(JSON.stringify(c.key), c.key);
    const m = receipts.filter(rcptMatch);
    if (rConf.length > 0 || m.length > 1) {
      Object.assign(out, { grade: 'unknown', reason: 'conflicting receipts for this record version' });
    } else if (oConf.length > 0) {
      Object.assign(out, { grade: 'unknown', reason: 'conflicting observations for this record version' });
    } else if (m.length === 1 && isReused(m[0])) {
      Object.assign(out, { grade: 'unknown', reason: 'reused attempt' });
    } else if (m.length === 0 && adm.excluded.some((r) => r.type === receiptType && rcptMatch(r) && instant(r.occurredAt) > adm.cutoff)) {
      Object.assign(out, { grade: 'unknown', reason: 'commit after cutoff' });
    } else if (m.length === 0) {
      Object.assign(out, { grade: 'contributed', missing: receiptType });
    } else {
      const r = m[0];
      const con = contradiction(r, observations);
      if (con) {
        Object.assign(out, { grade: 'unknown', reason: 'receipt contradicted by an observation', contradiction: con });
      } else if (has(r, 'batch')) {
        Object.assign(out, { grade: 'contributed', candidates: r.batch.operations, missing: 'per-effect receipt' });
      } else if (r.atomic === false) {
        Object.assign(out, { grade: 'contributed', candidates: [r.operation], missing: 'atomic ' + receiptType });
      } else {
        Object.assign(out, { grade: 'produced', operation: r.operation, attempt: r.attempt, receipt: r.id,
          corroborated: observations.some((o) => o.source === r.source && itemMatch(o)) });
        if (has(r, 'inputEvent')) out.inputEvent = r.inputEvent;
        if (has(r.effect, 'value')) out.value = r.effect.value;
      }
    }
    reads.push(out);
  }
  let grade = GRADES[Math.min(...reads.map((r) => GRADES.indexOf(r.grade)))];
  const ans = { ask: 'trace', grade, binding: binding.id, producedBy: binding.producedBy, reads };
  if (has(binding, 'membership') && binding.membership.complete === false) {
    if (GRADES.indexOf(grade) > GRADES.indexOf('related')) ans.grade = 'related';
    ans.missing = ['complete membership'];
  }
  ans.conflicts = [...conflictKeys.values()].sort(cmpKey);
  return ans;
}

// ---------------------------------------------------------------- section 9: effects
const LEVELS = ['partial', 'attempts-complete', 'settled'];

function effects(q, form, adm) {
  const receiptType = form === 'native' ? 'effect-receipt.v2' : 'effect-receipt.v1';
  const sc = q.scope;
  if (sc.from > sc.through) bad('scope from is after through');
  const inScope = (at) => at >= sc.from && at <= sc.through;
  const whole = (reason) => [{ from: sc.from, through: sc.through, reason }];

  // 9.1 coverage
  const decls = adm.admitted.filter((r) => r.type === 'coverage-declaration.v1' && r.source === sc.source && r.scope.stream === sc.stream);
  const current = decls.filter((d) => instant(d.observedAt) <= adm.cutoff && adm.cutoff < instant(d.expires));
  let coverage = 'partial', uncovered;
  if (current.length === 0) {
    uncovered = whole(decls.length > 0 ? 'declaration expired or not yet made' : 'no declaration');
  } else {
    const withGaps = current.map((d) => {
      const gaps = [];
      if (sc.from < d.interval.from) gaps.push({ from: sc.from, through: Math.min(sc.through, d.interval.from - 1), reason: 'expired' });
      for (const h of [...(d.holes || [])].sort((a, b) => a.from - b.from)) {
        const f = Math.max(h.from, sc.from), t = Math.min(h.through, sc.through);
        if (f <= t) gaps.push({ from: f, through: t, reason: 'hole' });
      }
      if (sc.through > d.interval.through) gaps.push({ from: Math.max(sc.from, d.interval.through + 1), through: sc.through, reason: 'pending' });
      return { d, gaps, size: gaps.reduce((s, g) => s + (g.through - g.from + 1), 0) };
    });
    const full = withGaps.filter((x) => x.gaps.length === 0);
    if (full.length > 0) {
      coverage = LEVELS[Math.max(...full.map((x) => LEVELS.indexOf(x.d.level)))];
      uncovered = [];
    } else {
      withGaps.sort((a, b) => a.size - b.size || cmpStr(a.d.id, b.d.id));
      uncovered = withGaps[0].gaps;
    }
  }

  // 9.2 placing receipts
  const observations = adm.admitted.filter((r) => r.type === 'observation.v1');
  const observed = new Map(); // vkey -> item
  for (const o of observations) {
    if (o.source !== sc.source || o.stream !== sc.stream) continue;
    for (const it of o.items) {
      if (!inScope(it.at)) continue;
      const k = vkey(it.record, it.version);
      if (!observed.has(k)) observed.set(k, it);
    }
  }
  const place = (r) => { // position, or null when not in the stream
    if (r.source !== sc.source) return null;
    if (has(r.effect, 'position')) {
      return r.effect.position.stream === sc.stream && inScope(r.effect.position.at) ? r.effect.position.at : null;
    }
    const it = observed.get(vkey(r.effect.record, r.effect.version));
    return it ? it.at : null;
  };
  const receipts = adm.admitted.filter((r) => r.type === receiptType);
  const isReused = reusedAttempts(receipts);
  const inStream = [];
  for (const r of receipts) { const at = place(r); if (at !== null) inStream.push({ r, at }); }
  const namedInStream = new Set(inStream.map(({ r }) => vkey(r.effect.record, r.effect.version)));
  const namedCount = new Map();
  for (const r of receipts) {
    if (r.source !== sc.source) continue;
    const k = vkey(r.effect.record, r.effect.version);
    namedCount.set(k, (namedCount.get(k) || 0) + 1);
  }

  // 9.3 classifying
  const issuer = has(q.operation, 'source') ? q.operation.source : sc.source;
  const isAsked = (r) => {
    const op = r.operation;
    const opSource = form === 'native' ? op.source : r.source;
    return op.id === q.operation.id && opSource === issuer && (!has(q.operation, 'revision') || op.revision === q.operation.revision);
  };
  let attributed = [];
  const ambiguous = [];
  for (const { r, at } of inStream) {
    const base = { record: r.effect.record, version: r.effect.version, at };
    if (namedCount.get(vkey(r.effect.record, r.effect.version)) >= 2) ambiguous.push({ reason: 'competing receipts for one record version', ...base, receipt: r.id });
    else if (isReused(r)) ambiguous.push({ reason: 'reused attempt', ...base });
    else if (has(r, 'batch')) ambiguous.push({ reason: 'batch-level receipt', ...base });
    else if (r.atomic === false) ambiguous.push({ reason: 'non-atomic receipt', ...base });
    else if (contradiction(r, observations)) ambiguous.push({ reason: 'receipt contradicted by an observation', ...base });
    else if (isAsked(r)) attributed.push({ ...base, attempt: r.attempt, receipt: r.id });
  }

  // 9.4 conflicts
  const relevant = [];
  const contested = new Set();
  for (const c of adm.conflicts) {
    if (c.key.source !== sc.source) continue;
    if (c.key.type === receiptType) {
      if (c.variants.some((v) => place(v) !== null || namedInStream.has(vkey(v.effect.record, v.effect.version)))) {
        relevant.push(c.key);
        ambiguous.push({ reason: 'conflicting payloads under one receipt ID', receipt: c.key.id });
        for (const v of c.variants) contested.add(vkey(v.effect.record, v.effect.version));
      }
    } else if (c.key.type === 'coverage-declaration.v1') {
      if (c.variants.some((v) => v.scope.stream === sc.stream && v.interval.from <= sc.through && v.interval.through >= sc.from && instant(v.expires) > adm.cutoff)) {
        relevant.push(c.key);
        coverage = 'partial';
        uncovered = whole('conflicting declarations');
      }
    } else if (c.key.type === 'observation.v1') {
      if (c.variants.some((v) => v.items.some((it) => namedInStream.has(vkey(it.record, it.version)) || (v.stream === sc.stream && inScope(it.at))))) {
        relevant.push(c.key);
        ambiguous.push({ reason: 'conflicting observations' });
        for (const v of c.variants) for (const it of v.items) contested.add(vkey(it.record, it.version));
      }
    }
  }
  attributed = attributed.filter((e) => !contested.has(vkey(e.record, e.version)));

  // 9.5 unreceipted effects
  for (const [k, it] of observed) {
    if (namedInStream.has(k) || contested.has(k)) continue;
    const e = { reason: 'observed effect with no receipt', record: it.record, version: it.version, at: it.at };
    if (has(it, 'reference')) e.reference = it.reference;
    ambiguous.push(e);
  }

  // 9.6 the count
  const optStr = (a, b) => (a === undefined ? (b === undefined ? 0 : -1) : b === undefined ? 1 : cmpStr(a, b));
  attributed.sort((a, b) => a.at - b.at || cmpStr(a.record, b.record) || cmpStr(a.receipt, b.receipt));
  ambiguous.sort((a, b) => {
    if ((a.at === undefined) !== (b.at === undefined)) return a.at === undefined ? -1 : 1;
    return (a.at === undefined ? 0 : a.at - b.at) || optStr(a.record, b.record) || optStr(a.receipt, b.receipt);
  });
  relevant.sort(cmpKey);
  const atLeast = attributed.length;
  return {
    ask: 'effects', operation: q.operation, coverage, atLeast,
    exact: coverage === 'settled' && ambiguous.length === 0 && relevant.length === 0 ? atLeast : null,
    effects: attributed, ambiguous, ambiguousCount: ambiguous.length, uncovered, conflicts: relevant,
  };
}

// ---------------------------------------------------------------- entry
// Takes a parsed document. Never touches the `expected` member.
export function answerDocument(doc) {
  if (!isObj(doc)) bad('document is not an object');
  const form = has(doc, 'format') ? 'native' : 'legacy';
  if (form === 'native') {
    if (doc.format !== 'effect-receipts/0.2') bad('unknown format');
    for (const k of Object.keys(doc)) {
      if (!['format', 'records', 'question', ...FIXTURE_EXTRAS].includes(k)) bad('unknown document member ' + k);
    }
  }
  if (!Array.isArray(doc.records)) bad('records is not a list');
  if (!has(doc, 'question')) bad('no question');
  const q = doc.question;
  const qe = validate(schemaFor('question.v2'), q);
  if (qe) bad('question: ' + qe);
  if (form === 'native') {
    if (q.ask === 'trace' && !has(q, 'source')) bad('native trace question needs source');
    if (q.ask === 'effects' && !has(q.operation, 'source')) bad('native effects question needs operation.source');
  }
  if (q.ask === 'effects' && q.scope.from > q.scope.through) bad('scope from is after through');
  const adm = admit(doc, form);
  return q.ask === 'trace' ? trace(q, form, adm) : effects(q, form, adm);
}

// A file is one document, or one native document per line.
export function answerText(text) {
  if (text.charCodeAt(0) === 0xfeff) bad('byte order mark');
  let doc;
  try { doc = parseStrict(text); } catch (e) {
    if (!(e instanceof Invalid)) throw e;
    const lines = text.split('\n').filter((l) => l.trim() !== '');
    if (lines.length < 2) throw e;
    return { many: lines.map((l) => {
      const d = parseStrict(l);
      if (!isObj(d) || !has(d, 'format')) bad('a line-delimited file may hold only native documents');
      return answerDocument(d);
    }) };
  }
  return { one: answerDocument(doc) };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    if (process.argv.length !== 3) bad('usage: node consumer.mjs <case-file>');
    let text;
    try { text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(readFileSync(process.argv[2])); }
    catch (e) { bad('cannot read input as UTF-8: ' + e.message); }
    const res = answerText(text);
    const out = res.many ? res.many.map((a) => JSON.stringify(a)).join('\n') : JSON.stringify(res.one, null, 2);
    process.stdout.write(out + '\n');
    process.exitCode = 0;
  } catch (e) {
    if (e instanceof Invalid) { process.stderr.write('invalid input: ' + e.message + '\n'); process.exitCode = 2; }
    else { process.stderr.write('internal error: ' + (e.stack || e) + '\n'); process.exitCode = 70; }
  }
}
