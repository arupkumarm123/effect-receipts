"""Tests for the reference consumer. Run from the repository root:

    python3 -m unittest discover -s reference -v
"""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import consumer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CORPUS = sorted((ROOT / "corpus").glob("*.json"))


def case(prefix):
    path, = [p for p in CORPUS if p.name.startswith(prefix)]
    return consumer.load(path)


def without(data, kind, record_id=None):
    data = copy.deepcopy(data)
    data["records"] = [r for r in data["records"]
                       if not (r["type"] == kind and record_id in (None, r["id"]))]
    return data


class Corpus(unittest.TestCase):
    def test_every_case_returns_its_expected_answer(self):
        self.assertGreaterEqual(len(CORPUS), 25)
        for path in CORPUS:
            with self.subTest(case=path.stem):
                data = consumer.load(path)
                self.assertTrue(consumer.contains(consumer.answer(data), data["expected"]))

    def test_expected_answers_depend_on_the_records(self):
        # Three cases expect the same abstention an empty bundle gives. That is their point.
        abstain_on_nothing = {"06-lost-reply-no-observation", "07-empty-lookup-partial",
                              "14-output-without-read-binding"}
        for path in CORPUS:
            data = consumer.load(path)
            empty = consumer.answer(dict(data, records=[]))
            with self.subTest(case=path.stem):
                self.assertEqual(consumer.contains(empty, data["expected"]), path.stem in abstain_on_nothing)

    def test_record_order_and_redelivery_do_not_change_any_answer(self):
        for path in CORPUS:
            data = consumer.load(path)
            again = dict(data, records=data["records"][::-1] + data["records"])
            with self.subTest(case=path.stem):
                self.assertEqual(consumer.answer(again), consumer.answer(data))

    def test_command_line_exit_codes(self):
        run = lambda *args: subprocess.run([sys.executable, str(ROOT / "reference" / "consumer.py"), *args],
                                           capture_output=True, text=True)
        self.assertEqual(run("--check", str(ROOT / "corpus")).returncode, 0)
        self.assertEqual(run(str(CORPUS[0])).returncode, 0)
        self.assertEqual(run(str(ROOT / "README.md")).returncode, 2)


class Abstention(unittest.TestCase):
    def test_exact_count_needs_settled_coverage(self):
        data = case("02")
        self.assertEqual(consumer.answer(data)["exact"], 2)
        answer = consumer.answer(without(data, "coverage-declaration.v1"))
        self.assertEqual((answer["coverage"], answer["atLeast"], answer["exact"]), ("partial", 2, None))

    def test_absence_needs_settled_coverage(self):
        data = case("08")
        self.assertEqual(consumer.answer(data)["exact"], 0)
        self.assertIsNone(consumer.answer(without(data, "coverage-declaration.v1"))["exact"])

    def test_an_observed_effect_without_a_receipt_blocks_an_exact_count(self):
        answer = consumer.answer(without(case("02"), "effect-receipt.v1", "rcpt-m2"))
        self.assertEqual((answer["atLeast"], answer["exact"], answer["ambiguousCount"]), (1, None, 1))

    def test_a_hole_in_the_declared_interval_is_not_covered(self):
        data = case("02")
        next(r for r in data["records"] if r["type"] == "coverage-declaration.v1")["holes"] = [{"from": 40, "through": 60}]
        answer = consumer.answer(data)
        self.assertEqual(answer["uncovered"], [{"from": 40, "through": 60, "reason": "hole"}])
        self.assertIsNone(answer["exact"])

    def test_a_declaration_for_another_stream_or_source_does_not_apply(self):
        for field, value in (("source", "stock-us"), ("scope", {"stream": "stock_movements/east"})):
            data = case("02")
            next(r for r in data["records"] if r["type"] == "coverage-declaration.v1")[field] = value
            with self.subTest(field=field):
                self.assertIsNone(consumer.answer(data)["exact"])

    def test_a_different_operation_revision_is_not_counted(self):
        data = case("02")
        data["question"]["operation"]["revision"] = 2
        self.assertEqual(consumer.answer(data)["atLeast"], 0)

    def test_two_receipts_for_one_record_version_attribute_neither(self):
        data = case("02")
        rival = copy.deepcopy(next(r for r in data["records"] if r.get("id") == "rcpt-m2"))
        rival.update(id="rcpt-m2-rival", operation={"id": "adjustment-97", "revision": 1})
        data["records"].append(rival)
        answer = consumer.answer(data)
        self.assertEqual((answer["atLeast"], answer["exact"], answer["ambiguousCount"]), (1, None, 2))


class Trace(unittest.TestCase):
    def test_each_missing_record_lowers_the_grade_one_step(self):
        full = case("16")
        self.assertEqual(consumer.answer(full)["grade"], "produced")
        self.assertEqual(consumer.answer(without(full, "effect-receipt.v1"))["grade"], "contributed")
        self.assertEqual(consumer.answer(without(full, "read-binding.v1"))["grade"], "unknown")

    def test_a_receipt_that_disagrees_with_the_observed_value_is_not_used(self):
        data = case("16")
        next(r for r in data["records"] if r["type"] == "effect-receipt.v1")["effect"]["value"] = 250
        answer = consumer.answer(data)
        self.assertEqual(answer["grade"], "unknown")
        self.assertEqual(answer["reads"][0]["contradiction"], {"observation": "obs-ledger", "field": "value"})

    def test_an_observation_made_after_the_cutoff_is_ignored(self):
        data = case("15")
        next(r for r in data["records"] if r["type"] == "observation.v1")["observedAt"] = "2026-07-03T00:00:00Z"
        answer = consumer.answer(data)
        self.assertEqual((answer["grade"], answer["reads"][0]["corroborated"]), ("produced", False))

    def test_competing_receipts_or_bindings_give_unknown(self):
        data = case("16")
        rival = copy.deepcopy(next(r for r in data["records"] if r["type"] == "effect-receipt.v1"))
        rival.update(id="rcpt-rival", operation={"id": "loan-L9", "revision": 1})
        self.assertEqual(consumer.answer(dict(data, records=data["records"] + [rival]))["grade"], "unknown")
        other = copy.deepcopy(next(r for r in data["records"] if r["type"] == "read-binding.v1"))
        other.update(id="rb-rival", reads=[{"source": "loan-ledger", "record": "ledger/L2", "version": 702}])
        answer = consumer.answer(dict(data, records=data["records"] + [other]))
        self.assertEqual((answer["grade"], answer["stopsAt"]), ("unknown", "output"))

    def test_incomplete_membership_caps_the_output_at_related(self):
        data = case("16")
        next(r for r in data["records"] if r["type"] == "read-binding.v1")["membership"] = {"complete": False}
        answer = consumer.answer(data)
        self.assertEqual((answer["grade"], answer["reads"][0]["grade"]), ("related", "produced"))

    def test_a_shared_reference_never_attributes_an_effect(self):
        answer = consumer.answer(case("11"))
        self.assertEqual((answer["atLeast"], answer["effects"]), (0, []))


class Admission(unittest.TestCase):
    def reject(self, change):
        data = case("16")
        change(data)
        with self.assertRaises(consumer.Invalid):
            consumer.answer(data)

    def test_malformed_records_are_refused_with_no_answer(self):
        receipt = lambda d: next(r for r in d["records"] if r["type"] == "effect-receipt.v1")
        self.reject(lambda d: receipt(d).pop("atomic"))
        self.reject(lambda d: receipt(d).pop("operation"))
        self.reject(lambda d: receipt(d).update(batch={"operations": [{"id": "a", "revision": 1}, {"id": "b", "revision": 1}]}))
        self.reject(lambda d: receipt(d).update(note="extra"))
        self.reject(lambda d: receipt(d).update(occurredAt="2026-06-30 18:00"))
        self.reject(lambda d: receipt(d)["effect"].update(version=7.5))
        self.reject(lambda d: receipt(d).update(atomic=1))
        self.reject(lambda d: d["records"].append({"type": "journal.v0", "id": "x", "source": "y"}))
        self.reject(lambda d: d["question"].update(ask="guess"))
        self.reject(lambda d: d["question"].pop("asOf"))

    def test_duplicate_json_members_are_refused(self):
        path = ROOT / "reference" / "_duplicate.tmp.json"
        path.write_text('{"records": [], "records": [], "question": {}}', encoding="utf-8")
        try:
            with self.assertRaises(consumer.Invalid):
                consumer.load(path)
        finally:
            path.unlink()

    def test_contains_is_strict(self):
        self.assertFalse(consumer.contains({"exact": 0}, {"exact": None}))
        self.assertFalse(consumer.contains({"exact": 1}, {"exact": True}))
        self.assertFalse(consumer.contains({"reads": [{}, {}]}, {"reads": [{}]}))
        self.assertTrue(consumer.contains({"a": 1, "b": 2}, {"a": 1}))


class SchemaAgreement(unittest.TestCase):
    """The built-in validator is a subset. Where jsonschema is installed, check the two agree."""

    def test_corpus_records_validate_under_jsonschema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        validators = {}
        for kind in consumer.TYPES:
            schema = json.loads((ROOT / "schemas" / f"{kind}.schema.json").read_text(encoding="utf-8"))
            jsonschema.Draft202012Validator.check_schema(schema)
            validators[kind] = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
        count = 0
        for path in CORPUS:
            for record in consumer.load(path)["records"]:
                validators[record["type"]].validate(record)
                count += 1
        self.assertGreater(count, 30)
        bad = [dict(case("16")["records"][1], atomic="yes"), {k: v for k, v in case("16")["records"][1].items() if k != "attempt"}]
        for record in bad:
            self.assertFalse(validators["effect-receipt.v1"].is_valid(record))
            with self.assertRaises(consumer.Invalid):
                consumer.admit([record])


if __name__ == "__main__":
    unittest.main(verbosity=2)
