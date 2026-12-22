import copy, json, subprocess, sys
from pathlib import Path
ROOT = Path("."); sys.path.insert(0, str(ROOT/"reference")); import consumer
JS = "dryrun/2026-12-22/consumer.mjs"
def case(p):
    path, = [x for x in (ROOT/"corpus").glob(p+"*.json")]
    c = consumer.load(path); c.pop("expected", None); c.pop("title", None); c.pop("origin", None); return c
def rec(c, t, i=None): return next(r for r in c["records"] if r["type"].startswith(t) and (i is None or r["id"] == i))
T = {}
def add(name, c): T[name] = c
c = case("16"); b = copy.deepcopy(rec(c, "read-binding")); b["reads"][0]["version"] = 702; c["records"].append(b); add("trace: conflicting payloads under one binding id", c)
c = case("16"); b = copy.deepcopy(rec(c, "read-binding")); b["id"] = "rb-rival"; b["reads"][0]["version"] = 702; c["records"].append(b); add("trace: two distinct bindings match", c)
c = case("16"); o = copy.deepcopy(rec(c, "observation")); o["items"][0]["value"] = 250; c["records"].append(o); add("trace: observation conflict", c)
c = case("02"); o = copy.deepcopy(rec(c, "observation")); o["items"][1]["value"] = 91; c["records"].append(o); add("effects: observation conflict", c)
c = case("02"); r = copy.deepcopy(rec(c, "effect-receipt", "rcpt-m2")); r["id"] = "rcpt-rival"; r["operation"] = {"id": "adjustment-97", "revision": 1}; c["records"].append(r); add("effects: competing receipts", c)
c = case("02"); r = rec(c, "effect-receipt", "rcpt-m2"); op = r.pop("operation"); r["batch"] = {"operations": [op, {"id": "other", "revision": 1}]}; add("effects: batch receipt", c)
c = case("02"); rec(c, "effect-receipt", "rcpt-m2")["atomic"] = False; add("effects: non-atomic receipt", c)
c = case("02"); rec(c, "effect-receipt", "rcpt-m2")["effect"]["value"] = 91; add("effects: contradicted receipt", c)
c = case("02"); rec(c, "coverage")["holes"] = [{"from": 60, "through": 70}, {"from": 40, "through": 45}]; add("effects: holes listed out of order", c)
c = case("02"); d = rec(c, "coverage"); d["interval"] = {"from": 1, "through": 60}; e = copy.deepcopy(d); e["id"] = "cov-0"; e["interval"] = {"from": 41, "through": 100}; c["records"].append(e); add("effects: two partial declarations, tie on gap size", c)
c = case("02"); d = rec(c, "coverage"); d["level"] = "attempts-complete"; e = copy.deepcopy(d); e["id"] = "cov-2"; e["level"] = "settled"; c["records"].append(e); add("effects: strongest of two covering declarations", c)
c = case("02"); [r["effect"].pop("position") for r in c["records"] if r["type"].startswith("effect-receipt")]; add("effects: receipts placed by observation", c)
c = case("02"); rec(c, "effect-receipt", "rcpt-m2")["effect"]["position"]["at"] = 500; add("effects: receipt positioned outside scope, version observed inside", c)
c = case("02"); rec(c, "effect-receipt", "rcpt-m2")["attempt"] = "worker-6/a1"; add("effects: reused attempt", c)
c = case("02"); c["question"]["operation"].pop("revision"); rec(c, "effect-receipt", "rcpt-m2")["operation"]["revision"] = 2; add("effects: revision omitted", c)
c = case("02"); c["question"]["operation"]["source"] = "elsewhere"; add("effects: legacy question with operation.source", c)
c = case("02"); c["records"] = [r for r in c["records"] if not r["type"].startswith("effect-receipt") or r["id"] != "rcpt-m2"] ; r2 = copy.deepcopy(rec(c, "effect-receipt", "rcpt-m1")); r2["id"]="rcpt-x"; r2["operation"]={"id":"adjustment-97","revision":1}; r2["effect"].update(version=52, commit="tx-702", value=90, position={"stream":"stock_movements/west","at":52}); r2["attempt"]="ops/a9"; c["records"].append(r2); c["question"]["operation"]={"id":"nobody","revision":1}; add("effects: settled, all receipts belong to other operations", c)
c = case("B05"); c["question"]["operation"]["source"] = "another-issuer"; add("effects native: same id from another issuer", c)
c = case("B05"); rec(c, "effect-receipt", "rcpt-m2")["availableAt"] = "2026-07-03T00:00:00Z"; add("effects native: receipt available after cutoff", c)
c = case("B05"); r = copy.deepcopy(rec(c, "effect-receipt", "rcpt-m2")); r["availableAt"] = "2026-07-01T00:00:00Z"; c["records"].append(r); add("effects native: same receipt, two availableAt values", c)
c = case("B05"); r = rec(c, "effect-receipt", "rcpt-m2"); r["occurredAt"] = "2026-06-30T23:30:02+05:30"; add("effects native: numeric offset, same instant", c)
c = case("B01"); b = rec(c, "read-binding"); b["kind"] = "scalar"; b.pop("membership"); b["reads"] = b["reads"][:1]; add("trace native: scalar binding", c)
c = case("B01"); b = rec(c, "read-binding"); b["kind"] = "join"; b.pop("membership"); add("trace native: join binding", c)
c = case("B01"); c["records"] = [r for r in c["records"] if r["type"] != "effect-receipt.v2"]; add("trace native: no receipts", c)
c = case("B01"); rs = [r for r in c["records"] if r["type"] == "effect-receipt.v2"]; rs[1]["atomic"] = False; add("trace native: non-atomic receipt", c)
c = case("B01"); rs = [r for r in c["records"] if r["type"] == "effect-receipt.v2"]; rs[1]["availableAt"] = "2026-07-05T00:00:00Z"; add("trace native: receipt committed before cutoff, available after", c)
c = case("B01"); rec(c, "read-binding")["availableAt"] = "2026-07-05T00:00:00Z"; add("trace native: binding not yet available", c)
c = case("B01"); rec(c, "read-binding")["membership"]["complete"] = False; c["records"] = [r for r in c["records"] if r["type"] != "effect-receipt.v2"]; add("trace native: incomplete membership over contributed reads", c)
c = case("A07"); rec(c, "read-binding")["membership"] = {"complete": False}; add("trace: incomplete membership over an unknown read", c)
c = case("16"); r = copy.deepcopy(rec(c, "effect-receipt")); r["occurredAt"] = "2026-07-09T00:00:00Z"; r["operation"]["id"] = "loan-L9"; c["records"].append(r); add("trace: later variant of the same receipt id hidden by the cutoff", c)
c = case("16"); rec(c, "observation")["items"][0]["commit"] = "tx-650"; add("trace: contradiction on commit", c)
c = case("16"); rec(c, "observation")["items"].insert(0, {"record": "ledger/L2", "version": 701, "at": 700, "value": 1}); add("trace: two items for one version, first contradicts", c)
c = case("13"); c["records"].append({"type":"observation.v1","id":"o","source":"stock-eu","observer":"x","stream":"s","observedAt":"2026-07-01T01:00:00Z","items":[{"record":"stock/K7","version":52,"at":52,"commit":"tx-999"}]}); add("trace: batch receipt that is also contradicted", c)
same = diff = 0; out = []
for name, c in T.items():
    try: ref = consumer.answer(copy.deepcopy(c))
    except consumer.Invalid as e: ref = {"INVALID": True}
    p = Path("/tmp/diff/case.json"); p.write_text(json.dumps(c))
    r = subprocess.run(["node", JS, str(p)], capture_output=True, text=True)
    js = json.loads(r.stdout) if r.returncode == 0 else {"INVALID": True}
    if consumer._key(ref) == consumer._key(js): same += 1
    else:
        diff += 1
        keys = sorted(k for k in set(ref) | set(js) if consumer._key(ref.get(k)) != consumer._key(js.get(k)))
        out.append((name, {k: (ref.get(k), js.get(k)) for k in keys}))
print(f"{len(T)} probes: {same} identical, {diff} differ\n")
for name, d in out:
    print("##", name)
    for k, (a, b) in d.items():
        print("   ", k, "\n       reference:", json.dumps(a)[:330], "\n       independent:", json.dumps(b)[:330])
