"""Protect exception history, review deadlines and changes to the checker itself."""
from datetime import date
from unittest.mock import patch
import os
import json
import unittest

from guard import RULES, registered, ratchet
from governance import ADOPTION, check_lifecycle, parse, preflight, review_required


def entry(row, **changes):
    return json.dumps(dict(row, **changes))


def ledger(row, **changes):
    return registered(entry(row, **changes))


class Governance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.life = parse((RULES / "lifecycle.json").read_text())
        cls.text = (RULES / "sites.jsonl").read_text()
        cls.rows = list(map(parse, cls.text.splitlines()))
        cls.repo = cls.life["repository"]
        cls.sample = next((r for r in cls.rows if r["disposition"] != "contract"), cls.rows[0])
        cls.followup = RULES / "w02-review.jsonl"

    def test_real_record_cannot_be_reclassified_or_postponed(self):
        row = self.sample
        if self.repo == "clearfile-main":
            row = next((r for r in self.rows if r["site"][0] == "scripts/reporting_runtime.py"
                        and r["site"][3] == "sql" and r["disposition"] == "W08"), row)
        change = "contract" if row["disposition"] != "contract" else "W08"
        for edit in [dict(disposition=change), dict(reviewer="replacement"), dict(risk="other"),
                     dict(review="2026-11-01"), dict(w00=[["another", "query", "W07"]])]:
            with self.subTest(change=edit):
                old, new = ledger(row), ledger(row, **edit)
                self.assertEqual(old, new)  # Matching observation counts alone are insufficient.
                self.assertTrue(any("metadata" in e for e in ratchet(old, new)))
        early = ledger(row, disposition="W03")
        self.assertTrue(ratchet(early, ledger(row, disposition="W08")))
        self.assertTrue(ratchet(early, ledger(row, disposition="W03", count=row["count"] + 1)))
        self.assertFalse(ratchet(early, registered("")))
        self.assertFalse(ratchet(early, early))

    def test_deadline_by_milestone_or_explicit_expiry(self):
        row = dict(self.sample, disposition="W04", expires="2027-01-02")
        current = ledger(row)
        life = dict(self.life, completedThrough="W03")
        self.assertFalse(check_lifecycle(current, life, "", date(2027, 1, 1)))
        self.assertTrue(check_lifecycle(current, life, "", date(2027, 1, 2)))
        self.assertTrue(check_lifecycle(current, dict(self.life, completedThrough="W04"),
                                        "", date(2027, 1, 1)))
        self.assertTrue(ratchet(current, ledger(row, expires="2027-01-03")))
        self.assertTrue(check_lifecycle(current, dict(self.life, maintainers={}), "", date(2027, 1, 1)))

    def test_bad_review_and_duplicate_keys_fail_closed(self):
        for patch in [dict(reviewer=" "), dict(disposition="W99"), dict(review="2026-02-30"),
                      dict(count=True), dict(expiry="later"), dict(risk=None)]:
            with self.subTest(change=patch), self.assertRaises(ValueError):
                ledger(self.sample, **patch)
        with self.assertRaises(ValueError):
            registered(entry(self.sample)[:-1] + ', "disposition":"contract"}')
        with self.assertRaises(ValueError):
            registered(self.text + entry(self.sample))

    def test_w02_attribution_is_complete_and_does_not_renew_debt(self):
        records = registered(self.text)
        followup = self.followup.read_text() if self.followup.exists() else ""
        self.assertFalse(check_lifecycle(records, self.life, followup))
        if followup:
            first, rest = followup.split("\n", 1)
            for modified in [rest, first + "\n" + followup,
                             entry(parse(first), count=9) + "\n" + rest,
                             entry(parse(first), exit="") + "\n" + rest]:
                self.assertTrue(check_lifecycle(records, self.life, modified))
            self.assertTrue(check_lifecycle(records, dict(self.life, completedThrough="W02"), followup))

    def test_only_independent_change_specific_review_allows_policy_edits(self):
        before, after = "1" * 40, "2" * 40
        approval = dict(base=before, head=after, reviewer="reviewer", reference="review-08",
                        reason="Owner reviewed the proposed contract")
        for path in ["architecture/guard.py", "architecture/governance.py", "architecture/interfaces.json",
                     "architecture/test_guard.py", "architecture/owners.json", "architecture/sites.jsonl",
                     ".github/workflows/verify.yml", "architecture/lifecycle.json"]:
            with self.subTest(path=path):
                for invalid in [{}, dict(approval, head=before), dict(approval, base=after),
                                dict(approval, reviewer=" AUTHOR "), dict(approval, reference="")]:
                    self.assertTrue(review_required([path], before, after, "author", invalid))
                self.assertFalse(review_required([path], before, after, "author", approval))
        self.assertFalse(review_required(["docs/guide.md"], before, after, "author", {}))
        self.assertTrue(review_required(["app.py", "architecture/guard.py"],
                                        ADOPTION[self.repo], after, "author", {}))

    def test_previous_checker_runs_before_current_scanner(self):
        workflow = (RULES.parent / ".github/workflows/verify.yml").read_text()
        self.assertIn("fetch-depth: 0", workflow)
        self.assertIn(ADOPTION[self.repo], workflow)
        self.assertIn("vars.ARCHITECTURE_REVIEW", workflow)
        old = workflow.index('git show "$ARCH_BASE:architecture/governance.py"')
        checked = workflow.index('python3.12 -I -B "$RUNNER_TEMP/architecture-review.py"')
        self.assertLess(old, checked)
        self.assertLess(checked, workflow.index("python3.12 -B architecture/guard.py"))


    def test_prior_checker_enforces_review_and_immutable_metadata_even_together(self):
        base, head = "1" * 40, "2" * 40
        decision = json.dumps(dict(reviewer="independent", reference="review-08",
                                   reason="Reviewed change", base=base, head=head))
        paths = "architecture/owners.json\0architecture/sites.jsonl\0"
        with (patch.dict(os.environ, ARCH_BASE=base, GITHUB_ACTOR="author", ARCHITECTURE_REVIEW=""),
              patch("governance.git", side_effect=[head, paths] * 3),
              patch("governance.subprocess.run") as run,
              patch("governance.previous") as previous):
            run.return_value.returncode = 0
            original = entry(self.sample)
            previous.return_value = original
            with self.assertRaisesRegex(SystemExit, "Independent architecture review"):
                preflight(RULES.parent)
            os.environ["ARCHITECTURE_REVIEW"] = decision
            preflight(RULES.parent)
            previous.side_effect = [original, entry(self.sample, risk="different")]
            with self.assertRaisesRegex(SystemExit, "metadata"):
                preflight(RULES.parent)
