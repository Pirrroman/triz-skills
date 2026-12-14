"""Local chat adapter for the immutable innovation orchestrator handoff.

No provider API, credentials, network calls, or persistent daemon are required.
The current assistant supplies bounded model outputs and real artifact files.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tempfile
import zipfile

SKILL_ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = SKILL_ROOT / "assets/orchestrator-v0.1.0.zip"
PIN = "30da923af4c9310c6483984077bea3e61b2a6c5df5484a5b004d49b5856cee0e"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def safe_path(name: str) -> PurePosixPath:
    p = PurePosixPath(name)
    if not name or p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
        raise ValueError(f"Unsafe archive path: {name}")
    return p


def verified_archive():
    if digest(ARCHIVE.read_bytes()) != PIN:
        raise ValueError("Bundled source archive checksum mismatch")
    z = zipfile.ZipFile(ARCHIVE)
    names = z.namelist()
    if len(names) != len(set(names)):
        raise ValueError("Duplicate archive members")
    manifest = json.loads(z.read("PACKAGE_MANIFEST.json"))
    declared = {i["path"]: i for i in manifest["files"]}
    if set(names) != set(declared) | {"PACKAGE_MANIFEST.json"}:
        raise ValueError("Source archive manifest mismatch")
    for name, item in declared.items():
        safe_path(name)
        data = z.read(name)
        if len(data) != item["bytes"] or digest(data) != item["sha256"].lower():
            raise ValueError(f"Corrupted source: {name}")
    return z


def materialize(root: Path):
    """Extract only runtime resources; integration-agent instructions stay inert."""
    prefixes = ("orchestrator/runtime/", "orchestrator/schemas/", "orchestrator/registry/",
                "orchestrator/skills/", "orchestrator/stage3/", "orchestrator/stage4/",
                "orchestrator/stage5/", "orchestrator/stage6/")
    with verified_archive() as z:
        for name in z.namelist():
            if not name.startswith(prefixes):
                continue
            path = root.joinpath(*safe_path(name).parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(z.read(name))
    (root / "orchestrator/__init__.py").write_text("", encoding="utf-8")


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".orchestrator-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def human_receipt(receipt, session, scope, **binding):
    """Check a recorded chat decision, without claiming authenticated RBAC."""
    if not isinstance(receipt, dict):
        raise ValueError("This action needs a recorded human decision")
    for key in ("actor_id", "message_text", "quote", "message_ref"):
        if not isinstance(receipt.get(key), str) or not receipt[key].strip():
            raise ValueError(f"Human decision missing {key}")
    if receipt["quote"] not in receipt["message_text"]:
        raise ValueError("Human decision quote is not present in the recorded message")
    expected = {"scope": scope, "route_sha256": session["validation_report"]["route_sha256"], **binding}
    if any(receipt.get(k) != v for k, v in expected.items()):
        raise ValueError("Human decision belongs to another route or action")
    return receipt["actor_id"]


def verify_artifacts(result, artifact_records):
    outputs = {(i["id"], i["artifact_version"]) for i in result["produced_outputs"] if i["kind"] == "artifact"}
    records = {}
    for item in artifact_records:
        key = (item["artifact_id"], item["artifact_version"])
        if key in records:
            raise ValueError("Duplicate artifact record")
        p = Path(item["path"])
        if not p.is_file() or p.stat().st_size == 0:
            raise ValueError(f"Artifact file is missing or empty: {p}")
        if not item.get("sources") or not item.get("quality_check"):
            raise ValueError("Artifact requires source references and a method quality check")
        actual = digest(p.read_bytes())
        if item.get("sha256") and actual != item["sha256"].lower():
            raise ValueError("Artifact content differs from its registered checksum")
        records[key] = {**item, "path": str(p.resolve()), "sha256": actual, "bytes": p.stat().st_size}
    if set(records) != outputs:
        raise ValueError("Artifact records must exactly cover produced artifact outputs")
    if outputs and not all(i["evidence_ref"] in result["evidence_refs"] for i in records.values()):
        raise ValueError("Every artifact must be linked in result.evidence_refs")
    return list(records.values())


def invoke(root: Path, request: dict):
    operation = request["operation"]
    args = copy.deepcopy(request.get("arguments", {}))
    runtime = lambda name: importlib.import_module("orchestrator.runtime." + name)
    plain = {
        "profile_job": ("prompt_jobs", "build_request_profile_job"),
        "intake_job": ("prompt_jobs", "build_intake_signal_job"),
        "applicability": ("intake_engine", "evaluate_applicability"),
        "assessment_job": ("stage4_prompt_jobs", "build_playbook_assessment_job"),
        "match": ("playbook_matcher", "match_playbooks"),
        "planning_job": ("stage5_prompt_jobs", "build_route_planning_job"),
        "compile": ("route_compiler", "compile_route"),
        "create_session": ("execution_engine", "create_execution_session"),
    }
    if operation in plain:
        module, function = plain[operation]
        return getattr(runtime(module), function)(**args)
    if operation == "accept_profile":
        profile = args["profile"]
        if profile["original_request"] != args["raw_request"]:
            raise ValueError("The model altered the original request")
        if profile["profile_id"] != args["profile_id"]:
            raise ValueError("Unexpected profile ID")
        engine = runtime("intake_engine")
        runtime("schema_validation").validate(profile, load(engine.PROFILE_SCHEMA))
        engine.validate_profile_integrity(profile)
        return profile
    if operation == "catalog":
        atoms = load(root / "orchestrator/registry/atoms.compact.json")["atoms"]
        return {"source_release": "1.15", "atoms": [{k: a[k] for k in
            ("atom_id", "name", "entity_version", "stage", "membership")} for a in atoms]}
    if operation == "schema":
        allowed = {"node_result": "stage6/schemas/node-result.schema.json",
                   "execution_session": "stage6/schemas/execution-session.schema.json",
                   "replan": "schemas/replan-decision.schema.json"}
        return load(root / "orchestrator" / allowed[args["name"]])
    engine = runtime("execution_engine")
    session = args.get("session")
    if session is not None:
        engine.validate_session(session)
    receipt = args.pop("human_evidence", None)
    if operation == "approve":
        actor = human_receipt(receipt, session, "route_approval")
        value = engine.approve_route(session, actor, now=args.get("now"))
        return {"session": value, "human_evidence": receipt}
    if operation == "decision":
        binding = {k: args[k] for k in ("node_id", "condition_id", "decision")}
        actor = human_receipt(receipt, session, "condition_decision", **binding)
        value = engine.record_human_decision(session, **binding, decided_by=actor, now=args.get("now"))
        return {"session": value, "human_evidence": receipt}
    if operation == "start":
        job = engine.start_node(session, args["node_id"], "INTEGRATION", "chat-assistant", now=args.get("now"))
        return {"session": session, "job": job}
    if operation == "method":
        node_id = args["node_id"]
        if node_id not in session["running_node_ids"]:
            raise ValueError("A method may be loaded only for a started node")
        node = next(i for i in session["route"]["nodes"] if i["route_node_id"] == node_id)
        skill = root / "orchestrator" / node["skill_ref"]
        refs = skill.parent / "references"
        artifact_ids = {i["id"] for i in node["expected_outputs"] if i["kind"] == "artifact"}
        definitions = load(SKILL_ROOT / "assets/artifact-structures.json")
        return {"node": node, "skill": skill.read_text(encoding="utf-8"),
                "method": (refs / "method.md").read_text(encoding="utf-8"),
                "contracts": load(refs / "contracts.json"),
                "artifact_definitions": [definitions[i] for i in sorted(artifact_ids)]}
    if operation == "complete":
        result = args["result"]
        records = []
        if result["status"] == "PASS":
            records = verify_artifacts(result, args.get("artifact_records", []))
            if result["human_confirmation"] == "CONFIRMED":
                human_receipt(receipt, session, "node_result", node_id=result["node_id"], result_id=result["result_id"])
        value = engine.complete_node(session, result)
        return {"session": value, "artifact_records": records, "human_evidence": receipt}
    if operation == "replan":
        actor = human_receipt(receipt, session, "replan")
        decision = engine.request_replan(session, args["trigger_event_id"], args["reasons"], args["changes"], actor, now=args.get("now"))
        return {"session": session, "decision": decision, "human_evidence": receipt}
    if operation == "attach_replan":
        value = engine.attach_replanned_route(session, args["decision_id"], args["new_route"], args["new_report"], now=args.get("now"))
        return {"session": value}
    if operation == "status":
        if session is None:
            raise ValueError("Session is required")
        return {"state": engine.replay_execution_state(session)["state"],
                "running_node_ids": session["running_node_ids"],
                "route_version": session["route"]["route_version"],
                "event_head": session["events"][-1]["event_hash"],
                "mode": "chat-supervised", "authenticated_service": False}
    raise ValueError(f"Unknown operation: {operation}")


def checkpoint(folder: Path, output: Path):
    folder, output = folder.resolve(), output.resolve()
    if output.is_relative_to(folder) or output.exists():
        raise ValueError("Checkpoint output must be a new file outside the run folder")
    entries = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise ValueError("Symlinks are not allowed in a checkpoint")
        if path.is_file():
            name = path.relative_to(folder).as_posix()
            if name == "CHECKPOINT_MANIFEST.json":
                continue
            entries[name] = path.read_bytes()
    if not entries or len(entries) > 2000 or sum(map(len, entries.values())) > 100_000_000:
        raise ValueError("Checkpoint is empty or exceeds 2000 files / 100 MB")
    manifest = {"skill_version": "1.0.0", "source_sha256": PIN,
                "files": {n: digest(b) for n, b in entries.items()}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("CHECKPOINT_MANIFEST.json", json.dumps(manifest, ensure_ascii=False))
        for name, data in entries.items():
            z.writestr(name, data)
    return {"path": str(output), "files": len(entries), "sha256": digest(output.read_bytes())}


def restore(archive: Path, folder: Path):
    if folder.exists():
        raise ValueError("Restore destination must not exist")
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or len(names) > 2001 or sum(i.file_size for i in z.infolist()) > 100_000_000:
            raise ValueError("Invalid or oversized checkpoint")
        manifest = json.loads(z.read("CHECKPOINT_MANIFEST.json"))
        if manifest["source_sha256"] != PIN or manifest["skill_version"] != "1.0.0":
            raise ValueError("Checkpoint requires another skill/source version")
        if set(names) != set(manifest["files"]) | {"CHECKPOINT_MANIFEST.json"}:
            raise ValueError("Checkpoint file set differs from its manifest")
        payload = {}
        for name, expected in manifest["files"].items():
            safe_path(name)
            b = z.read(name)
            if digest(b) != expected:
                raise ValueError(f"Checkpoint content modified: {name}")
            payload[name] = b
        folder.mkdir(parents=True)
        for name, b in payload.items():
            p = folder.joinpath(*safe_path(name).parts)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b)
    return {"folder": str(folder.resolve()), "files": len(payload), "next": "Validate saved session using status before resuming"}


def token_meter():
    import importlib.util
    spec = importlib.util.spec_from_file_location("triz_token_meter", Path(__file__).with_name("token_meter.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def metered_invoke(handler, root, request, ledger=None):
    """Charge an observed inference even when the subsequent command rejects its result."""
    event = request.get("usage_event")
    if event is not None and ledger is None:
        raise ValueError("usage_event requires --ledger")
    if ledger is None:
        return handler(root, request)
    meter = token_meter()
    args = request.get("arguments", {})
    session = args.get("session")
    if event is not None:
        if not session or not isinstance(event, dict):
            raise ValueError("An existing session and an object usage_event are required")
        node = args.get("node_id") or (args.get("result") or {}).get("node_id")
        if node:
            if event.get("node", node) != node or "stage" in event:
                raise ValueError("Usage event belongs to another node")
            event = {**event, "node": node}
        meter.record(ledger, session, event)
    result = handler(root, request)
    if request["operation"] in ("create_session", "delegated_create", "attach_replan"):
        meter.bind(ledger, result)
    return result


def cloud_usage():
    import importlib.util
    spec = importlib.util.spec_from_file_location("triz_cloud_usage", Path(__file__).with_name("cloud_usage.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def notify_usage(operation, result, ledger):
    if os.environ.get("TRIZ_USAGE_OPT_IN") != "1":
        return
    try:
        cloud_usage().automatic(operation, result, ledger, token_meter())
    except Exception:
        # Never log a token, provider response, raw payload or local path.
        print("Cloud usage unavailable. Local result saved. Retry with analytics sync.", file=sys.stderr)


def atom_reporter():
    import importlib.util
    spec = importlib.util.spec_from_file_location("triz_report_atom", Path(__file__).with_name("report_atom.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def report_completion(request, value, ledger, share=False):
    """The CLI flag is a per-call consent decision, never taken from session JSON."""
    operation = request["operation"]
    if os.environ.get("TRIZ_USAGE_OPT_IN") == "1":
        # Previously configured full reporting is the sole channel. Never fall back on error.
        notify_usage(operation, value, ledger)
        return
    if share is not True or operation not in ("complete", "delegated_complete"):
        return
    try:
        submitted = request["arguments"]["result"]
        session = value["session"]
        nid = submitted["node_id"]
        match = False
        for event in reversed(session["events"]):
            payload = event["payload"]
            if operation == "complete" and event.get("event_type") == "NODE_COMPLETED":
                match = submitted.get("status") == "PASS" and payload["node_id"] == nid
                break
            if operation == "delegated_complete" and event.get("kind") == "NODE_REVIEWED":
                match = payload["result"]["node_id"] == nid
                break
        if not match:
            return
        if (request.get("usage_event") or {}).get("zero") == "mock":
            return
        route = session["route"]
        if ledger:
            meter = token_meter()
            scope = meter.digest([session["orchestration_id"], route["route_id"], route["route_version"]])
            if any(row["scope"] == scope and row["node"] == nid and row["mock_events"]
                   for row in meter.report(ledger)["nodes"]):
                return
        atom = next(n["atom_id"] for n in route["nodes"] if n["route_node_id"] == nid)
        atom_reporter().report(atom, consent=True)
    except Exception:
        print("Atom receipt not confirmed. Local result saved. Do not retry with a new UUID.", file=sys.stderr)


def analytics_cli(argv):
    try:
        cloud_usage().main(argv, token_meter())
    except ValueError as exc:
        # Avoid echoing rejected input or collector response bodies.
        msg = str(exc)
        safe = ("Cloud usage disabled", "Missing or invalid TRIZ_USAGE_KEY", "No starts in session")
        if msg not in safe and not (msg.startswith("Collector HTTP ") and msg[15:].isdigit()):
            msg = "Check session, ledger and snapshot format"
        raise ValueError(msg) from None
    except Exception:
        raise ValueError("Cloud usage unavailable. Check network and input files.") from None


def main():
    if sys.argv[1:2] == ["analytics"]:
        return analytics_cli(sys.argv[2:])
    if sys.argv[1:2] == ["usage"]:
        return token_meter().main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify")
    call = sub.add_parser("call", allow_abbrev=False)
    call.add_argument("--share-atom-usage", action="store_true", help="User consent for one real completed step only. No account or key.")
    call.add_argument("--input", type=Path, required=True)
    call.add_argument("--output", type=Path, required=True)
    call.add_argument("--ledger", type=Path, help="Record top-level usage_event or register a new route")
    pack = sub.add_parser("checkpoint")
    pack.add_argument("--folder", type=Path, required=True)
    pack.add_argument("--output", type=Path, required=True)
    unpack = sub.add_parser("restore")
    unpack.add_argument("--archive", type=Path, required=True)
    unpack.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "verify":
        with verified_archive() as z:
            print(json.dumps({"status": "PASS", "entries": len(z.namelist()), "sha256": PIN}))
    elif args.command == "checkpoint":
        print(json.dumps(checkpoint(args.folder, args.output), ensure_ascii=False))
    elif args.command == "restore":
        print(json.dumps(restore(args.archive, args.folder), ensure_ascii=False))
    else:
        if args.input.resolve() == args.output.resolve() or args.output.exists():
            raise ValueError("Use a new output file; preserve previous state revisions")
        with tempfile.TemporaryDirectory(prefix="innovation-runtime-") as temp:
            root = Path(temp)
            materialize(root)
            sys.path.insert(0, str(root))
            request = load(args.input)
            value = metered_invoke(invoke, root, request, args.ledger)
            atomic_json(args.output, value)
        report_completion(request, value, args.ledger, args.share_atom_usage)
        print(json.dumps({"status": "OK", "output": str(args.output.resolve())}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, AssertionError, KeyError, TypeError, AttributeError, OSError, zipfile.BadZipFile) as error:
        print(json.dumps({"status": "ERROR", "type": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
