#!/usr/bin/env python3
"""Reference consumer for effect-receipts draft 0.1. Python 3.11+, standard library only.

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
import sys
from datetime import datetime
from pathlib import Path

SCHEMAS = Path(__file__).resolve().parent.parent / "schemas"
GRADES = ("unknown", "related", "contributed", "produced")
LEVELS = ("partial", "attempts-complete", "settled")
TYPES = ("effect-receipt.v1", "read-binding.v1", "coverage-declaration.v1", "observation.v1")


class Invalid(ValueError):
    """The bundle cannot be checked. No answer is produced."""


# --- admission ---------------------------------------------------------------

def _time(text):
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
    """A small JSON Schema subset: enough for the four record schemas."""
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


def admit(records):
    """Validate, collapse identical redeliveries and set conflicting IDs aside.

    Returns (records by type, conflicts). A conflict is two different payloads
    under one (type, source, id). Every variant is kept so that a question can
    tell whether the conflict touches its answer.
    """
    if not isinstance(records, list):
        raise Invalid("records must be an array")
    schemas = {kind: _schema(kind) for kind in TYPES}
    seen = {}
    for i, record in enumerate(records):
        kind = record.get("type") if isinstance(record, dict) else None
        if kind not in schemas:
            raise Invalid(f"records[{i}]: unknown type {kind!r}")
        _valid(schemas[kind], record, schemas[kind], f"records[{i}]")
        variants = seen.setdefault((kind, record["source"], record["id"]), [])
        if record not in variants:
            variants.append(record)
    by_type = {kind: [] for kind in TYPES}
    conflicts = {}
    for key, variants in sorted(seen.items()):
        if len(variants) == 1:
            by_type[key[0]].append(variants[0])
        else:
            conflicts[key] = variants
    return by_type, conflicts


def _conflict_id(key):
    return {"type": key[0], "source": key[1], "id": key[2]}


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
                if name in seen and name in claimed and seen[name] != claimed[name]:
                    return {"observation": obs["id"], "field": name}
    return None


def _corroborated(receipt, observations, as_of):
    effect = receipt["effect"]
    return any(obs["source"] == receipt["source"] and _time(obs["observedAt"]) <= as_of
               and any((i["record"], i["version"]) == (effect["record"], effect["version"]) for i in obs["items"])
               for obs in observations)


# --- trace -------------------------------------------------------------------

def trace(by_type, conflicts, question):
    """Follow one output back to record versions, then to operations."""
    output, as_of = question["output"], _time(question["asOf"])
    touched = [_conflict_id(k) for k, v in conflicts.items()
               if k[0] == "read-binding.v1" and any(r["output"] == output for r in v)]
    bindings = [r for r in by_type["read-binding.v1"] if r["output"] == output]
    if touched or len(bindings) > 1:
        return {"ask": "trace", "grade": "unknown", "stopsAt": "output", "reads": [],
                "reason": "conflicting read bindings for this output", "conflicts": touched}
    if not bindings:
        return {"ask": "trace", "grade": "unknown", "stopsAt": "output", "reads": [],
                "missing": ["read-binding.v1"], "conflicts": []}
    binding, reads, used = bindings[0], [], []
    for read in binding["reads"]:
        where = (read["source"], read["record"], read["version"])
        entry = {"source": where[0], "record": where[1], "version": where[2]}
        clash = [_conflict_id(k) for k, v in conflicts.items()
                 if k[0] == "effect-receipt.v1" and any(_same_effect(r, *where) for r in v)]
        receipts = [r for r in by_type["effect-receipt.v1"] if _same_effect(r, *where)]
        if clash or len(receipts) > 1:
            entry.update(grade="unknown", reason="conflicting receipts for this record version")
            used.extend(clash)
        elif not receipts:
            entry.update(grade="contributed", missing="effect-receipt.v1")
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
                             missing="atomic effect-receipt.v1")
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
              "reads": reads, "conflicts": used}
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


def effects(by_type, conflicts, question):
    """Count the committed effects attributed to one operation in one stream."""
    wanted, scope, as_of = question["operation"], question["scope"], _time(question["asOf"])
    if scope["from"] > scope["through"]:
        raise Invalid("question.scope: from is after through")

    def in_scope(source, position):
        return (position is not None and source == scope["source"] and position["stream"] == scope["stream"]
                and scope["from"] <= position["at"] <= scope["through"])

    def is_wanted(operation):
        return operation["id"] == wanted["id"] and operation["revision"] == wanted.get("revision", operation["revision"])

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

    in_stream = [(r, placed(r)) for r in by_type["effect-receipt.v1"]]
    in_stream = [(r, at) for r, at in in_stream if at is not None]
    per_key = {}
    for receipt, _ in in_stream:
        key = (receipt["effect"]["record"], receipt["effect"]["version"])
        per_key[key] = per_key.get(key, 0) + 1
    found, ambiguous, handled = {}, [], set()
    for receipt, at in in_stream:
        key = (receipt["effect"]["record"], receipt["effect"]["version"])
        entry = {"record": key[0], "version": key[1], "at": at}
        handled.add(key)
        if per_key[key] > 1:
            ambiguous.append(dict(entry, reason="competing receipts for one record version", receipt=receipt["id"]))
        elif "batch" in receipt:
            ambiguous.append(dict(entry, reason="batch-level receipt"))
        elif not receipt["atomic"]:
            ambiguous.append(dict(entry, reason="non-atomic receipt"))
        elif _contradiction(receipt, by_type["observation.v1"], as_of):
            ambiguous.append(dict(entry, reason="receipt contradicted by an observation"))
        elif is_wanted(receipt["operation"]):
            found[key] = dict(entry, attempt=receipt["attempt"], receipt=receipt["id"])
    touched = []
    for key, variants in conflicts.items():
        if key[0] == "effect-receipt.v1" and any(placed(r) is not None for r in variants):
            touched.append(_conflict_id(key))
            ambiguous.append({"reason": "conflicting payloads under one receipt ID", "receipt": key[2]})
            handled.update((r["effect"]["record"], r["effect"]["version"]) for r in variants)
    for key, item in observed.items():
        if key not in handled:
            entry = {"record": key[0], "version": key[1], "at": item["at"], "reason": "observed effect with no receipt"}
            if "reference" in item:
                entry["reference"] = item["reference"]
            ambiguous.append(entry)
    ambiguous.sort(key=lambda e: (e.get("at", -1), str(e.get("record", "")), e.get("receipt", "")))
    listed = sorted(found.values(), key=lambda e: e["at"])
    exact = len(listed) if level == "settled" and not ambiguous else None
    return {"ask": "effects", "operation": wanted, "coverage": level, "atLeast": len(listed), "exact": exact,
            "effects": listed, "ambiguous": ambiguous, "ambiguousCount": len(ambiguous),
            "uncovered": uncovered, "conflicts": touched}


# --- entry points ------------------------------------------------------------

def answer(case):
    if not isinstance(case, dict) or not isinstance(case.get("question"), dict):
        raise Invalid("A case needs records and a question")
    by_type, conflicts = admit(case.get("records"))
    question = case["question"]
    try:
        if question.get("ask") == "trace":
            return trace(by_type, conflicts, question)
        if question.get("ask") == "effects":
            return effects(by_type, conflicts, question)
    except (KeyError, TypeError) as exc:
        raise Invalid(f"Malformed question: {exc}") from exc
    raise Invalid("question.ask must be trace or effects")


def contains(actual, expected):
    """Every expected key is present with the expected value. Lists match by position."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(k in actual and contains(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(contains(a, e) for a, e in zip(actual, expected)))
    return type(actual) is type(expected) and actual == expected


def load(path):
    def pairs(items):
        keys = [k for k, _ in items]
        if len(set(keys)) != len(keys):
            raise Invalid("Duplicate JSON member")
        return dict(items)
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs)
    except (OSError, json.JSONDecodeError) as exc:
        raise Invalid(f"Cannot read {path}: {exc}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="A case file, or a corpus directory with --check")
    parser.add_argument("--check", action="store_true", help="Compare every case with its expected answer")
    args = parser.parse_args(argv)
    try:
        if not args.check:
            print(json.dumps(answer(load(args.path)), indent=2))
            return 0
        failed = 0
        for path in sorted(args.path.glob("*.json")):
            case = load(path)
            ok = contains(answer(case), case["expected"])
            failed += not ok
            print(f"{'pass' if ok else 'FAIL'}  {path.stem}")
        return 1 if failed else 0
    except Invalid as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
