"""Read-only cross-check for the TRIZ 1.15 local extension 076. Never grants authority."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def rows(obj, key):
    value = obj.get(key)
    if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
        return []
    return value


def valid_time(value):
    if not nonempty(value) or not re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)", value
    ):
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) <= datetime.now(timezone.utc)
    except (ValueError, OverflowError):
        return False


def check(route, registry, node_id):
    issues = []
    if not isinstance(route, dict) or not isinstance(registry, dict):
        return ["EXPECTED_JSON_OBJECTS"]
    if route.get("source_release") != "1.15" or registry.get("source_release") != "1.15":
        issues.append("RELEASE_MISMATCH")
    if registry.get("schema_version") != "0.1.0" or not nonempty(registry.get("registry_version")):
        issues.append("REGISTRY_VERSION_INVALID")
    if route.get("status") not in ("VALIDATED", "APPROVED"):
        issues.append("ROUTE_NOT_VALIDATED")
    nodes = [x for x in rows(route, "nodes") if x.get("route_node_id") == node_id]
    if not re.fullmatch(r"RN-[0-9]{3,}", node_id) or len(nodes) != 1:
        issues.append("NODE_MISSING_OR_AMBIGUOUS")
    elif nodes[0].get("atom_id") != "076" or nodes[0].get("atom_version") != "1.0":
        issues.append("WRONG_ATOM_OR_VERSION")
    auths = [x for x in rows(route, "extension_authorizations") if x.get("atom_id") == "076"]
    if len(auths) != 1:
        return issues + ["AUTHORIZATION_MISSING_OR_AMBIGUOUS"]
    auth = auths[0]
    if not valid_time(auth.get("approved_at")):
        issues.append("APPROVAL_TIME_INVALID")
    procedure = auth.get("procedure_id")
    matches = [p for p in rows(registry, "procedures") if p.get("procedure_id") == procedure]
    if not nonempty(procedure) or len(matches) != 1:
        return issues + ["PROCEDURE_MISSING_OR_AMBIGUOUS"]
    entry = matches[0]
    if entry.get("atom_id") != "076" or entry.get("status") != "ACTIVE":
        issues.append("PROCEDURE_WRONG_ATOM_OR_INACTIVE")
    people = entry.get("authorized_approvers")
    if (not isinstance(people, list) or not all(map(nonempty, people))
            or len(people) != len(set(people)) or auth.get("approved_by") not in people):
        issues.append("APPROVER_NOT_VERIFIED")
    return issues


def unique_object(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return data


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", type=Path)
    parser.add_argument("registry", type=Path)
    parser.add_argument("--node", required=True)
    args = parser.parse_args()
    try:
        issues = check(read(args.route), read(args.registry), args.node)
    except (OSError, ValueError, RecursionError):
        print(json.dumps({"status": "INPUT_ERROR", "grants_authorization": False}))
        return 2
    print(json.dumps({"status": "BLOCKED" if issues else "RECORDS_MATCH",
                      "issues": issues, "grants_authorization": False}))
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
