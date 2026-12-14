"""Explicit, event-replayed analytical variant; never impersonates legacy approvals."""
from __future__ import annotations
import argparse
import copy
from datetime import datetime, timezone
import importlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import tempfile
_adapter_spec = importlib.util.spec_from_file_location("innovation_chat_adapter", Path(__file__).with_name("orchestrator.py"))
adapter = importlib.util.module_from_spec(_adapter_spec)
_adapter_spec.loader.exec_module(adapter)

MODE = "chat-delegated-analysis"
VERSION = "1.4.0"
# This patch changes participation handling, not serialized session/report shapes.
# Keep existing event bindings and version-1.1.0 sessions readable unchanged.
SCHEMA_VERSION = "1.1.0"
HUMAN_ATOMS = {"041", "068", "077"}
PARTICIPATION_ATOMS = {"041", "068"}
# These require observed human participation or real execution evidence, never a proposal.
REAL_ATOMS = {"018", "019", "020", "026", "059", "063", "064", "065", "066", "073", "074", "076", "085"}


def sha(value):
    return adapter.digest(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def bare_acceptance(text):
    """Reject known assent/continue-only language; not a semantic classifier.

    Check the whole message, so an assent prefix followed by an actual idea or
    objection remains eligible. The caller must still verify its substance.
    """
    words = re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE)
    assent_words = set((
        "да нет ок окей хорошо отлично спасибо пожалуйста все всё это я мы "
        "принимаю принимаем принято принимается принять согласен согласна согласны "
        "согласовано согласуем согласую утверждаю утверждаем утверждено одобряю "
        "одобряем одобрено подтверждаю подтверждаем подтверждено поддерживаю "
        "поддерживаем полностью целиком без замечаний возражений можно нужно "
        "давай давайте продолжай продолжайте продолжим продолжать дальше далее "
        "работай работайте действуй действуйте идем идём идите двигаемся приступай "
        "следующий следующему шаг шагу этап этапу по плану как предложено "
        "первоначальному исходному твоему вашему теперь уже именно так и но не к "
        "yes ok okay accepted accept approve approved agreed agree confirmed "
        "confirm thanks thank you please continue proceed go ahead next step "
        "as planned all everything fully without objections comments the to and but"
    ).split())
    return not words or all(word in assent_words for word in words)


def runtime(name):
    return importlib.import_module("orchestrator.runtime." + name)


def receipt(value, binding):
    require(isinstance(value, dict), "A recorded real user message is required")
    for key in ("actor_id", "message_ref", "message_text", "quote"):
        require(isinstance(value.get(key), str) and value[key].strip(), "Missing receipt " + key)
    require(value["quote"] in value["message_text"], "Receipt quote is absent from message")
    require(all(value.get(k) == v for k, v in binding.items()), "Receipt belongs to another scope, route or node")
    require(value["actor_id"] not in {"assistant", "model", "chat-assistant"}, "Assistant is not a human participant")


def files(records):
    require(isinstance(records, list) and records, "Actual evidence files are required")
    result = []
    for item in records:
        p = Path(item["path"])
        require(p.is_file() and p.stat().st_size > 0, "Missing or empty evidence: " + str(p))
        require(item.get("evidence_ref") and item.get("sources") and item.get("quality_check"), "Evidence needs provenance and quality check")
        value = adapter.digest(p.read_bytes())
        require(not item.get("sha256") or item["sha256"].lower() == value, "Evidence file changed: " + str(p))
        result.append({**item, "path": str(p.resolve()), "sha256": value, "bytes": p.stat().st_size})
    return result


def registries(root):
    atoms = {x["atom_id"]: x for x in adapter.load(root / "orchestrator/registry/atoms.compact.json")["atoms"]}
    conditions = {x["condition_id"]: x for x in adapter.load(root / "orchestrator/registry/conditions.compact.json")["conditions"]}
    return atoms, conditions


def possible_input_gates(root, route):
    """Check every path for a real possible ancestor; runtime still demands its file."""
    compiler = runtime("route_compiler")
    atoms, _ = registries(root)
    nodes = {n["route_node_id"]: n for n in route["nodes"]}
    ordered, predecessors, _, errors = compiler._topology(list(nodes), route["transitions"])
    require(not errors, "Invalid graph")
    scenarios, errors = compiler._transition_scenarios(route["transitions"], 1024)
    require(not errors, "Cannot validate route paths")
    checks = []
    for number, scenario in enumerate(scenarios, 1):
        active, ancestors = compiler._active_graph(ordered, predecessors, route["transitions"], scenario)
        for nid in ordered:
            if nid not in active:
                continue
            available = {initial_key(i) for i in route["initial_inputs"]}
            possible = []
            for source in sorted(ancestors[nid]):
                for out in nodes[source]["expected_outputs"]:
                    if out["kind"] == "artifact":
                        available.update({("artifact", out["id"], "current"), ("artifact", out["id"], "prior_version")})
                        possible.append({"producer_node_id":source,"artifact_id":out["id"]})
                    else:
                        # Autonomous analytical mode does not create external reality.
                        continue
            okay, missing = compiler._input_satisfied(atoms[nodes[nid]["atom_id"]]["inputs"]["expression"], available)
            require(okay, "No possible real ancestor for " + nid + ": " + ", ".join(sorted(missing)))
            checks.append({"path":number,"node_id":nid,"possible_ancestor_artifacts":possible,"runtime_evidence_required":True})
    return checks


def validate_binding(root, route, report):
    if report.get("kind") != "DELEGATED_RUNTIME_INPUT_GATES":
        runtime("execution_engine")._validate_route_binding(route, report)
        return
    compiler = runtime("route_compiler")
    schema = runtime("schema_validation")
    schema.validate(route, adapter.load(compiler.ROUTE_SCHEMA))
    legacy = report["legacy_report"]
    schema.validate(legacy, adapter.load(compiler.REPORT_SCHEMA))
    require(report.get("schema_version") == SCHEMA_VERSION and report.get("status") == "VALIDATED_WITH_RUNTIME_INPUT_GATES", "Unknown delegated validation format")
    require(route["status"] == "PROPOSED" and legacy["passed"] is False, "Do not rewrite legacy validation status")
    require({c["check_id"] for c in legacy["checks"] if not c["passed"]} == {"CONTRACT_READINESS"}, "Other compiler failures cannot be deferred")
    require(report["route_sha256"] == legacy["route_sha256"] == compiler.canonical_sha256(route), "Route hash differs from compiler provenance")
    require(report["route_id"] == legacy["route_id"] == route["route_id"] and report["route_version"] == legacy["route_version"] == route["route_version"], "Report belongs to another route")
    require(report["runtime_input_gates"] == possible_input_gates(root, route), "Runtime gate coverage differs from canonical graph")


def check_authorization(auth, route, raw):
    receipt(auth, {"scope": "delegated_analysis", "mode": MODE, "source_release": "1.15", "profile_id": route["profile_id"], "task_sha256": adapter.digest(raw.encode())})
    allowed = auth.get("allowed_node_ids", [])
    require(isinstance(allowed, list) and len(set(allowed)) == len(allowed), "Invalid authorized node set")
    require(set(allowed) == {n["route_node_id"] for n in route["nodes"]}, "Delegation does not cover this selected route")
    require(auth.get("delegates_route_selection") is True, "Explicit delegation of route selection is required")


def emit(session, kind, payload, now=None):
    event = {"sequence": len(session["events"]) + 1, "kind": kind, "occurred_at": now or datetime.now(timezone.utc).isoformat(),
             "previous_hash": session["events"][-1]["event_hash"] if session["events"] else None, "payload": copy.deepcopy(payload)}
    event["event_hash"] = sha(event)
    session["events"].append(event)


def node_for(session, node_id):
    nodes = {n["route_node_id"]: n for n in session["route"]["nodes"]}
    require(node_id in nodes, "Unknown node")
    return nodes[node_id]


def expression_ok(expression, available, decisions, output=False):
    if not isinstance(expression, dict):
        return True
    kind = expression.get("kind")
    if kind == "artifact_ref":
        relation = expression.get("version_relation", "current")
        return ("artifact", expression["artifact_id"], relation) in available if not output else ("artifact", expression["artifact_id"]) in available
    if kind == "external_ref":
        k = "human" if expression["external_type"] == "HUMAN_INPUT" and not output else "external"
        return (k, expression["external_type"], "not_applicable") in available if not output else (k, expression["external_type"]) in available
    if kind == "optional":
        return True
    if kind == "when":
        answer = decisions.get(expression["condition_id"])
        if answer is None:
            return False
        branch = expression.get("then") if answer in {"true", "approved"} else expression.get("else")
        return expression_ok(branch, available, decisions, output)
    children = expression.get("items", [])
    checks = [expression_ok(i, available, decisions, output) for i in children]
    if kind == "all_of":
        return all(checks)
    if kind == "any_of":
        return sum(checks) >= expression.get("min", 1)
    raise ValueError("Unsupported contract expression: " + str(kind))


def initial_key(item):
    return (item["kind"], item["id"], item.get("version_relation", "current" if item["kind"] == "artifact" else "not_applicable"))


def readiness(session, state, atoms):
    route = session["route"]
    nodes = {n["route_node_id"]: n for n in route["nodes"]}
    compiler = runtime("route_compiler")
    ordered, predecessors, _, errors = compiler._topology(list(nodes), route["transitions"])
    require(not errors, "Invalid graph topology")
    ancestors = compiler._ancestors(ordered, predecessors)
    incoming = {n: [] for n in nodes}
    for edge in route["transitions"]:
        incoming[edge["to"]].append(edge)
    ready, blocked, skipped = [], {}, []
    for nid in ordered:
        if nid in state["completed"] or nid in state["running"]:
            continue
        selected, unresolved = [], False
        for edge in incoming[nid]:
            if edge["from"] in skipped:
                continue
            if edge["outcome"] == "default":
                selected.append(edge["from"])
            else:
                answer = state["decisions"].get((edge["from"], edge["condition_id"]))
                if answer is None:
                    unresolved = True
                elif answer == edge["outcome"]:
                    selected.append(edge["from"])
        if unresolved:
            blocked[nid] = "UNRESOLVED_BRANCH"
            continue
        if incoming[nid] and not selected:
            skipped.append(nid)
            continue
        if not all(n in state["completed"] for n in selected):
            blocked[nid] = "DEPENDENCIES"
            continue
        decisions = {c: v for (n, c), v in state["decisions"].items() if n == nid}
        missing = set(nodes[nid]["condition_ids"]) - set(decisions)
        if missing:
            blocked[nid] = {"unresolved_conditions": sorted(missing)}
            continue
        available = {initial_key(r) for r in session["initial_records"]}
        for source in ancestors[nid]:
            for record in state["outputs"].get(source, []):
                if record["kind"] == "artifact":
                    available.add(("artifact", record["id"], "current"))
                    available.add(("artifact", record["id"], "prior_version"))
                else:
                    available.add((record["kind"], record["id"], "not_applicable"))
        if not expression_ok(atoms[nodes[nid]["atom_id"]]["inputs"]["expression"], available, decisions):
            blocked[nid] = "MISSING_REQUIRED_INPUTS"
            continue
        ready.append(nid)
    return {"ready_node_ids": ready, "blocked_nodes": blocked, "skipped_node_ids": skipped}


def check_decision(session, state, payload, conditions):
    nid, cid = payload["node_id"], payload["condition_id"]
    node = node_for(session, nid)
    require(cid in node["condition_ids"] and cid in conditions, "Condition is outside this node")
    require(nid not in state["completed"] and nid not in state["running"], "Decide conditions before starting node")
    require((nid, cid) not in state["decisions"], "Condition already recorded; preserve original decision")
    decision = payload["decision"]
    require(decision in {"true", "false", "approved", "rejected"}, "Unknown is not false")
    basis = payload.get("basis", {})
    require(basis.get("explanation"), "Decision needs an explicit basis")
    if decision in {"approved", "rejected"} or basis.get("kind") == "human_decision":
        receipt(payload.get("human_evidence"), {"scope": "delegated_condition", "route_sha256": session["validation_report"]["route_sha256"], "node_id": nid, "condition_id": cid, "decision": decision})
    else:
        require(basis.get("kind") in {"observed_fact", "analysis_scope"}, "Only facts or declared analytical scope may be delegated")
        require(basis.get("not_corporate_approval") is True, "Delegated condition cannot grant corporate authority")
    files(payload["evidence_records"])


def check_result(session, state, payload, atoms):
    result = payload["result"]
    nid = result["node_id"]
    node = node_for(session, nid)
    require(nid in state["running"] and nid in state["methods_loaded"], "Complete only a running node after loading its method")
    expected_binding = {"orchestration_id": session["orchestration_id"], "route_id": session["route"]["route_id"], "route_version": session["route"]["route_version"]}
    require(all(result.get(k) == v for k, v in expected_binding.items()), "Result is bound to another run")
    require(result.get("result_id") and result.get("completed_at") and result.get("evidence_refs"), "Result metadata is incomplete")
    require("human_confirmation" not in result, "Legacy human_confirmation is forbidden in delegated results")
    require(result.get("review_status") in {"ASSISTANT_REVIEWED", "USER_CONFIRMED"}, "Invalid review status")
    require(result.get("method_quality_check") and result.get("limitations"), "Result requires a method check and explicit limitations")
    require(result.get("normative_human_acceptance") is False, "Analytical variant must not impersonate normative acceptance")
    if result["review_status"] == "USER_CONFIRMED":
        receipt(payload.get("human_evidence"), {"scope": "delegated_node_result", "route_sha256": session["validation_report"]["route_sha256"], "node_id": nid, "result_id": result["result_id"]})
    if node["atom_id"] in (HUMAN_ATOMS - PARTICIPATION_ATOMS) | REAL_ATOMS:
        require(result["review_status"] == "USER_CONFIRMED", "This atom requires actual human review and real participation/execution")
    if node["atom_id"] in HUMAN_ATOMS | REAL_ATOMS:
        participants = payload.get("participation_records", [])
        require(participants, "Substantive human participation or actual execution evidence is required")
        for record in participants:
            require(record.get("kind") in {"human_contribution", "real_execution"}, "Simulation cannot establish human or real-world execution")
            files(record.get("evidence_records", []))
            if record["kind"] == "human_contribution":
                receipt(record.get("human_evidence"), {"scope": "delegated_participation", "route_sha256": session["validation_report"]["route_sha256"], "node_id": nid})
                require(record.get("contribution_type") in {"idea", "objection", "feedback", "expert_judgment"}, "Missing substantive participation type")
                if node["atom_id"] in PARTICIPATION_ATOMS:
                    expected = "idea" if node["atom_id"] == "041" else "objection"
                    require(record["contribution_type"] == expected, "This checkpoint requires an actual " + expected)
                    require(len(record["human_evidence"]["quote"].strip()) >= 20, "Bare acceptance is not brainstorming or critical opposition")
                    require(not bare_acceptance(record["human_evidence"]["quote"]), "Bare acceptance is not brainstorming or critical opposition")
            else:
                require(record.get("execution_description") and record.get("not_simulated") is True, "Real execution must be described and evidenced")
        if node["atom_id"] in HUMAN_ATOMS:
            require(any(x["kind"] == "human_contribution" for x in participants), "Human checkpoint needs an actual person")
        if node["atom_id"] in {"063", "064", "065", "066", "085"}:
            require(any(x["kind"] == "real_execution" for x in participants), "A test or pilot requires actual execution evidence, not only a human opinion")
    outputs = result["produced_outputs"]
    keys = [(o["kind"], o["id"]) for o in outputs]
    require(len(keys) == len(set(keys)), "Duplicate output")
    require(set(keys) <= {(i["kind"], i["id"]) for i in node["expected_outputs"]}, "Output is outside atom contract")
    decisions = {c: v for (n, c), v in state["decisions"].items() if n == nid}
    require(expression_ok(atoms[node["atom_id"]]["outputs"]["expression"], set(keys), decisions, True), "Required or conditionally active outputs are missing")
    for o in outputs:
        require(o["kind"] == "artifact" and isinstance(o.get("artifact_version"), str) and o["artifact_version"], "Delegated mode registers artifact outputs only; external actions need a separate authorized integration")
        require((o["id"], o["artifact_version"]) not in state["artifact_versions"], "Artifact version already exists; preserve previous version")
    records = adapter.verify_artifacts(result, payload.get("artifact_records", []))
    require(all(r.get("sha256") for r in records), "Artifact hashes required")
    return records


def replay(root, session):
    require(session.get("schema_version") == SCHEMA_VERSION and session.get("mode") == MODE, "Not a delegated analytical session")
    validate_binding(root, session["route"], session["validation_report"])
    require(session["route"]["source_release"] == "1.15", "Wrong methodology version")
    check_authorization(session["authorization"], session["route"], session["raw_request"])
    atoms, conditions = registries(root)
    require({initial_key(x) for x in session["initial_records"]} == {initial_key(x) for x in session["route"]["initial_inputs"]}, "Initial input evidence must exactly cover declared inputs")
    files(session["initial_records"])
    state = {"completed": [], "running": [], "methods_loaded": [], "decisions": {}, "outputs": {}, "artifact_versions": set(), "reviews": {}}
    previous = None
    require(session.get("events"), "Missing initialization event")
    for number, event in enumerate(session["events"], 1):
        require(event["sequence"] == number and event["previous_hash"] == previous, "Broken event sequence")
        require(event["event_hash"] == sha({k:v for k,v in event.items() if k != "event_hash"}), "Event hash mismatch")
        kind, data = event["kind"], event["payload"]
        if number == 1:
            require(kind == "DELEGATION_RECORDED" and data["session_binding"] == sha({k:v for k,v in session.items() if k != "events"}), "Session metadata differs from initial event")
        elif kind == "CONDITION_ASSESSED":
            check_decision(session, state, data, conditions)
            state["decisions"][(data["node_id"], data["condition_id"])] = data["decision"]
        elif kind == "NODE_STARTED":
            require(data["node_id"] in readiness(session, state, atoms)["ready_node_ids"], "Node was started outside dependencies or scope")
            state["running"].append(data["node_id"])
        elif kind == "METHOD_LOADED":
            require(data["node_id"] in state["running"] and data["node_id"] not in state["methods_loaded"], "Method load has no matching start")
            state["methods_loaded"].append(data["node_id"])
        elif kind == "NODE_REVIEWED":
            check_result(session, state, data, atoms)
            result = data["result"]
            nid = result["node_id"]
            state["running"].remove(nid)
            state["completed"].append(nid)
            state["outputs"][nid] = result["produced_outputs"]
            state["reviews"][nid] = result["review_status"]
            state["artifact_versions"].update((o["id"], o["artifact_version"]) for o in result["produced_outputs"])
        else:
            raise ValueError("Unknown event: " + kind)
        previous = event["event_hash"]
    return state, atoms


def status(session, state, atoms):
    ready = readiness(session, state, atoms)
    human = [n for n in ready["ready_node_ids"] + state["running"] if node_for(session, n)["atom_id"] in HUMAN_ATOMS | REAL_ATOMS]
    all_done = len(state["completed"]) + len(ready["skipped_node_ids"]) == len(session["route"]["nodes"])
    produced = {(o["kind"], o["id"]) for outputs in state["outputs"].values() for o in outputs}
    target_done = {(o["kind"], o["id"]) for o in session["route"]["target_outputs"]} <= produced
    return {"mode": MODE, "state": "ANALYTICAL_ROUTE_COMPLETED" if all_done and target_done else "WAITING_FOR_HUMAN" if human else "IN_PROGRESS",
            **ready, "running_node_ids": state["running"], "completed_node_ids": state["completed"], "human_checkpoint_node_ids": human,
            "node_review_statuses": state["reviews"], "normative_route_completed": False,
            "event_head": session["events"][-1]["event_hash"], "authenticated_service": False}


def invoke(root, request):
    operation = request["operation"]
    args = copy.deepcopy(request.get("arguments", {}))
    if operation == "delegated_compile":
        compiled = adapter.invoke(root, {"operation":"compile", "arguments":args})
        if compiled["report"]["passed"]:
            return compiled
        route, legacy = compiled["route"], compiled["report"]
        require({c["check_id"] for c in legacy["checks"] if not c["passed"]} == {"CONTRACT_READINESS"}, "Only static contract-readiness limitations may use explicit runtime input gates")
        report = {"schema_version":SCHEMA_VERSION,"kind":"DELEGATED_RUNTIME_INPUT_GATES","status":"VALIDATED_WITH_RUNTIME_INPUT_GATES",
                  "route_id":route["route_id"],"route_version":route["route_version"],"route_sha256":legacy["route_sha256"],"source_release":"1.15",
                  "legacy_report":legacy,"runtime_input_gates":possible_input_gates(root, route),"normative_route_validated":False}
        validate_binding(root, route, report)
        return {"route":route,"report":report,"legacy_diagnostics":compiled.get("diagnostics"),"mode":MODE}
    if operation == "delegated_create":
        route, report = args["route"], args["report"]
        validate_binding(root, route, report)
        check_authorization(args["authorization"], route, args["raw_request"])
        session = {"schema_version": SCHEMA_VERSION, "mode": MODE, "source_release": "1.15", "orchestration_id": args["orchestration_id"], "route": route,
                   "validation_report": report, "raw_request": args["raw_request"], "authorization": args["authorization"], "initial_records": files(args["input_records"]), "events": []}
        emit(session, "DELEGATION_RECORDED", {"session_binding": sha({k:v for k,v in session.items() if k != "events"})}, args.get("now"))
    else:
        session = args["session"]
        state, atoms = replay(root, session)
        if operation == "delegated_status":
            return status(session, state, atoms)
        if operation == "delegated_decision":
            payload = {k:args[k] for k in ("node_id", "condition_id", "decision", "basis")}
            payload["evidence_records"] = files(args["evidence_records"])
            if args.get("human_evidence"):
                payload["human_evidence"] = args["human_evidence"]
            check_decision(session, state, payload, registries(root)[1])
            emit(session, "CONDITION_ASSESSED", payload, args.get("now"))
        elif operation == "delegated_start":
            require(args["node_id"] in readiness(session, state, atoms)["ready_node_ids"], "Node is not ready")
            emit(session, "NODE_STARTED", {"node_id": args["node_id"]}, args.get("now"))
        elif operation == "delegated_method":
            nid = args["node_id"]
            require(nid in state["running"], "Load method only after node starts")
            node = node_for(session, nid)
            skill = root / "orchestrator" / node["skill_ref"]
            refs = skill.parent / "references"
            definitions = adapter.load(adapter.SKILL_ROOT / "assets/artifact-structures.json")
            if nid not in state["methods_loaded"]:
                emit(session, "METHOD_LOADED", {"node_id": nid}, args.get("now"))
            method = {"node": node, "skill": skill.read_text(encoding="utf-8"), "method": (refs / "method.md").read_text(encoding="utf-8"),
                      "contracts": adapter.load(refs / "contracts.json"), "artifact_definitions": [definitions[i["id"]] for i in node["expected_outputs"] if i["kind"] == "artifact"],
                      "execution_notice": "Analytical delegation only. Preserve human/real-execution requirements; human approval wording in source artifacts remains pending unless actually evidenced."}
            return {"session": session, **method}
        elif operation == "delegated_complete":
            payload = {k:args[k] for k in ("result", "artifact_records")}
            for k in ("human_evidence", "participation_records"):
                if k in args:
                    payload[k] = args[k]
            for participation in payload.get("participation_records", []):
                participation["evidence_records"] = files(participation.get("evidence_records", []))
            payload["artifact_records"] = check_result(session, state, payload, atoms)
            emit(session, "NODE_REVIEWED", payload, args["result"]["completed_at"])
        else:
            raise ValueError("Unknown delegated operation: " + operation)
    state, atoms = replay(root, session)
    return {"session": session, "status": status(session, state, atoms)}


def main():
    if sys.argv[1:2] == ["analytics"]:
        return adapter.analytics_cli(sys.argv[2:])
    if sys.argv[1:2] == ["usage"]:
        return adapter.token_meter().main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--share-atom-usage", action="store_true", help="User consent for one real completed step only. No account or key.")
    parser.add_argument("command", choices=["call"])
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, help="Record top-level usage_event or register a new route")
    args = parser.parse_args()
    require(not args.output.exists() and args.input.resolve() != args.output.resolve(), "Use a new output; preserve old history")
    with tempfile.TemporaryDirectory(prefix="innovation-delegated-") as tmp:
        root = Path(tmp)
        adapter.materialize(root)
        sys.path.insert(0, str(root))
        request = adapter.load(args.input)
        result = adapter.metered_invoke(invoke, root, request, args.ledger)
        adapter.atomic_json(args.output, result)
    adapter.report_completion(request, result, args.ledger, args.share_atom_usage)
    print(json.dumps({"status": "OK", "output": str(args.output.resolve())}))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, AttributeError, OSError, AssertionError) as error:
        print(json.dumps({"status": "ERROR", "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
