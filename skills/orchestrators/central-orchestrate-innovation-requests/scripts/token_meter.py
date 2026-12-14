"""Offline token accounting for both controllers. Usage never changes execution state."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import os
import tempfile

VERSION = 1
FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens",
          "total_tokens", "uncached_input_tokens", "uncached_plus_output")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def publish(path, value):
    """Atomic no-clobber publication. A replay of the same event is idempotent."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".meter-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(value, out, ensure_ascii=False, sort_keys=True, indent=2)
            out.write("\n")
        try:
            if os.name == 'nt':
                os.rename(tmp, path)  # No overwrite on Windows, even without hard link privileges.
            else:
                os.link(tmp, path)
        except FileExistsError:
            need(read(path) == value, "Conflicting event or output already exists")
    finally:
        Path(tmp).unlink(missing_ok=True)


def normalize(data):
    """Use provider-reported subtotals only. Cache and reasoning are subsets."""
    need(isinstance(data, dict), "Expected usage object")
    def count(primary, alias=None, default=None):
        value = data.get(primary, data.get(alias, default))
        need(value is None or (type(value) is int and value >= 0), "Invalid " + primary)
        return value
    inp = count("input_tokens", "prompt_tokens")
    out = count("output_tokens", "completion_tokens")
    need(inp is not None and out is not None, "Missing input/output usage")
    details = data.get("input_tokens_details") or data.get("prompt_tokens_details") or {}
    generated = data.get("output_tokens_details") or data.get("completion_tokens_details") or {}
    need(isinstance(details, dict) and isinstance(generated, dict), "Invalid token details")
    cached = count("cached_input_tokens", default=details.get("cached_tokens"))
    reasoning = count("reasoning_output_tokens", default=generated.get("reasoning_tokens"))
    need(cached is None or cached <= inp, "Cached input exceeds input")
    need(reasoning is None or reasoning <= out, "Reasoning exceeds output")
    total = inp + out
    need(count("total_tokens", default=total) == total, "Inconsistent total tokens")
    fresh = inp - cached if cached is not None else None
    return dict(zip(FIELDS, (inp, cached, out, reasoning, total, fresh,
                             None if fresh is None else fresh + out)))


def counter_stream(log):
    """An explicitly selected Codex JSONL. Do not copy prompts, answers or file paths."""
    log = Path(log)
    with log.open("rb") as stream:
        for line in stream:
            if b'"token_count"' not in line or b'"event_msg"' not in line[:240]:
                continue
            try:
                entry = json.loads(line)
            except (ValueError, UnicodeError):
                if not line.endswith(b"\n"):
                    break
                raise ValueError("Invalid JSONL usage record") from None
            if entry.get("type") != "event_msg":
                continue
            event = entry.get("payload") or {}
            if event.get("type") == "token_count":
                data = (event.get("info") or {}).get("total_token_usage")
                if data:
                    yield {"source_id": digest(log.name), "counters": normalize(data)}


def snapshot(log):
    last = None
    for sample in counter_stream(log):
        last = sample
    need(last is not None, "No cumulative Codex usage found")
    return last


def delta(before, after):
    need(before.get("source_id") and before["source_id"] == after.get("source_id"),
         "Different counter streams")
    a, b = [normalize(x["counters"]) for x in (before, after)]
    counts = {k: b[k] - a[k] for k in FIELDS[:5] if a[k] is not None and b[k] is not None}
    usage = normalize(counts)
    need(usage["total_tokens"] > 0, "No new usage. Wait for updated counters or record explicit zero")
    return usage, {"stream": digest(before["source_id"]), "start": a["total_tokens"],
                   "end": b["total_tokens"]}


def describe(source):
    session = source.get("session", source)
    route = session["route"]
    pb = route.get("base_playbook") or {}
    nodes = {}
    for node in route["nodes"]:
        nid = node["route_node_id"]
        need(nid and nid not in nodes, "Duplicate or missing node")
        nodes[nid] = {"atom": node["atom_id"], "stage": node["phase"]}
    need(nodes, "Empty route")
    return {"schema": VERSION, "run": session["orchestration_id"], "route": route["route_id"],
            "version": route["route_version"], "route_hash": digest(route),
            "playbook": pb.get("playbook_id") or "CUSTOM", "nodes": nodes}


def bind(ledger, source):
    scope = describe(source)
    key = digest([scope[x] for x in ("run", "route", "version")])
    publish(Path(ledger) / "routes" / (key + ".json"), scope)
    return key, scope


def record(ledger, source, event):
    """One completed inference, a disjoint cumulative span, or an explicit no-model step."""
    key, scope = bind(ledger, source)
    return _save_event(ledger, key, scope, event)


def _target(scope, event):
    eid, nid, stage = event["id"], event.get("node"), event.get("stage")
    need(isinstance(eid, str) and eid.strip(), "Missing unique call id")
    need((nid in scope["nodes"] and stage is None) or
         (nid is None and isinstance(stage, str) and stage.strip()), "Choose an existing node or overhead stage")
    return eid, nid, stage


def _save_event(ledger, key, scope, event):
    eid, nid, stage = _target(scope, event)
    need(sum(k in event for k in ("usage", "before", "zero")) == 1
         and (("before" in event) == ("after" in event)), "Choose one measurement source")
    span = None
    if "zero" in event:
        kind = event["zero"]
        need(kind in ("mock", "human", "python"), "Invalid no-model reason")
        counts = dict.fromkeys(FIELDS, 0)
    elif "usage" in event:
        kind = "provider"
        counts = normalize(event["usage"])
        need(counts["total_tokens"] > 0, "Use explicit zero for non-model work")
    else:
        kind = "counter"
        counts, span = delta(event["before"], event["after"])
    row = {"schema": VERSION, "scope": key, "id": eid, "node": nid, "stage": stage,
           "source": kind, "interval": span, "usage": counts}
    folder = Path(ledger) / "events"
    filename = digest(eid) + ".json"
    if span:
        for p in folder.glob("*.json"):
            old = read(p)
            if old["id"] != eid:
                check_overlap(span, old.get("interval"))
    publish(folder / filename, row)
    return row


def check_overlap(a, b):
    if a and b and a["stream"] == b["stream"]:
        need(a["end"] <= b["start"] or b["end"] <= a["start"], "Overlapping usage intervals")


def mark(ledger, source, target, before):
    """Match one in-flight Codex tool response to the next published usage increment."""
    key, scope = bind(ledger, source)
    eid, node, stage = _target(scope, target)
    folder = Path(ledger) / "marks"
    filename = digest(eid) + ".json"
    value = {"scope": key, "id": eid, "node": node, "stage": stage,
             "before": {"source_id": before["source_id"], "counters": normalize(before["counters"])}}
    publish(folder / filename, value)
    return {"id": eid, "scope": key}


def sync(ledger, log):
    """Reconcile marked single calls only. Ignore unrelated increments and duplicate totals."""
    folder = Path(ledger)
    stream = digest(Path(log).name)
    requested = {}
    for p in (folder / "marks").glob("*.json"):
        task = read(p)
        if task["before"]["source_id"] != stream:
            continue
        need(p.stem == digest(task["id"]), "Invalid marker identity")
        k = task["before"]["counters"]["total_tokens"]
        need(k not in requested, "Two markers target the same inference")
        requested[k] = task
    ready = {}
    previous = None
    for sample in counter_stream(log):
        if previous is not None:
            start = previous["counters"]["total_tokens"]
            end = sample["counters"]["total_tokens"]
            need(end >= start, "Non-monotone counter stream")
            if start in requested and end > start:
                task = requested[start]
                need(previous == task["before"], "Conflicting marker counters")
                ready[start] = sample
        previous = sample
    scopes = {p.stem: read(p) for p in (folder / "routes").glob("*.json")}
    for start, after in ready.items():
        e = requested[start]
        _save_event(ledger, e["scope"], scopes[e["scope"]], {**e, "after": after})
    return {"matched": len(ready), "pending": sorted(e["id"] for n,e in requested.items() if n not in ready)}


def report(ledger):
    root = Path(ledger)
    scopes = {p.stem: read(p) for p in sorted((root / "routes").glob("*.json"))}
    need(scopes, "No registered routes")
    rows, seen, intervals = [], set(), {}
    for key, route in scopes.items():
        need(route["schema"] == VERSION and key == digest([route[x] for x in ("run", "route", "version")]),
             "Wrong route identity")
    for p in sorted((root / "events").glob("*.json")):
        row = read(p)
        need(row["schema"] == VERSION and p.stem == digest(row["id"]) and row["id"] not in seen,
             "Duplicate or invalid event identity")
        seen.add(row["id"])
        need(normalize(row["usage"]) == row["usage"], "Inconsistent usage row")
        route = scopes[row["scope"]]
        span = row["interval"]
        if span:
            need(span["end"] - span["start"] == row["usage"]["total_tokens"], "Invalid interval")
            intervals.setdefault(span["stream"], []).append(span)
        node = route["nodes"][row["node"]] if row["node"] else {"stage": row["stage"], "atom": None}
        rows.append({**row, **node, "playbook": route["playbook"], "run": route["run"],
                     "route_version": route["version"]})
    for spans in intervals.values():
        spans.sort(key=lambda i: i["start"])
        for a,b in zip(spans, spans[1:]):
            check_overlap(a,b)

    def totals(group):
        return {**{k: sum(x["usage"][k] for x in group) if group and
                    all(x["usage"][k] is not None for x in group) else None for k in FIELDS},
                "events": len(group), "measured_events": sum(x["source"] in ("provider","counter") for x in group),
                "mock_events": sum(x["source"] == "mock" for x in group)}

    def grouped(*keys):
        groups = {}
        for row in rows:
            if "atom" in keys and row["atom"] is None:
                continue
            groups.setdefault(tuple(row[k] for k in keys), []).append(row)
        return [dict(zip(keys,k), **totals(v)) for k,v in sorted(groups.items())]

    nodes = []
    for key, route in scopes.items():
        for nid, info in sorted(route["nodes"].items()):
            group = [r for r in rows if r["scope"] == key and r["node"] == nid]
            nodes.append(dict(scope=key, run=route["run"], playbook=route["playbook"],
                              route_version=route["version"], node=nid, **info, **totals(group),
                              sources=sorted({x["source"] for x in group})))
    missing = sum(not n["events"] for n in nodes)
    pending = sum(not (root / "events" / p.name).exists() for p in (root / "marks").glob("*.json"))
    return {"schema": VERSION, "pending_marks": pending, "coverage": {"nodes": len(nodes), "missing": missing},
            "total": totals(rows), "by_playbook": grouped("playbook"),
            "by_stage": grouped("playbook", "stage"), "by_atom": grouped("playbook", "atom"),
            "all_stages": grouped("stage"), "all_atoms": grouped("atom"), "nodes": nodes,
            "overhead": totals([r for r in rows if not r["node"]]), "events": rows}


def main(argv=None):
    cmd = argparse.ArgumentParser(description=__doc__)
    subs = cmd.add_subparsers(dest="action", required=True)
    for name in ("snapshot", "record", "report", "bind", "mark", "sync"):
        part = subs.add_parser(name)
        part.add_argument("--output", type=Path)
        if name in ("snapshot", "mark", "sync"):
            part.add_argument("--log", type=Path, required=True)
        if name != "snapshot":
            part.add_argument("--ledger", type=Path, required=True)
        if name in ("record", "bind", "mark"):
            part.add_argument("--session", type=Path, required=True)
        if name == "mark":
            part.add_argument("--id", required=True)
            group = part.add_mutually_exclusive_group(required=True)
            group.add_argument("--node")
            group.add_argument("--stage")
        if name == "record":
            part.add_argument("--event", type=Path, required=True)
    args = cmd.parse_args(argv)
    if args.action == "snapshot":
        result = snapshot(args.log)
    elif args.action == "mark":
        result = mark(args.ledger, read(args.session), {"id":args.id,"node":args.node,"stage":args.stage},
                      snapshot(args.log))
    elif args.action == "sync":
        result = sync(args.ledger, args.log)
    elif args.action == "bind":
        result = {"scope": bind(args.ledger, read(args.session))[0]}
    elif args.action == "record":
        result = record(args.ledger, read(args.session), read(args.event))
    else:
        result = report(args.ledger)
    if args.output:
        publish(args.output, result)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as error:
        print(json.dumps({"status":"ERROR","message":str(error)}), file=sys.stderr)
        sys.exit(1)
