"""Lifecycle and change review for the checkout-only architecture guard.

Imports only the standard library so CI can also run the previous revision of
this file, independently of the proposed scanner and policy.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys


# The original W01 registers predate this check. A later missing baseline is an error.
ADOPTION = {
    "clearfile-main": "572e84752dfc750e85be7bc8eb4f50ea610d163f",
    "runtime-provenance": "03a0fa872bc5147720d1abfca12a1e9c674facf3",
    "effect-receipts": "04167a8421b3f5b20fe26395906450580bd46f04",
}
MILESTONES = tuple(f"W{n:02d}" for n in range(1, 9))
DEBT = {"private", "adapter", "direction", "cycle", "handle", "ledger", "dynamic", "sql"}


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate architecture record field")
    return dict(pairs)


def parse(text):
    return json.loads(text, object_pairs_hook=_unique)


def named(value):
    return isinstance(value, str) and bool(value.strip())


class Register(Counter):
    """Counts are used for site matching. The complete review is retained separately."""

    def __init__(self):
        super().__init__()
        self.reviews = {}


def registered(text):
    result = Register()
    for line in text.splitlines():
        item = parse(line)
        site = item["site"]
        if (not isinstance(site, list) or len(site) != 6 or not all(map(named, site))
                or tuple(site) in result or type(item["count"]) is not int or item["count"] < 1):
            raise ValueError(f"Malformed or duplicate boundary {site}")
        if (not all(named(item.get(k)) for k in ("risk", "review", "reviewer", "disposition"))
                or item["disposition"] not in ("contract", *MILESTONES[1:])
                or date.fromisoformat(item["review"]).isoformat() != item["review"]):
            raise ValueError(f"Invalid review record {site}")
        if set(item) - {"site", "count", "risk", "review", "reviewer", "disposition", "w00", "expires"}:
            raise ValueError(f"Unknown review field {site}")
        if "expires" in item:
            expiry = date.fromisoformat(item["expires"])
            if expiry.isoformat() != item["expires"] or item["disposition"] == "contract":
                raise ValueError(f"Invalid expiry {site}")
        key = tuple(site)
        result[key] = item.pop("count")
        result.reviews[key] = item
    return result


def ratchet(previous, registry):
    """A policy update cannot convert or postpone old debt, or admit new debt."""
    errors = []
    for key in registry - previous:
        if (key[3] in DEBT or (isinstance(registry, Register)
                              and registry.reviews[key]["disposition"] != "contract")):
            errors.append(f"{key[0]} new architecture debt {key[3]} {key[4]}")
    if isinstance(previous, Register) and isinstance(registry, Register):
        for key in previous.keys() & registry.keys():
            if previous.reviews[key] != registry.reviews[key]:
                errors.append(f"{key[0]} {key[2]} {key[-1]} changed review metadata")
    return sorted(errors)


def check_lifecycle(registry, lifecycle, followup, today=None):
    """Disposition is the latest acceptance milestone at which debt can remain open."""
    today = today or date.today()
    repo = lifecycle["repository"]
    complete = lifecycle["completedThrough"]
    roles = lifecycle["maintainers"]
    if (repo not in ADOPTION or complete not in MILESTONES or not all(map(named, roles.values()))
            or set(lifecycle) != {"repository", "completedThrough", "maintainers"}):
        raise ValueError("Invalid architecture lifecycle")
    errors = []
    pending = {}
    for site, record in registry.reviews.items():
        due = record["disposition"]
        if not named(roles.get(site[1])):
            errors.append(f"{site[1]} has no responsible maintainer")
        if due != "contract":
            if due <= complete or ("expires" in record and date.fromisoformat(record["expires"]) <= today):
                errors.append(f"{site[0]} {site[2]} expired exception {due} {site[-1]}")
            if due == "W02":
                pending[site] = registry[site]
    # The W02 follow-up is a review queue, never a new exemption or an extension.
    for line in followup.splitlines():
        review = parse(line)
        site = tuple(review["site"])
        if (set(review) != {"site", "count", "kind", "maintainer", "reason", "exit", "target"}
                or type(review["count"]) is not int or pending.pop(site, None) != review["count"]
                or review["kind"] not in ("compatibility", "temporary")
                or review["maintainer"] not in roles.values() or review["target"] not in MILESTONES[2:]
                or not all(named(review[k]) for k in ("reason", "exit"))):
            errors.append(f"Invalid or stale W02 follow-up {site}")
    if pending:
        errors.append(f"Missing W02 follow-up for {len(pending)} fingerprints")
    return errors


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def previous(root, base, path):
    return git(root, "show", f"{base}:architecture/{path}")


def transition(root, base, lifecycle, registry):
    """Compare actual records against the prior tip, including bootstrap from W01."""
    if not re.fullmatch("[0-9a-f]{40}", base):
        raise ValueError("Expected a base commit ID")
    before = registered(previous(root, base, "sites.jsonl"))
    errors = ratchet(before, registry)
    repo = lifecycle["repository"]
    if base == ADOPTION[repo]:
        # First installation may introduce pins only for files already present at the base.
        for key in registry - before:
            path, _, _, rule, target, fingerprint = key
            if (repo != "clearfile-main" or rule != "fixture" or path != target
                    or not re.fullmatch(r"clearfile/definitions/[\w.-]+\.json", path)):
                errors.append(f"{path}: unexpected initial contract")
            else:
                raw = subprocess.check_output(["git", "show", f"{base}:{path}"], cwd=root)
                if sha256(raw).hexdigest() != fingerprint:
                    errors.append(f"{path}: initial input differs from reviewed revision")
        if before - registry:
            errors.append("Initial adoption cannot drop or reduce old records")
        return errors
    old = parse(previous(root, base, "lifecycle.json"))
    if old["repository"] != repo or old["completedThrough"] > lifecycle["completedThrough"]:
        errors.append("Changed repository identity or reopened a completed milestone")
    if repo == "clearfile-main":
        if __package__:
            from . import definitions
        else:
            import definitions
        errors.extend(definitions.transition(parse(previous(root, base, "definitions.json")),
                                             parse((root / "architecture/definitions.json").read_text())))
    return errors


def review_required(changed, base, head, actor, approval):
    """Only an out-of-tree administrator decision can authorize a policy change."""
    governed = [p for p in changed if p.startswith(("architecture/", ".github/"))]
    if not governed:
        return []
    if base in ADOPTION.values():
        # One-time installation scoped to the three known previous tips.
        if set(changed) != set(governed):
            return ["Initial adoption cannot change product files"]
        return []
    if (isinstance(approval, dict) and approval.get("base") == base and approval.get("head") == head
            and named(actor) and named(approval.get("reviewer")) and named(approval.get("reference"))
            and named(approval.get("reason")) and approval["reviewer"].strip().lower() != actor.strip().lower()):
        return []
    return [f"Independent architecture review required for {base}..{head} ({len(governed)} governed files)"]


def preflight(root):
    """Run from the base revision in CI before loading any of the proposed Python files."""
    base = os.environ["ARCH_BASE"]
    if not re.fullmatch("[0-9a-f]{40}", base):
        raise ValueError("Expected an architecture base")
    head = git(root, "rev-parse", "HEAD")
    if subprocess.run(["git", "merge-base", "--is-ancestor", base, head], cwd=root).returncode:
        raise ValueError("Architecture comparison requires a fast-forward")
    changed = git(root, "diff", "--name-only", "--no-renames", "-z", base, head).rstrip("\0").split("\0")
    approval = parse(os.environ.get("ARCHITECTURE_REVIEW") or "{}")
    errors = review_required(changed, base, head, os.environ.get("GITHUB_ACTOR"), approval)
    if base not in ADOPTION.values():
        # Compare sensitive metadata with the *old* implementation even when
        # the proposed checker and its tests also change.
        errors.extend(ratchet(registered(previous(root, base, "sites.jsonl")),
                              registered(previous(root, head, "sites.jsonl"))))
    if errors:
        raise SystemExit("\n".join(errors))
    if base in ADOPTION.values():
        print("W01 review controls installed. Independent acceptance remains pending.")
    else:
        print("Architecture change review passed")


if __name__ == "__main__":
    preflight(Path.cwd())
