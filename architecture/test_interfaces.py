"""Exercise the production checkout with coordinated source and manifest edits in memory."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from guard import Checkout, violations


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Checkout()
        cls.clean = cls.app.scan()

    def check(self, policy, changes=None):
        with patch.object(self.app, "policy", policy):
            result = self.app.scan(changes) if changes else self.clean
            return violations(policy, result, self.app.registry)

    def inject(self, path, code, name, policy):
        policy["dependencies"].setdefault(path, []).append(name)
        errors = self.check(policy, {path: self.app.sources[path] + "\n" + code + "\n"})
        self.assertFalse(any("undeclared" in e for e in errors), errors)
        return errors

    def shape_change(self, path, before, after):
        text = self.app.sources[path]
        self.assertIn(before, text)
        errors = self.check(self.app.policy, {path: text.replace(before, after, 1)})
        self.assertIn(path + ": public interface shape changed or missing", errors)

    def test_standalone_even_after_editing_dependency_and_stdlib_lists(self):
        p = "reference/consumer.py"
        for code, name in [
            ("from rp_lab import native", "rp_lab.native"),
            ("def read():\n    from clearfile.lineage import effects as native", "clearfile.lineage.effects"),
            ("import sqlite3", "sqlite3"),
            ("import psycopg2 as pg", "psycopg2"),
            ("import socket", "socket"),
            ("from urllib.request import urlopen", "urllib.request.urlopen"),
            ("from subprocess import run as start", "subprocess.run"),
        ]:
            with self.subTest(name):
                policy = deepcopy(self.app.policy)
                policy["stdlib"].append(name.split(".")[0])
                errors = self.inject(p, code, name, policy)
                self.assertIn(f"{p}: prohibited standalone consumer dependency {name}", errors)

    def test_a_second_consumer_module_cannot_act_as_a_bridge(self):
        p = "reference/helper.py"
        policy = deepcopy(self.app.policy)
        policy["owners"][p] = "Consumer"
        policy["dependencies"][p] = ["rp_lab.native"]
        policy["_modules"]["reference.helper"] = p
        with patch.object(self.app, "policy", policy):
            result = self.app.scan()
            result.merge(self.app.inspect(p, "from rp_lab import native as lib"))
            errors = violations(policy, result, self.app.registry)
        self.assertIn(f"{p}: prohibited standalone consumer dependency rp_lab.native", errors)

    def test_consumer_protocol_and_approved_alias(self):
        p = "reference/consumer.py"
        self.shape_change(p, "def answer(case)", "def answer(case, writer)")
        self.assertEqual([], self.check(self.app.policy, {p: self.app.sources[p] + "\nimport json as decoder\n"}))
