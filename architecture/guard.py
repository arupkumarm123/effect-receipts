"""Standalone checkout-only boundary scanner. No project imports or baseline writes."""
from __future__ import annotations

import ast
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from importlib.util import resolve_name
import json
import os
from pathlib import Path
import re
import sys


if __package__:
    from . import governance, interfaces
    from .governance import ratchet, registered
else:
    import governance, interfaces
    from governance import ratchet, registered

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "architecture"
LOADERS = {"__import__", "import_module", "load_module", "spec_from_file_location",
           "exec_module", "run_module", "run_path", "entry_points", "exec", "eval", "register"}
HANDLES = {"db", "cursor", "connection", "repository", "repo", "desk", "tx", "runtime", "conn", "cur"}
DB_METHODS = {"execute", "executemany", "executescript", "query", "raw", "text", "SQL",
              "copy_expert", "execute_values", "execute_batch", "callproc", "fetchrow"}
SQL = re.compile(r"\b(?:join\s+cf_\w+|select\b.+?\bfrom|insert\s+into|update\s+\S+\s+set|delete\s+from|"
                 r"(?:create|drop|alter|truncate|grant|revoke)\s+(?:or replace\s+)?"
                 r"(?:table|view|schema|policy|trigger|index|function|role|database)|references)\b", re.I | re.S)
TABLE = re.compile(r'\b(?:from|join|into|update|references|table|view|truncate)\s+'
                   r'(?:(?:if not exists|if exists|only)\s+)?([a-z0-9_.]+)', re.I)
ROUTE = re.compile(r"""["'\x60](\/(?:[\w.-]+/)*[\w.-]*(?:/[^\s"'\x60]*)?)["'\x60]""")
WIRE = re.compile(r"^(?:effect-receipts/|(?:clearfile|effect-receipt|observation|coverage-declaration|"
                  r"read-binding|runtime-provenance)\.[\w.-]*v\d)")
PRIVATE = re.compile(r"(^|\.)_[^_]")


def digest(text):
    return sha256(text.encode()).hexdigest()


def syntax(node):
    return ast.dump(node, include_attributes=False)


def module(path):
    return path.removesuffix(".py").replace("/", ".").removesuffix(".__init__")


def cycles(edges):
    """Return *edges* in strongly connected components, including new chords."""
    adjacency = defaultdict(set)
    for a, b in edges:
        adjacency[a].add(b)
    result = set()
    for source in adjacency:
        todo = list(adjacency[source])
        seen = set()
        while todo:
            target = todo.pop()
            if target in seen:
                continue
            seen.add(target)
            if source in adjacency.get(target, ()):
                result.add((target, source))
            todo.extend(adjacency.get(target, ()))
    return result


@dataclass
class Scan:
    observations: Counter = field(default_factory=Counter)
    edges: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    uses: set = field(default_factory=set)
    requests: set = field(default_factory=set)
    shapes: dict = field(default_factory=dict)

    def merge(self, other):
        self.observations.update(other.observations)
        self.edges.extend(other.edges)
        self.errors.extend(other.errors)
        self.uses.update(other.uses)
        self.requests.update(other.requests)
        self.shapes.update(other.shapes)


def qualify(node, aliases):
    text = ast.unparse(node)
    head, dot, tail = text.partition(".")
    return aliases.get(head, head) + dot + tail


class Source(ast.NodeVisitor):
    def __init__(self, policy, path, result):
        self.policy, self.path, self.result = policy, path, result
        self.owner = policy["owners"][path]
        self.method_owners = policy.get("methodOwners", {}).get(path, {})
        self.repositories = policy.get("methodRepositories", {}).get(path, {})
        self.grants = {}
        self.mod = module(path)
        self.scope = []
        self.conditions = []
        self.aliases = {}
        self.local_modules = policy["_modules"]
        self.package = self.mod if path.endswith("/__init__.py") else self.mod.rpartition(".")[0]

    def site(self, node, rule, target, detail=None):
        # Multiplicity matters. Whitespace, comments and source line numbers do not.
        context = ".".join(self.scope) or "<module>"
        shape = json.dumps([self.conditions, syntax(node) if detail is None else detail])
        return (self.path, self.owner, context, rule, target, digest(shape)[:24])

    def record(self, node, rule, target, detail=None):
        self.result.observations[self.site(node, rule, target, detail)] += 1

    def visit_If(self, node):
        self.visit(node.test)
        for branch, body in (("then", node.body), ("else", node.orelse)):
            self.conditions.append((syntax(node.test), branch))
            for item in body:
                self.visit(item)
            self.conditions.pop()

    def visit_For(self, node):
        # A static ledger/table list in a loop controls the computed statements inside it.
        self.visit(node.target)
        self.visit(node.iter)
        for branch, body in (("body", node.body), ("else", node.orelse)):
            self.conditions.append((syntax(node.iter), branch))
            for item in body:
                self.visit(item)
            self.conditions.pop()

    visit_AsyncFor = visit_For

    def visit_Module(self, node):
        # Resolve overrides on the scanned source, including in-memory edits.
        # An absent, shadowed or renamed method must not inherit file permissions.
        declared = self.method_owners.keys() | self.repositories.keys()
        if declared:
            classes = [c for c in node.body if isinstance(c, ast.ClassDef)]
            names = Counter(c.name for c in classes)
            methods = Counter(f"{c.name}.{f.name}" for c in classes if names[c.name] == 1
                              for f in c.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)))
            for name in sorted(declared):
                if methods[name] != 1:
                    self.result.errors.append(f"{self.path}: missing or ambiguous declared method {name}")
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.scope.append(node.name)
        scope = ".".join(self.scope)
        # A nested function belongs to the nearest enclosing method. Use this
        # same owner for dependency checks, SQL, and the recorded fingerprint.
        old_owner, old_grants = self.owner, self.grants
        self.owner = self.method_owners.get(scope, self.owner)
        self.grants = self.repositories.get(scope, self.grants)
        binding = self.policy["functions"].get(self.path, {}).get(scope)
        if binding:
            self.record(node, binding, scope)
        old = self.aliases.copy()
        if not isinstance(node, ast.ClassDef):
            for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
                annotation = ast.unparse(arg.annotation) if arg.annotation else ""
                if arg.arg in HANDLES or re.search(
                    r"\b(?:Desk|Runtime|Repository|Cursor|Connection|Database|Postgres|Catalogue)\b", annotation
                ):
                    self.record(arg, "handle", "parameter " + arg.arg)
            if node.returns and re.search(r"\b(?:Desk|Runtime|Repository|Cursor|Connection|Database|Postgres|Catalogue)\b",
                                          ast.unparse(node.returns)):
                self.record(node.returns, "handle", "return type")
        self.generic_visit(node)
        self.aliases = old
        self.owner, self.grants = old_owner, old_grants
        self.scope.pop()

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def dependency(self, node, name, base, symbol, alias):
        dest = self.local_modules.get(base)
        target = self.policy["owners"].get(dest)
        self.result.requests.add((self.path, self.owner, name))
        spec = [name, alias.asname]
        if dest and dest != self.path:
            self.result.edges.append((self.mod, base, self.site(node, "cycle", name, spec)))
        if target != self.owner:
            self.result.uses.add((self.path, name))
            allowed = self.policy["dependencies"].get(self.path, ())
            if name not in allowed and base.split(".")[0] not in self.policy["stdlib"]:
                self.result.errors.append(f"{self.path}:{node.lineno} dependency {name} is undeclared")
            if self.path.endswith("/__init__.py") or alias.asname == symbol:
                self.record(node, "binding", "re-export " + name, spec)
            if PRIVATE.search(name) or symbol == "*":
                self.record(node, "private", name, spec)
            if dest in self.policy["adapters"] or symbol in self.policy["concrete"]:
                self.record(node, "adapter", name, spec)
            if target in self.policy["forbidden"].get(self.owner, ()):
                self.record(node, "direction", name, spec)
        if symbol == "*":
            self.result.errors.append(f"{self.path}:{node.lineno} wildcard import")

    def visit_Import(self, node):
        for alias in node.names:
            name = alias.name
            head = name.split(".")[0]
            self.aliases[alias.asname or head] = name if alias.asname else head
            self.dependency(node, name, name, "", alias)

    def visit_ImportFrom(self, node):
        base = node.module or ""
        if node.level:
            base = resolve_name("." * node.level + base, self.package)
        for alias in node.names:
            name = base + "." + alias.name
            self.aliases[alias.asname or alias.name] = name
            dest = name if name in self.local_modules else base
            self.dependency(node, name, dest, alias.name, alias)

    def visit_Attribute(self, node):
        if isinstance(node.value, (ast.Name, ast.Attribute)):
            path = qualify(node, self.aliases)
            root = path.split(".")[0]
            if root in self.policy["_roots"]:
                prefix = path
                while prefix and prefix not in self.local_modules:
                    prefix = prefix.rpartition(".")[0]
                if prefix and path.removeprefix(prefix).count(".") == 1:
                    self.result.requests.add((self.path, self.owner, path))
                if prefix and self.policy["owners"][self.local_modules[prefix]] != self.owner:
                    if PRIVATE.search(path):
                        self.record(node, "private", path)
                    if node.attr in self.policy["concrete"]:
                        self.record(node, "adapter", path)
                    if path.removeprefix(prefix).count(".") == 1:
                        self.result.uses.add((self.path, path))
                        if path not in self.policy["dependencies"].get(self.path, ()):
                            self.result.errors.append(f"{self.path}:{node.lineno} dependency {path} is undeclared")
                    if path in self.policy["selectors"]:
                        self.record(node, "ledger", path)
        if node.attr in HANDLES | {"_schema", "_connect"}:
            self.record(node, "handle", node.attr)
        self.generic_visit(node)

    def visit_Return(self, node):
        if node.value:
            self.exposed(node.value)
        self.generic_visit(node)

    def exposed(self, value):
        if isinstance(value, (ast.Tuple, ast.List, ast.Set)):
            for item in value.elts:
                self.exposed(item)
        elif isinstance(value, ast.Dict):
            for item in value.values:
                self.exposed(item)
        elif isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "dict":
            for item in value.keywords:
                self.exposed(item.value)
        elif isinstance(value, ast.IfExp):
            self.exposed(value.body)
            self.exposed(value.orelse)
        elif isinstance(value, (ast.Name, ast.Attribute)):
            name = qualify(value, self.aliases)
            if name.split(".")[-1] in HANDLES:
                self.record(value, "handle", "expose " + name)

    def visit_AnnAssign(self, node):
        if re.search(r"\b(?:Desk|Runtime|Repository|Cursor|Connection|Database|Postgres|Catalogue)\b",
                     ast.unparse(node.annotation)):
            self.record(node, "handle", "field type")
        self.generic_visit(node)

    def visit_Assign(self, node):
        for target in node.targets:
            if isinstance(target, ast.Name):
                if target.id in self.policy["bindings"].get(self.path, ()):
                    self.record(node, "binding", target.id)
                if isinstance(node.value, (ast.Attribute, ast.Name)):
                    self.aliases[target.id] = qualify(node.value, self.aliases)
            elif isinstance(target, ast.Attribute) and not isinstance(node.value, ast.Constant):
                self.exposed(node.value)
        self.generic_visit(node)

    def visit_Dict(self, node):
        if self.path in self.policy["maps"]:
            keys = {x.value for x in node.keys if isinstance(x, ast.Constant)}
            if keys.intersection(self.policy["maps"][self.path]):
                self.record(node, "binding", "dispatch map")
        self.generic_visit(node)

    def visit_Call(self, node):
        name = qualify(node.func, self.aliases)
        leaf = name.split(".")[-1]
        if ((leaf in LOADERS and leaf != "eval") or name in {"eval", "builtins.eval"} or
                name in self.policy["loaders"] or
                (leaf in {"getattr", "setattr"} and len(node.args) > 1 and
                 (not isinstance(node.args[1], ast.Constant) or str(node.args[1].value).startswith("_")
                  or node.args[1].value in LOADERS | HANDLES))):
            self.record(node, "dynamic", name)
        # A request, DTO or callback can leak a handle even with no return annotation.
        for arg in [*node.args, *(kw.value for kw in node.keywords)]:
            if isinstance(arg, (ast.Name, ast.Attribute)):
                value = qualify(arg, self.aliases)
                if value.split(".")[-1] in HANDLES:
                    self.record(node, "handle", f"pass {value} to {name}")
        if leaf == "observe_event" and self.path in self.policy.get("collectors", {}):
            self.record(node, "binding", "observer delegation")
        if name in self.policy["selectors"]:
            self.record(node, "ledger", name)
        if leaf in DB_METHODS:
            self.sql(node, node.args[0] if node.args else None, leaf)
        if leaf in {"add_parser", "route", "add_url_rule", "add_route"}:
            self.record(node, "route", leaf)
        self.generic_visit(node)

    def owns_query(self, table, verb):
        if self.policy["tables"].get(table) != self.owner:
            return False
        if self.method_owners or self.repositories:
            return verb in self.grants.get(table, ())
        return self.path in self.policy["repositories"].get(table, ())

    def sql(self, node, expr, operation):
        # Unresolved SQL, identifiers, embedded migrations and builders are exact
        # contracts. Only simple static owner queries can pass without review.
        literal = isinstance(expr, ast.Constant) and isinstance(expr.value, str)
        value = expr.value if literal else ast.unparse(expr) if expr else ""
        normalized = " ".join(value.lower().split())
        names = sorted(set(TABLE.findall(normalized)))
        verb = normalized.partition(" ")[0]
        owners = self.policy["tables"]
        collector = self.policy.get("collectors", {}).get(self.path)
        if collector and operation == "execute":
            func = ".".join(self.scope)
            # Only the fixed producer append, or an independent read-only join.
            valid = False
            if func == "append":
                valid = (literal and normalized.startswith("insert into ") and
                         names == [collector["append"]])
            elif func == "observe":
                valid = (literal and verb == "select" and set(names) == set(collector["observe"])
                         and "transaction_read_only" in normalized)
            elif func == "observe_event" and collector.get("dispatcher"):
                valid = isinstance(expr, ast.JoinedStr) and "transaction_read_only" in normalized
            if not valid:
                self.result.errors.append(f"{self.path}:{node.lineno} sql outside collector contract")
        if (literal and names and verb in {"select", "insert", "update", "delete"}
                and all(self.owns_query(name, verb) for name in names)
                and not re.search(r"""[,;{}"'/\\]|--|\b(?:call|execute|copy|grant|alter|create|drop)\b""", normalized)):
            return
        names = [f"{name}@{owners[name]}" if name in owners else name for name in names]
        target = " ".join([operation, verb[:18], *names]).strip()
        self.record(node, "sql", target)

    def visit_JoinedStr(self, node):
        text = ast.unparse(node)
        if text.startswith(("f'/", 'f"/')):
            self.record(node, "route", "computed path")
        if SQL.search(text) or re.search(r"\bcf_\{", text):
            self.record(node, "sql", "computed text")
        for field in node.values:
            if isinstance(field, ast.FormattedValue):
                self.visit(field)

    def visit_Constant(self, node):
        value = node.value
        if not isinstance(value, str):
            return
        if SQL.search(value):
            self.sql(node, node, "literal")
        if WIRE.match(value):
            self.record(node, "wire", value)
        if value.startswith("/") and len(value) < 160 and not any(c.isspace() for c in value):
            self.record(node, "route", value)

    def visit_Compare(self, node):
        if self.path in self.policy.get("streamSelectors", ()) and ast.unparse(node.left) == "kind":
            self.record(node, "binding", "stream selector")
        if self.path in self.policy["dispatch"] and re.search(
            r"\b(?:op|path|method|action|route|PATH_INFO|REQUEST_METHOD)\b", ast.unparse(node)
        ):
            self.record(node, "route", "dispatch predicate")
        self.generic_visit(node)


class Checkout:
    def __init__(self):
        self.policy = policy = governance.parse((RULES / "owners.json").read_text())
        self.lifecycle = governance.parse((RULES / "lifecycle.json").read_text())
        policy["_repo"] = self.lifecycle["repository"]
        markers = {"clearfile-main": "clearfile/operations/storage.py",
                   "effect-receipts": "reference/consumer.py", "runtime-provenance": "rp_lab/native.py"}
        if [name for name, path in markers.items() if (ROOT / path).is_file()] != [policy["_repo"]]:
            raise ValueError("Incorrect architecture repository profile")
        policy["_interfaces"] = governance.parse((RULES / "interfaces.json").read_text())
        if (not isinstance(policy["_interfaces"], dict)
                or not isinstance(policy["_interfaces"].get("shapes"), dict)):
            raise ValueError("Invalid interface shapes")
        if policy["_repo"] == "clearfile-main":
            policy["_definitions"] = governance.parse((RULES / "definitions.json").read_text())
        self.registry = registered((RULES / "sites.jsonl").read_text())
        followup = RULES / "w02-review.jsonl"
        errors = governance.check_lifecycle(self.registry, self.lifecycle,
                                            followup.read_text() if followup.exists() else "")
        if errors:
            raise ValueError("\n".join(errors))
        policy["_modules"] = {module(p): p for p in policy["owners"] if p.endswith(".py")}
        policy["_roots"] = {m.split(".")[0] for m in policy["_modules"]}
        paths = {p.relative_to(ROOT).as_posix() for spec in policy["include"]
                 for p in ROOT.glob(spec) if p.is_file() and p.relative_to(ROOT).as_posix() not in policy["exclude"]}
        errors = self.inventory(paths)
        if errors:
            raise ValueError("\n".join(errors))
        self.sources = {
            p: ((ROOT / p).read_bytes().decode("utf-8") if p.startswith("clearfile/definitions/")
                else (ROOT / p).read_text(encoding="utf-8"))
            for p in sorted(paths)
        }
        self.cache = {}

    def inventory(self, paths):
        expected = set(self.policy["owners"])
        problems = [f"{path}: missing or unowned production path" for path in sorted(expected ^ paths)]
        for path in expected & paths:
            if (ROOT / path).is_symlink() or not self.policy["owners"][path]:
                problems.append(f"{path}: invalid source or owner")
        tables = self.policy["tables"]
        for path in self.policy["adapters"]:
            if path not in expected:
                problems.append(f"{path}: unowned adapter")
        for path in set(self.policy["dependencies"]) | set(self.policy["functions"]):
            if path not in expected:
                problems.append(f"{path}: stale production contract")
        overrides = self.policy.get("methodOwners", {})
        scoped = self.policy.get("methodRepositories", {})
        split = overrides.keys() | scoped.keys()
        for path in sorted(split):
            owner = self.policy["owners"].get(path)
            methods = overrides.get(path, {})
            if not owner or not path.endswith(".py") or not methods:
                problems.append(f"{path}: invalid split owner declaration")
            for scope, target in methods.items():
                if target == owner or target not in self.policy["owners"].values():
                    problems.append(f"{path}: invalid method owner for {scope}")
            for scope, grants in scoped.get(path, {}).items():
                effective = methods.get(scope, owner)
                for table, verbs in grants.items():
                    if table not in tables or tables[table] != effective:
                        problems.append(f"{path}: wrong repository owner for {scope} {table}")
                    if (not isinstance(verbs, list) or not verbs or len(set(verbs)) != len(verbs)
                            or set(verbs) - {"select", "insert", "update", "delete"}):
                        problems.append(f"{path}: invalid repository operations for {scope} {table}")
        for name, repositories in self.policy["repositories"].items():
            for repo in repositories:
                if repo in split or name not in tables or self.policy["owners"].get(repo) != tables[name]:
                    problems.append(f"{repo}: wrong repository owner for {name}")
        for kind, (event, claim, observation, producer, verifier) in self.policy.get("streams", {}).items():
            if (not {event, claim, observation} <= tables.keys() or tables[event] != tables[claim]
                    or not producer or not verifier):
                problems.append(f"{kind}: incomplete event/outbox contract")
        for path in self.policy.get("models", ()):
            model = json.loads((ROOT / path).read_text())["entities"]
            for entity in model:
                for prefix in ("cf_bank_", "cf_case_"):
                    if prefix + entity not in tables:
                        problems.append(f"{path}: missing generated table {prefix}{entity}")
        return problems

    def inspect(self, path, text):
        scan = Scan()
        owner = self.policy["owners"][path]
        if path.endswith(".py"):
            tree = ast.parse(text, filename=path)
            if path in self.policy["_interfaces"]["shapes"]:
                scan.shapes[path] = interfaces.public_shape(tree)
            Source(self.policy, path, scan).visit(tree)
        elif path.endswith((".js", ".html", ".mjs")):
            for route in ROUTE.findall(text):
                scan.observations[path, owner, "<ui>", "route", route, digest(route)[:24]] += 1
            for expr in re.findall(r"\b(?:fetch|request|api)\s*\([^;\n]+", text):
                scan.observations[path, owner, "<ui>", "route", "request", digest(expr)[:24]] += 1
        else:
            kind = "fixture" if path.endswith(".json") else "build"
            scan.observations[path, owner, "<file>", kind, path, digest(text)] += 1
        return scan

    def scan(self, changes=None):
        result = Scan()
        changes = changes or {}
        for path, text in self.sources.items():
            if path in changes:
                scan = self.inspect(path, changes[path])
            else:
                if path not in self.cache:
                    self.cache[path] = self.inspect(path, text)
                scan = self.cache[path]
            result.merge(scan)
        if self.policy["_repo"] == "clearfile-main":
            if __package__:
                from . import definitions
            else:
                import definitions
            result.errors.extend(definitions.validate(self.policy, self.sources | changes))
        circular = cycles({(a, b) for a, b, _ in result.edges})
        for source, target, site in result.edges:
            if (source, target) in circular:
                result.observations[site] += 1
        return result


def violations(policy, scan, registry):
    errors = scan.errors.copy()
    errors.extend(interfaces.validate(policy, scan))
    # An unused capability must be removed with its last caller.
    for path, names in policy["dependencies"].items():
        for name in names:
            if (path, name) not in scan.uses:
                errors.append(f"{path} retire stale dependency {name}")
    for action, delta in (("new/widened", scan.observations - registry),
                          ("retire stale", registry - scan.observations)):
        for (path, owner, scope, rule, target, fingerprint), count in sorted(delta.items()):
            errors.append(f"{path} {scope} [{owner}] {action} {rule} {target} ({fingerprint} x{count})")
    return errors


def main():
    app = Checkout()
    scan = app.scan()
    errors = violations(app.policy, scan, app.registry)
    before = os.getenv("ARCH_BASE")
    if not before and (ROOT / ".git").exists():
        before = governance.git(ROOT, "rev-parse", "HEAD")
    if before:
        errors.extend(governance.transition(ROOT, before, app.lifecycle, app.registry))
    print("New/widened", sum((scan.observations - app.registry).values()),
          "stale", sum((app.registry - scan.observations).values()))
    print(f"{len(app.sources)} owned files, {len(scan.edges)} internal imports")
    print("Reviewed occurrences", dict(sorted(Counter(rule for *_, rule, _, _ in
                                                       scan.observations.elements()).items())))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("Architecture checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
