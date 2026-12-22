"""Interoperability checks for 0.2 including independent Draft 2020-12 validation."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_consumer import case, consumer, CORPUS, ROOT


def bundle(prefix):
    doc = case(prefix)
    return {key: doc[key] for key in ("format", "question", "records")}


class Native(unittest.TestCase):
    def test_profile_and_source_are_explicit(self):
        for mutate in (lambda d: d.update(format="unknown"), lambda d: d.pop("format"),
                       lambda d: d["question"].pop("source"),
                       lambda d: d["question"].update(extra=True),
                       lambda d: d["records"][0].pop("kind"),
                       lambda d: d["records"][1]["operation"].pop("source"),
                       lambda d: d["records"][1].update(type="effect-receipt.v1")):
            data = bundle("B01")
            mutate(data)
            with self.assertRaises(consumer.Invalid):
                consumer.answer(data)
        data = bundle("B05")
        data["question"]["operation"]["source"] = "unrelated"
        self.assertEqual(consumer.answer(data)["exact"], 0)

    def test_future_availability_does_not_rewrite_history(self):
        data = bundle("B01")
        data["records"][1]["availableAt"] = "2026-07-01T01:00:00+00:00"
        self.assertEqual(consumer.answer(data)["grade"], "contributed")
        data["records"][0]["availableAt"] = "2026-07-01T00:00:00.000001Z"
        self.assertEqual(consumer.answer(data)["stopsAt"], "output")
        data["question"]["asOf"] = "2026-07-01T02:00:00+01:00"
        self.assertEqual(consumer.answer(data)["grade"], "produced")
        data["records"][1]["availableAt"] = "2020-01-01T00:00:00Z"
        with self.assertRaises(consumer.Invalid):
            consumer.answer(data)

    def test_time_and_question_syntax(self):
        for changes in ({"asOf": "2026-07-01"}, {"asOf": "2026-07-01 01:02:03+00:00"},
                        {"asOf": "2026-07-01T00:00:00.0000001Z"}, {"operation": {}},
                        {"output": {"value": []}}):
            data = bundle("B01")
            data["question"].update(changes)
            with self.assertRaises(consumer.Invalid):
                consumer.answer(data)
        data = bundle("B05")
        data["question"]["scope"]["through"] = False
        with self.assertRaises(consumer.Invalid):
            consumer.answer(data)

    def test_join_and_singleton_aggregate(self):
        data = bundle("B01")
        binding = data["records"][0]
        binding.pop("membership")
        with self.assertRaises(consumer.Invalid):
            consumer.answer(data)
        binding["kind"] = "join"
        self.assertEqual(consumer.answer(data)["grade"], "produced")
        binding["reads"].pop()
        with self.assertRaises(consumer.Invalid):
            consumer.answer(data)
        binding.update(kind="aggregate", membership={"complete": False})
        self.assertEqual(consumer.answer(data)["grade"], "related")
        binding["reads"] *= 2
        with self.assertRaises(consumer.Invalid):
            consumer.answer(data)

    def test_invalid_lifetime_and_holes(self):
        for changes in (dict(expires="2026-07-01T01:00:00Z"), dict(interval={"from": 2, "through": 1}),
                        dict(holes=[{"from": 0, "through": 1}]), dict(holes=[{"from": 1, "through": 2}]*2)):
            data = bundle("B05")
            data["records"][1].update(changes)
            with self.assertRaises(consumer.Invalid):
                consumer.answer(data)

    def test_conflicting_observations_do_not_establish_absence(self):
        data = bundle("B05")
        rival = copy.deepcopy(data["records"][0])
        rival["items"][0]["value"] = 444
        data["records"].append(rival)
        result = consumer.answer(data)
        self.assertIsNone(result["exact"])
        self.assertEqual(result["atLeast"], 0)
        self.assertEqual(result["conflicts"][0]["type"], "observation.v1")
        self.assertEqual(result, consumer.answer(dict(data, records=data["records"][::-1])))

    def test_reuse_and_late_delivery_do_not_inflate_counts(self):
        data = bundle("B05")
        data["records"][-1]["attempt"] = data["records"][-2]["attempt"]
        result = consumer.answer(data)
        self.assertEqual((result["exact"], result["atLeast"]), (None, 0))
        data["records"][-1]["availableAt"] = "2027-01-01T00:00:00Z"
        result = consumer.answer(data)
        self.assertEqual((result["exact"], result["atLeast"]), (None, 1))

    def test_jsonl_no_partial_success(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "capture.jsonl"
            cmd = [sys.executable, str(ROOT / "reference" / "consumer.py"), "--jsonl", str(path)]
            path.write_text(json.dumps(bundle("B01")) + "\n" + json.dumps(bundle("B05")) + "\n")
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(len(result.stdout.splitlines()), 2)
            path.write_text(path.read_text() + '{"bad":true}\n')
            failed = subprocess.run(cmd, capture_output=True)
            self.assertEqual((failed.returncode, failed.stdout), (2, b""))

    def test_external_schema_validation(self):
        try:
            from jsonschema import Draft202012Validator, FormatChecker
            from referencing import Registry, Resource
        except ImportError:
            self.skipTest("Install jsonschema with referencing for cross-validation")
        schemas = {}
        registry = Registry()
        for path in (ROOT / "schemas").glob("*.schema.json"):
            schema = consumer.load(path)
            Draft202012Validator.check_schema(schema)
            registry = registry.with_resource(schema["$id"], Resource.from_contents(schema))
            schemas[path.name.split(".")[0]] = schema
        def validator(name):
            return Draft202012Validator(schemas[name], registry=registry, format_checker=FormatChecker())
        request, response = validator("bundle"), validator("answer")
        for path in CORPUS:
            data = consumer.load(path)
            if data.get("format"):
                request.validate({k: data[k] for k in ("format", "question", "records")})
            response.validate(consumer.answer(data))
        doc = bundle("B01")
        doc["question"].pop("source")
        self.assertFalse(request.is_valid(doc))
