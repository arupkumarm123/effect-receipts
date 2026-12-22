#!/usr/bin/env python3
"""Reference consumer for effect-receipts draft 0.2. Python 3.11+, standard library only.

    python3 reference/consumer.py corpus/16-clearfile-branch-01.json
    python3 reference/consumer.py --check corpus/

A case file holds `records` and one `question`. The consumer validates every
record against the schemas in ../schemas, then answers one of two questions.

  trace    Which record versions did this output read, and which operation
           produced each of them?
  effects  How many committed effects does this operation have in a stream?

It reports the highest grade the records support and names what is missing.
It never infers a link from a shared reference, a timestamp or a count.
This is a conformance aid for synthetic bundles, not production code.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

SCHEMAS = Path(__file__).resolve().parent.parent / "schemas"
GRADES = ("unknown", "related", "contributed", "produced")
LEVELS = ("partial", "attempts-complete", "settled")
LEGACY = ("effect-receipt.v1", "read-binding.v1", "coverage-declaration.v1", "observation.v1")
NATIVE = ("effect-receipt.v2", "read-binding.v2", *LEGACY[2:])
TYPES = tuple(dict.fromkeys(LEGACY + NATIVE))
FORMAT = "effect-receipts/0.2"


class Invalid(ValueError):
    """The bundle cannot be checked. No answer is produced."""


# --- admission ---------------------------------------------------------------

def _time(text):
    if not isinstance(text, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", text):
        raise Invalid("Expected RFC 3339 timestamp with up to six fractional digits")
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (ValueError, AttributeError) as exc:
        raise Invalid(f"Invalid time: {text!r}") from exc
    if value.utcoffset() is None:
        raise Invalid(f"Time needs an offset: {text!r}")
    return value


def _is(kind, value):
    if kind == "integer":
        return type(value) is int
    return isinstance(value, {"string": str, "boolean": bool, "object": dict,
                              "array": list, "null": type(None)}[kind])


def _valid(schema, value, root, path="$"):
    """Validate the keywords used in the record, question and answer schemas."""
    if "$ref" in schema:
        return _valid(root["$defs"][schema["$ref"].rsplit("/", 1)[1]], value, root, path)
    if "const" in schema and value != schema["const"]:
        raise Invalid(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        raise Invalid(f"{path}: not one of {schema['enum']}")
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is(kind, value) for kind in kinds):
            raise Invalid(f"{path}: expected {' or '.join(kinds)}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise Invalid(f"{path}: empty string")
        if schema.get("format") == "date-time":
            _time(value)
    if type(value) is int and value < schema.get("minimum", value):
        raise Invalid(f"{path}: below minimum")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise Invalid(f"{path}: too few items")
        for i, item in enumerate(value):
            _valid(schema.get("items", {}), item, root, f"{path}[{i}]")
    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                raise Invalid(f"{path}: missing {name}")
        if len(value) < schema.get("minProperties", 0):
            raise Invalid(f"{path}: too few properties")
        known, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
        for name, item in value.items():
            if name in known:
                _valid(known[name], item, root, f"{path}.{name}")
            elif extra is False:
                raise Invalid(f"{path}: unexpected {name}")
            elif isinstance(extra, dict):
                _valid(extra, item, root, f"{path}.{name}")
    if "oneOf" in schema:
        passed = 0
        for option in schema["oneOf"]:
            try:
                _valid(option, value, root, path)
                passed += 1
            except Invalid:
                pass
        if passed != 1:
            raise Invalid(f"{path}: must match exactly one alternative")


def _schema(kind):
    return json.loads((SCHEMAS / f"{kind}.schema.json").read_text(encoding="utf-8"))


def _key(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _semantics(record):
    kind = record["type"]
    if kind.startswith("read-binding"):
        size = len(record["reads"])
        if kind == "read-binding.v1":
            if size > 1 and "membership" not in record:
                raise Invalid("Legacy multi-read output needs membership")
        else:
            mode = record["kind"]
            if (mode == "aggregate") != ("membership" in record):
                raise Invalid("Only aggregates require membership")
            if (mode == "scalar" and size != 1) or (mode == "join" and size < 2):
                raise Invalid("Inconsistent read cardinality")
        if len({_key(r) for r in record["reads"]}) != size:
            raise Invalid("Repeated read identity")
    if kind == "effect-receipt.v2" and _time(record["availableAt"]) < _time(record["occurredAt"]):
        raise Invalid("Receipt available before commit")
    if kind == "coverage-declaration.v1":
        span = record["interval"]
        if span["from"] > span["through"] or _time(record["observedAt"]) >= _time(record["expires"]):
            raise Invalid("Invalid declaration interval or lifetime")
        end = span["from"] - 1
        for hole in sorted(record.get("holes", []), key=lambda x: x["from"]):
            if not end < hole["from"] <= hole["through"] <= span["through"]:
                raise Invalid("Overlapping, reversed or out-of-range coverage hole")
            end = hole["through"]


def admit(records, *, native=None, as_of=None):
    """Validate, collapse identical redeliveries and set conflicting IDs aside.

    Returns (records by type, conflicts). A conflict is two different payloads
    under one (type, source, id). Every variant is kept so that a question can
    tell whether the conflict touches its answer.
    """
    if not isinstance(records, list):
        raise Invalid("records must be an array")
    types = TYPES if native is None else NATIVE if native else LEGACY
    schemas = {kind: _schema(kind) for kind in types}
    seen = {}
    for i, record in enumerate(records):
        kind = record.get("type") if isinstance(record, dict) else None
        if not isinstance(kind, str) or kind not in schemas:
            raise Invalid(f"records[{i}]: unknown type {kind!r}")
        _valid(schemas[kind], record, schemas[kind], f"records[{i}]")
        _semantics(record)
        if as_of is not None:
            available = record.get("availableAt", record.get("observedAt", record.get("occurredAt")))
            if available and _time(available) > as_of:
                continue
        variants = seen.setdefault((kind, record["source"], record["id"]), {})
        variants[_key(record)] = record
    by_type = {kind: [] for kind in TYPES}
    conflicts = {}
    for key, indexed in sorted(seen.items()):
        variants = list(indexed.values())
        if len(variants) == 1:
            row = variants[0]
            by_type[key[0]].append(row)
        else:
            conflicts[key] = variants
    return by_type, conflicts


def _conflict_id(key):
    return {"type": key[0], "source": key[1], "id": key[2]}


def _reused(rows):
    contexts = {}
    for row in rows:
        identity = (row["source"], row["attempt"])
        context = _key([row.get("operation"), row.get("batch"), row.get("inputEvent"),
                        row["effect"]["commit"]])
        contexts.setdefault(identity, set()).add(context)
    return {identity for identity, values in contexts.items() if len(values) > 1}


# --- shared checks -----------------------------------------------------------

def _same_effect(receipt, source, record, version):
    effect = receipt["effect"]
    return (receipt["source"], effect["record"], effect["version"]) == (source, record, version)


def _contradiction(receipt, observations, as_of):
    """An observation disagrees with the receipt about the same record version."""
    effect = receipt["effect"]
    for obs in observations:
        if obs["source"] != receipt["source"] or _time(obs["observedAt"]) > as_of:
            continue
        for item in obs["items"]:
            if (item["record"], item["version"]) != (effect["record"], effect["version"]):
                continue
            pairs = (("commit", item, effect), ("value", item, effect), ("inputEvent", item, receipt))
            for name, seen, claimed in pairs:
                if name in seen and name in claimed and _key(seen[name]) != _key(claimed[name]):
                    return {"observation": obs["id"], "field": name}
    return None


def _corroborated(receipt, observations, as_of):
    effect = receipt["effect"]
    return any(obs["source"] == receipt["source"] and _time(obs["observedAt"]) <= as_of
               and any((i["record"], i["version"]) == (effect["record"], effect["version"]) for i in obs["items"])
               for obs in observations)


# --- trace -------------------------------------------------------------------

def trace(by_type, conflicts, question, *, native=False, future=()):
    """Follow one output back to record versions, then to operations."""
    output, as_of = question["output"], _time(question["asOf"])
    effect_type, binding_type = (NATIVE if native else LEGACY)[:2]
    def matches(row):
        return (question.get("source", row["source"]) == row["source"]
                and _key(row["output"]) == _key(output))
    touched = [_conflict_id(k) for k, v in conflicts.items()
               if k[0] == binding_type and any(map(matches, v))]
    bindings = [r for r in by_type[binding_type] if matches(r)]
    if touched or len(bindings) > 1:
        return {"ask": "trace", "grade": "unknown", "stopsAt": "output", "reads": [],
                "reason": "conflicting read bindings for this output", "conflicts": touched}
    if not bindings:
        return {"ask": "trace", "grade": "unknown", "stopsAt": "output", "reads": [],
                "missing": [binding_type], "conflicts": []}
    binding, reads, used = bindings[0], [], []
    reused = _reused(by_type[effect_type])
    for read in binding["reads"]:
        where = (read["source"], read["record"], read["version"])
        entry = {"source": where[0], "record": where[1], "version": where[2]}
        clash = [_conflict_id(k) for k, v in conflicts.items()
                 if k[0] == effect_type and any(_same_effect(r, *where) for r in v)]
        obs_clash = [_conflict_id(k) for k, v in conflicts.items()
                     if k[0] == "observation.v1" and k[1] == where[0]
                     and any((i["record"], i["version"]) == where[1:] for r in v for i in r["items"])]
        receipts = [r for r in by_type[effect_type] if _same_effect(r, *where)]
        used.extend(clash + obs_clash)
        if clash or len(receipts) > 1:
            entry.update(grade="unknown", reason="conflicting receipts for this record version")
        elif obs_clash:
            entry.update(grade="unknown", reason="conflicting observations for this record version")
        elif receipts and (where[0], receipts[0]["attempt"]) in reused:
            entry.update(grade="unknown", reason="reused attempt")
        elif not receipts and any(_same_effect(r, *where) for r in future):
            entry.update(grade="unknown", reason="commit after cutoff")
        elif not receipts:
            entry.update(grade="contributed", missing=effect_type)
        else:
            receipt = receipts[0]
            against = _contradiction(receipt, by_type["observation.v1"], as_of)
            if against:
                entry.update(grade="unknown", reason="receipt contradicted by an observation",
                             contradiction=against)
            elif "batch" in receipt:
                entry.update(grade="contributed", candidates=receipt["batch"]["operations"],
                             missing="per-effect receipt")
            elif not receipt["atomic"]:
                entry.update(grade="contributed", candidates=[receipt["operation"]],
                             missing="atomic " + effect_type)
            else:
                entry.update(grade="produced", operation=receipt["operation"], attempt=receipt["attempt"],
                             receipt=receipt["id"],
                             corroborated=_corroborated(receipt, by_type["observation.v1"], as_of))
                if "inputEvent" in receipt:
                    entry["inputEvent"] = receipt["inputEvent"]
                if "value" in receipt["effect"]:
                    entry["value"] = receipt["effect"]["value"]
        reads.append(entry)
    grade = min((r["grade"] for r in reads), key=GRADES.index)
    result = {"ask": "trace", "grade": grade, "binding": binding["id"], "producedBy": binding["producedBy"],
              "reads": reads, "conflicts": _ordered(used)}
    if binding.get("membership", {"complete": True})["complete"] is False:
        # Listed members did contribute, but the output is not fully explained.
        result["grade"] = min(grade, "related", key=GRADES.index)
        result["missing"] = ["complete membership"]
    return result


# --- effects -----------------------------------------------------------------

def _coverage(declarations, scope, as_of):
    """Return (level, uncovered ranges). Only a covering, current declaration counts."""
    lo, hi = scope["from"], scope["through"]
    mine = [d for d in declarations
            if d["source"] == scope["source"] and d["scope"]["stream"] == scope["stream"]]
    current = [d for d in mine if _time(d["observedAt"]) <= as_of < _time(d["expires"])]
    if not current:
        reason = "declaration expired or not yet made" if mine else "no declaration"
        return "partial", [{"from": lo, "through": hi, "reason": reason}]

    def gaps(d):
        found = []
        if lo < d["interval"]["from"]:
            found.append({"from": lo, "through": min(hi, d["interval"]["from"] - 1), "reason": "expired"})
        for hole in d.get("holes", []):
            if hole["from"] <= hi and hole["through"] >= lo:
                found.append({"from": max(lo, hole["from"]), "through": min(hi, hole["through"]), "reason": "hole"})
        if hi > d["interval"]["through"]:
            found.append({"from": max(lo, d["interval"]["through"] + 1), "through": hi, "reason": "pending"})
        return sorted(found, key=lambda g: g["from"])

    covering = [d for d in current if not gaps(d)]
    if covering:
        return max((d["level"] for d in covering), key=LEVELS.index), []
    best = min(current, key=lambda d: sum(g["through"] - g["from"] + 1 for g in gaps(d)))
    return "partial", gaps(best)


def _ordered(items):
    return [_conflict_id(k) for k in sorted({(i["type"], i["source"], i["id"]) for i in items})]


def effects(by_type, conflicts, question, *, native=False):
    """Count the committed effects attributed to one operation in one stream."""
    wanted, scope, as_of = question["operation"], question["scope"], _time(question["asOf"])
    if scope["from"] > scope["through"]:
        raise Invalid("question.scope: from is after through")

    def in_scope(source, position):
        return (position is not None and source == scope["source"] and position["stream"] == scope["stream"]
                and scope["from"] <= position["at"] <= scope["through"])

    def is_wanted(operation):
        return (operation.get("source", scope["source"]) == wanted.get("source", scope["source"])
                and operation["id"] == wanted["id"]
                and operation["revision"] == wanted.get("revision", operation["revision"]))

    level, uncovered = _coverage(by_type["coverage-declaration.v1"], scope, as_of)

    # Record versions an independent observer saw in this stream, by the cutoff.
    observed = {}
    for obs in by_type["observation.v1"]:
        if obs["source"] == scope["source"] and obs["stream"] == scope["stream"] and _time(obs["observedAt"]) <= as_of:
            for item in obs["items"]:
                if scope["from"] <= item["at"] <= scope["through"]:
                    observed.setdefault((item["record"], item["version"]), item)

    def placed(receipt):
        """A receipt's position in the stream: its own, or the observed one for the same record version."""
        effect = receipt["effect"]
        if "position" in effect:
            return effect["position"]["at"] if in_scope(receipt["source"], effect["position"]) else None
        item = observed.get((effect["record"], effect["version"])) if receipt["source"] == scope["source"] else None
        return item["at"] if item else None

    effect_type = NATIVE[0] if native else LEGACY[0]
    reused = _reused(by_type[effect_type])
    in_stream = [(r, placed(r)) for r in by_type[effect_type]]
    in_stream = [(r, at) for r, at in in_stream if at is not None]
    per_key = {}
    for receipt in by_type[effect_type]:
        if receipt["source"] != scope["source"]:
            continue
        key = (receipt["effect"]["record"], receipt["effect"]["version"])
        per_key[key] = per_key.get(key, 0) + 1
    found, ambiguous, handled = {}, [], set()
    for receipt, at in in_stream:
        key = (receipt["effect"]["record"], receipt["effect"]["version"])
        entry = {"record": key[0], "version": key[1], "at": at}
        handled.add(key)
        if per_key[key] > 1:
            ambiguous.append(dict(entry, reason="competing receipts for one record version", receipt=receipt["id"]))
        elif (receipt["source"], receipt["attempt"]) in reused:
            ambiguous.append(dict(entry, reason="reused attempt"))
        elif "batch" in receipt:
            ambiguous.append(dict(entry, reason="batch-level receipt"))
        elif not receipt["atomic"]:
            ambiguous.append(dict(entry, reason="non-atomic receipt"))
        elif _contradiction(receipt, by_type["observation.v1"], as_of):
            ambiguous.append(dict(entry, reason="receipt contradicted by an observation"))
        elif is_wanted(receipt["operation"]):
            found[key] = dict(entry, attempt=receipt["attempt"], receipt=receipt["id"])
    touched = []
    contested = set()
    for key, variants in conflicts.items():
        if key[1] != scope["source"]:
            continue
        if key[0] == effect_type and any(placed(r) is not None or
                (r["effect"]["record"], r["effect"]["version"]) in handled for r in variants):
            touched.append(_conflict_id(key))
            ambiguous.append({"reason": "conflicting payloads under one receipt ID", "receipt": key[2]})
            contested.update((r["effect"]["record"], r["effect"]["version"]) for r in variants)
            for r in variants:
                found.pop((r["effect"]["record"], r["effect"]["version"]), None)
        if key[0] == "coverage-declaration.v1" and any(
                r["scope"]["stream"] == scope["stream"] and r["interval"]["from"] <= scope["through"]
                and r["interval"]["through"] >= scope["from"] and as_of < _time(r["expires"]) for r in variants):
            touched.append(_conflict_id(key))
            level = "partial"
            uncovered = [{"from": scope["from"], "through": scope["through"], "reason": "conflicting declarations"}]
        if key[0] == "observation.v1":
            affected = {(i["record"], i["version"]) for r in variants for i in r["items"]
                        if (i["record"], i["version"]) in handled or
                        (r["stream"] == scope["stream"] and scope["from"] <= i["at"] <= scope["through"])}
            if affected:
                touched.append(_conflict_id(key))
                for version in affected:
                    found.pop(version, None)
                contested.update(affected)
                ambiguous.append({"reason": "conflicting observations"})
    for key, item in observed.items():
        if key not in handled and key not in contested:
            entry = {"record": key[0], "version": key[1], "at": item["at"], "reason": "observed effect with no receipt"}
            if "reference" in item:
                entry["reference"] = item["reference"]
            ambiguous.append(entry)
    ambiguous.sort(key=lambda e: (e.get("at", -1), str(e.get("record", "")), e.get("receipt", "")))
    listed = sorted(found.values(), key=lambda e: e["at"])
    exact = len(listed) if level == "settled" and not ambiguous and not touched else None
    return {"ask": "effects", "operation": wanted, "coverage": level, "atLeast": len(listed), "exact": exact,
            "effects": listed, "ambiguous": ambiguous, "ambiguousCount": len(ambiguous),
            "uncovered": uncovered, "conflicts": _ordered(touched)}


# --- entry points ------------------------------------------------------------

def answer(case):
    if not isinstance(case, dict) or not isinstance(case.get("question"), dict):
        raise Invalid("A case needs records and a question")
    question = case["question"]
    native = "format" in case
    if native and (case["format"] != FORMAT or set(case) - {"format", "records", "question", "title", "expected", "origin"}):
        raise Invalid("Unsupported bundle format or field")
    schema = _schema("question.v2")
    _valid(schema, question, schema, "question")
    if native and "source" not in question.get("operation", question):
        raise Invalid("Missing source namespace")
    as_of = _time(question["asOf"])
    by_type, conflicts = admit(case.get("records"), native=native, as_of=as_of)
    try:
        if question.get("ask") == "trace":
            future = [r for r in case["records"] if "effect" in r and _time(r["occurredAt"]) > as_of]
            result = trace(by_type, conflicts, question, native=native, future=future)
        else:
            result = effects(by_type, conflicts, question, native=native)
        schema = _schema("answer.v2")
        _valid(schema, result, schema, "answer")
        return result
    except (KeyError, TypeError) as exc:
        raise Invalid(f"Malformed question: {exc}") from exc


def contains(actual, expected):
    """Every expected key is present with the expected value. Lists match by position."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(k in actual and contains(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(contains(a, e) for a, e in zip(actual, expected)))
    return type(actual) is type(expected) and actual == expected


def decode(text):
    def pairs(items):
        keys = [k for k, _ in items]
        if len(set(keys)) != len(keys):
            raise Invalid("Duplicate JSON member")
        return dict(items)
    def reject(value):
        raise Invalid(f"Invalid number {value}")
    return json.loads(text, object_pairs_hook=pairs, parse_constant=reject)


def load(path):
    try:
        return decode(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Invalid(f"Cannot read {path}: {exc}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="A case file, or a corpus directory with --check")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Compare every case with its expected answer")
    mode.add_argument("--jsonl", action="store_true", help="Answer a file of native bundles, one per line")
    args = parser.parse_args(argv)
    try:
        if args.jsonl:
            results = []
            with args.path.open(encoding="utf-8") as stream:
                for line in stream:
                    bundle = decode(line)
                    if not isinstance(bundle, dict) or set(bundle) != {"format", "records", "question"}:
                        raise Invalid("Expected a native bundle")
                    results.append(json.dumps(answer(bundle), sort_keys=True))
            if not results:
                raise Invalid("No bundles")
            print("\n".join(results))
            return 0
        if not args.check:
            print(json.dumps(answer(load(args.path)), indent=2))
            return 0
        failed = 0
        paths = sorted(args.path.glob("*.json"))
        if not paths:
            raise Invalid("No conformance cases")
        for path in paths:
            case = load(path)
            ok = contains(answer(case), case["expected"])
            failed += not ok
            print(f"{'pass' if ok else 'FAIL'}  {path.stem}")
        return 1 if failed else 0
    except (OSError, ValueError, KeyError, RecursionError) as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
