"""Validate provider contracts independently of caller grants, without importing the product."""
import ast
from collections import defaultdict
from copy import copy
import sys


# These constraints do not depend on the editable dependencies, stdlib or
# owner lists. A producer API cannot become a consumer dependency by declaration.
CONSUMER_IMPORTS = frozenset({"argparse", "datetime.datetime", "json", "pathlib.Path", "re", "sys"})
EXTERNAL_ROOTS = {
    "clearfile-main": {"cryptography", "kafka", "mlx", "mlx_lm", "numpy", "psycopg2"},
    "runtime-provenance": {"kafka", "psycopg2", "yaml"},
    "effect-receipts": set(),
}
PEERS = {"clearfile-main": {"rp_lab"}, "runtime-provenance": {"clearfile", "financial", "scripts"},
         "effect-receipts": set()}
# Two older offline utilities already integrate evaluation. Keep their exact
# entry points, never a global permission for product code to use the scorer.
LEGACY_SCORING = {"clearfile/expert/bridge.py": {"", ".freeze"},
                  "clearfile/proposals.py": {"", ".freeze", ".predict", ".score"}}
SCORER = "clearfile.evaluation.scoring"
BENCHMARK = ("clearfile.evaluation.direct_benchmark", "clearfile.evaluation.india100",
             "clearfile.evaluation.adapter_study.score", "clearfile.evaluation.protocol.labels",
             "clearfile.proposals.practice_labels", "clearfile.proposals.benchmark",
             "clearfile.returns_benchmark", SCORER)
REQUIRED_SHAPES = {
    "effect-receipts": {"reference/consumer.py"},
    "runtime-provenance": {"rp_lab/native.py", "rp_lab/filing.py", "rp_lab/events.py"},
    "clearfile-main": {"clearfile/field_validation.py", "clearfile/scope.py", "clearfile/unit_of_work.py",
                       "clearfile/operations/access.py", "clearfile/operations/delivery.py",
                       "clearfile/operations/participation.py", "clearfile/operations/ports.py",
                       "scripts/operations_bindings.py", "scripts/operations_composition.py"},
}


def public_shape(tree):
    """Comparable Python declarations. Preserve order, defaults, decorators, bases and DTO fields."""
    def declarations(nodes, in_class=False):
        for node in nodes:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("_") and node.name not in {"__init__", "__call__"}:
                    continue
                public = copy(node)
                members = list(declarations(node.body, True)) if isinstance(node, ast.ClassDef) else []
                public.body = members or [ast.Expr(value=ast.Constant(value=...))]
                yield public
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                target = node.targets[0] if isinstance(node, ast.Assign) else node.target
                # Class fields include enum members. At module level retain type
                # aliases and type variables, leaving policy data to its own pins.
                if isinstance(target, ast.Name) and not target.id.startswith("_") and (
                        in_class or not target.id.isupper()):
                    yield node

    signature = ast.Module(body=list(declarations(tree.body)), type_ignores=[])
    return [line for line in ast.unparse(signature).splitlines() if line]


def provider_path(policy, name):
    while name:
        if name in policy["_modules"]:
            return policy["_modules"][name]
        name = name.rpartition(".")[0]
    return None


def restricted_score(path, name):
    if path.startswith("clearfile/evaluation/") or path in {
            "scripts/compare_qlora.py", "scripts/local_qlora.py", "scripts/nbfc_mlx.py",
            "scripts/returns_gate_check.py"}:
        return False
    if name.startswith(SCORER) and name[len(SCORER):] in LEGACY_SCORING.get(path, ()):
        return False
    return (any(name == key or name.startswith(key + ".") for key in BENCHMARK)
            or bool(set(name.split(".")) & {"answer_key", "answer_keys", "answerkey", "answers", "scorer",
                                            "scoring", "reporting_benchmarks"}))


def isolation(policy, path, name, local):
    """Fixed rules apply to every scanned Python module, including nested and same-owner imports."""
    repo = policy["_repo"]
    if repo == "effect-receipts":
        if name not in CONSUMER_IMPORTS or local:
            return "standalone consumer dependency"
    elif repo == "clearfile-main":
        if restricted_score(path, name):
            return "benchmark or answer-key dependency"
    elif repo == "runtime-provenance" and (path == "rp_lab/native.py" or path in policy["collectors"]):
        if not local and name.split(".")[0] not in {"collections", "contextlib", "datetime", "hashlib",
                                                   "json", "re", "uuid"}:
            return "producer dependency"
    root = name.split(".")[0]
    if (not local and root not in sys.stdlib_module_names and root not in EXTERNAL_ROOTS[repo]
            and root not in PEERS[repo]):
        return "unapproved external dependency"
    return None


def legacy(policy, consumer, provider, dest, name):
    """Never turn historical private, concrete or prohibited edges into a public API."""
    return (dest in policy["adapters"] or any(part.startswith("_") for part in name.split("."))
            or name.rsplit(".", 1)[-1] in policy["concrete"]
            or provider in policy["forbidden"].get(consumer, ())
            or name == SCORER or name.startswith(SCORER + "."))


def validate(policy, scan):
    """An edge needs caller permission, provider export and a compatible major version."""
    spec = policy["_interfaces"]
    repo = policy["_repo"]
    errors = []
    if (repo not in REQUIRED_SHAPES or not isinstance(spec, dict)
            or set(spec) != {"providers", "requires", "peers", "shapes"}
            or any(not isinstance(group, dict) for group in spec.values())):
        return ["Invalid provider interface manifest"]
    for path in sorted(REQUIRED_SHAPES[repo] | spec["shapes"].keys()):
        if path not in scan.shapes or scan.shapes[path] != spec["shapes"].get(path):
            errors.append(f"{path}: public interface shape changed or missing")

    providers = spec["providers"]
    requires = spec["requires"]
    exports = defaultdict(lambda: defaultdict(set))
    compatibility = defaultdict(lambda: defaultdict(set))
    peers = defaultdict(set)
    edges = defaultdict(set)
    for path, consumer, name in sorted(scan.requests):
        dest = provider_path(policy, name)
        if reason := isolation(policy, path, name, dest):
            errors.append(f"{path}: prohibited {reason} {name}")
        if dest is None:
            if name.split(".")[0] in PEERS[repo]:
                peers[path].add(name)
            continue
        provider = policy["owners"][dest]
        if consumer == provider:
            continue
        if legacy(policy, consumer, provider, dest, name):
            compatibility[provider][consumer + " " + path].add(name)
        else:
            exports[provider][name].add(consumer)
            edges[consumer].add(provider)

    def compare(label, declared, observed):
        for name in sorted(declared.keys() | observed.keys()):
            current = sorted(observed.get(name, ()))
            if declared.get(name) != current or not current:
                errors.append(f"{label} {name}: expected {declared.get(name)}, used {current}")

    compare("peer import", spec["peers"], peers)
    for provider in sorted(providers.keys() | exports.keys() | compatibility.keys()):
        contract = providers.get(provider, {})
        if (not isinstance(contract, dict) or set(contract) != {"version", "exports", "compatibility"}
                or not isinstance(contract["exports"], dict) or not isinstance(contract["compatibility"], dict)
                or type(contract["version"]) is not int or contract["version"] < 1
                or (provider not in exports and provider not in compatibility)):
            errors.append(f"{provider}: missing or stale provider declaration")
            continue
        compare(f"{provider} public export", contract["exports"], exports.get(provider, {}))
        compare(f"{provider} legacy access", contract["compatibility"], compatibility.get(provider, {}))
    for consumer in sorted(requires.keys() | edges.keys()):
        needed = requires.get(consumer, {})
        if not isinstance(needed, dict) or not needed or set(needed) != edges.get(consumer, set()):
            errors.append(f"{consumer}: missing or stale directed provider edge")
            continue
        for provider, requested in needed.items():
            provided = providers.get(provider, {})
            if not isinstance(provided, dict) or type(requested) is not int or requested != provided.get("version"):
                errors.append(f"{consumer}: incompatible provider version for {provider}")
    return errors
