"""Check the real reference verifier and published compatibility surface."""
import unittest

from guard import Checkout, violations


class ConsumerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Checkout()
        cls.app.scan()

    def reject(self, p, source, rule):
        errors = violations(self.app.policy, self.app.scan({p: source}), self.app.registry)
        self.assertTrue(any(rule in e and p in e for e in errors), errors[:4])

    def test_standalone_consumer(self):
        p = "reference/consumer.py"
        for code, rule in [
            ("from rp_lab import native", "dependency"),
            ("def f():\n    from clearfile.lineage import effects", "dependency"),
            ("import sqlite3", "dependency"),
            ("import importlib as i\nx = i.import_module(name)", "dynamic"),
            ("conn.execute('SELECT * FROM cf_checks')", "sql"),
            ("def leak():\n    return cursor", "handle"),
        ]:
            with self.subTest(code=code):
                self.reject(p, self.app.sources[p] + "\n" + code + "\n", rule)

    def test_wire_and_expected_answers_are_reviewed_separately(self):
        p = "reference/consumer.py"
        self.reject(p, self.app.sources[p].replace("effect-receipts/0.2", "effect-receipts/0.3"), "wire")
        self.reject(p, self.app.sources[p].replace('"produced"', '"verified"'), "binding")
        for prefix in ("corpus/", "schemas/"):
            name = next(x for x in self.app.sources if x.startswith(prefix))
            self.reject(name, self.app.sources[name] + "\n", "fixture")
            self.assertTrue(self.app.inventory(set(self.app.sources) - {name}))
        self.assertTrue(self.app.inventory(set(self.app.sources) | {"reference/sub/new.py"}))

    def test_existing_import_can_be_aliased(self):
        p = "reference/consumer.py"
        change = {p: self.app.sources[p] + "\nimport json as decoder\n"}
        self.assertFalse(violations(self.app.policy, self.app.scan(change), self.app.registry))
