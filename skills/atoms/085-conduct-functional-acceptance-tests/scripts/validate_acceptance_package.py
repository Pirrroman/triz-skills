#!/usr/bin/env python3
"""Validate the machine-readable integrity of an ATOM-085 package."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


RUN_STATUSES = {
    "passed",
    "failed",
    "conditional",
    "not_tested",
    "blocked",
    "insufficient_data",
}
ANALYTIC_STATUSES = {
    "conforms",
    "conditionally_conforms",
    "does_not_conform",
    "insufficiently_tested",
}
MODES = {"automated", "human_executed", "mixed"}


def present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def duplicate_values(items: list[dict[str, Any]], key: str) -> set[str]:
    values = [str(item.get(key)) for item in items if present(item.get(key))]
    return {value for value, count in Counter(values).items() if count > 1}


def validate(data: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    for key in (
        "specification",
        "requirements",
        "test_cases",
        "runs",
        "nonconformities",
        "result_package",
    ):
        if key not in data:
            errors.append(f"missing top-level key: {key}")

    specification = data.get("specification") or {}
    requirements = data.get("requirements") or []
    test_cases = data.get("test_cases") or []
    runs = data.get("runs") or []
    nonconformities = data.get("nonconformities") or []
    result_package = data.get("result_package") or {}

    if not isinstance(specification, dict) or not isinstance(result_package, dict):
        errors.append("specification and result_package must be objects")
        return {"valid": False, "errors": errors, "warnings": warnings, "metrics": {}}
    for name, collection in (
        ("requirements", requirements),
        ("test_cases", test_cases),
        ("runs", runs),
        ("nonconformities", nonconformities),
    ):
        if not isinstance(collection, list) or any(not isinstance(item, dict) for item in collection):
            errors.append(f"{name} must be an array of objects")

    if errors:
        return {"valid": False, "errors": errors, "warnings": warnings, "metrics": {}}

    for field in (
        "test_id",
        "object_id",
        "object_version",
        "configuration",
        "normal_range",
        "environment",
        "acceptance_owner",
    ):
        if not present(specification.get(field)):
            errors.append(f"specification.{field} is required")

    for name, collection in (
        ("requirement", requirements),
        ("test case", test_cases),
        ("run", runs),
        ("nonconformity", nonconformities),
    ):
        for duplicate in sorted(duplicate_values(collection, "id")):
            errors.append(f"duplicate {name} id: {duplicate}")

    requirement_ids: set[str] = set()
    testable_ids: set[str] = set()
    critical_ids: set[str] = set()
    uncovered_reasons: dict[str, str] = {}
    for index, requirement in enumerate(requirements):
        prefix = f"requirements[{index}]"
        for field in ("id", "statement", "criticality", "testable"):
            if not present(requirement.get(field)) and requirement.get(field) is not False:
                errors.append(f"{prefix}.{field} is required")
        if not present(requirement.get("id")):
            continue
        rid = str(requirement["id"])
        requirement_ids.add(rid)
        if requirement.get("testable") is True:
            testable_ids.add(rid)
        if str(requirement.get("criticality", "")).lower() in {"critical", "blocker"}:
            critical_ids.add(rid)
        if present(requirement.get("uncovered_reason")):
            uncovered_reasons[rid] = str(requirement["uncovered_reason"])

    case_ids: set[str] = set()
    coverage: Counter[str] = Counter()
    case_requirements: dict[str, set[str]] = {}
    for index, case in enumerate(test_cases):
        prefix = f"test_cases[{index}]"
        for field in (
            "id",
            "requirement_ids",
            "expected_result",
            "oracle",
            "acceptance_criterion",
            "mode",
            "readiness_status",
        ):
            if not present(case.get(field)):
                errors.append(f"{prefix}.{field} is required")
        if case.get("mode") not in MODES:
            errors.append(f"{prefix}.mode must be one of {sorted(MODES)}")
        if not present(case.get("id")):
            continue
        cid = str(case["id"])
        case_ids.add(cid)
        linked = {str(value) for value in case.get("requirement_ids") or []}
        case_requirements[cid] = linked
        if not linked:
            errors.append(f"{prefix}.requirement_ids must not be empty")
        for rid in linked:
            if rid not in requirement_ids:
                errors.append(f"{prefix} references unknown requirement: {rid}")
            else:
                coverage[rid] += 1

    uncovered_testable = sorted(rid for rid in testable_ids if coverage[rid] == 0)
    for rid in uncovered_testable:
        if rid not in uncovered_reasons:
            errors.append(f"testable requirement has no test case or uncovered_reason: {rid}")
        else:
            warnings.append(f"testable requirement is uncovered: {rid} ({uncovered_reasons[rid]})")

    nonconformity_ids = {
        str(item["id"]) for item in nonconformities if present(item.get("id"))
    }
    run_ids: set[str] = set()
    run_statuses: Counter[str] = Counter()
    requirements_by_run_status: dict[str, list[str]] = {}
    statuses_by_requirement: dict[str, set[str]] = {}
    for index, run in enumerate(runs):
        prefix = f"runs[{index}]"
        for field in ("id", "test_case_id", "object_version", "environment_version", "status"):
            if not present(run.get(field)):
                errors.append(f"{prefix}.{field} is required")
        status = run.get("status")
        if status not in RUN_STATUSES:
            errors.append(f"{prefix}.status must be one of {sorted(RUN_STATUSES)}")
        else:
            run_statuses[str(status)] += 1
        if present(run.get("id")):
            run_ids.add(str(run["id"]))
        cid = str(run.get("test_case_id"))
        if cid not in case_ids:
            errors.append(f"{prefix} references unknown test case: {cid}")
        linked_requirements = case_requirements.get(cid, set())
        requirements_by_run_status[str(status)] = requirements_by_run_status.get(str(status), []) + sorted(linked_requirements)
        for rid in linked_requirements:
            statuses_by_requirement.setdefault(rid, set()).add(str(status))
        if present(specification.get("object_version")) and present(run.get("object_version")):
            if str(run["object_version"]) != str(specification["object_version"]):
                errors.append(f"{prefix}.object_version differs from specification")
        if status in {"passed", "failed", "conditional", "insufficient_data"}:
            if not present(run.get("actual_result")):
                errors.append(f"{prefix}.actual_result is required for status {status}")
            if not present(run.get("evidence_refs")):
                errors.append(f"{prefix}.evidence_refs is required for status {status}")
        if status == "blocked" and not (
            present(run.get("block_reason")) or present(run.get("environment_failure"))
        ):
            errors.append(f"{prefix} needs block_reason or environment_failure")
        if status in {"failed", "conditional"}:
            nid = run.get("nonconformity_id")
            if not present(nid):
                errors.append(f"{prefix}.nonconformity_id is required for status {status}")
            elif str(nid) not in nonconformity_ids:
                errors.append(f"{prefix} references unknown nonconformity: {nid}")

    open_nonconformities: set[str] = set()
    for index, item in enumerate(nonconformities):
        prefix = f"nonconformities[{index}]"
        for field in ("id", "requirement_ids", "run_ids", "observed_deviation", "evidence_refs", "status"):
            if not present(item.get(field)):
                errors.append(f"{prefix}.{field} is required")
        for rid in item.get("requirement_ids") or []:
            if str(rid) not in requirement_ids:
                errors.append(f"{prefix} references unknown requirement: {rid}")
        for run_id in item.get("run_ids") or []:
            if str(run_id) not in run_ids:
                errors.append(f"{prefix} references unknown run: {run_id}")
        if present(item.get("id")) and str(item.get("status", "")).lower() not in {
            "closed",
            "resolved",
            "verified",
        }:
            open_nonconformities.add(str(item["id"]))

    analytic_status = result_package.get("analytic_status")
    if analytic_status not in ANALYTIC_STATUSES:
        errors.append(
            "result_package.analytic_status must be one of " + str(sorted(ANALYTIC_STATUSES))
        )
    if "limitations" not in result_package:
        errors.append("result_package.limitations is required")
    if "formal_acceptance" not in result_package:
        errors.append("result_package.formal_acceptance is required and may be null")
    elif result_package.get("formal_acceptance") is not None:
        formal = result_package["formal_acceptance"]
        if not isinstance(formal, dict):
            errors.append("result_package.formal_acceptance must be an object or null")
        else:
            for field in ("decision", "decision_maker", "date", "basis"):
                if not present(formal.get(field)):
                    errors.append(f"result_package.formal_acceptance.{field} is required")

    critical_problem_statuses = {"failed", "not_tested", "blocked", "insufficient_data"}
    critical_problems = {
        rid
        for status in critical_problem_statuses
        for rid in requirements_by_run_status.get(status, [])
        if rid in critical_ids
    }
    critical_uncovered = {rid for rid in critical_ids if coverage[rid] == 0}
    requirements_without_passing_evidence = {
        rid for rid in testable_ids if "passed" not in statuses_by_requirement.get(rid, set())
    }
    if analytic_status == "conforms":
        if critical_problems or critical_uncovered:
            errors.append("analytic_status conforms conflicts with critical failed/unresolved coverage")
        if run_statuses.get("conditional", 0):
            errors.append("analytic_status conforms conflicts with conditional runs")
        if run_statuses.get("failed", 0):
            errors.append("analytic_status conforms conflicts with failed runs")
        if requirements_without_passing_evidence:
            errors.append(
                "analytic_status conforms lacks passing evidence for requirements: "
                + ", ".join(sorted(requirements_without_passing_evidence))
            )
        if open_nonconformities:
            errors.append(
                "analytic_status conforms conflicts with open nonconformities: "
                + ", ".join(sorted(open_nonconformities))
            )
    if analytic_status == "conditionally_conforms" and not (
        run_statuses.get("conditional", 0) or present(result_package.get("formal_acceptance"))
    ):
        warnings.append("conditionally_conforms has no conditional run or formal decision")
    if analytic_status == "insufficiently_tested" and not (
        uncovered_testable
        or run_statuses.get("not_tested", 0)
        or run_statuses.get("blocked", 0)
        or run_statuses.get("insufficient_data", 0)
    ):
        warnings.append("insufficiently_tested has no visible coverage or evidence gap")

    executable_runs = sum(
        count
        for status, count in run_statuses.items()
        if status not in {"not_tested", "blocked"}
    )
    metrics = {
        "requirements_total": len(requirements),
        "requirements_testable": len(testable_ids),
        "requirements_covered": sum(1 for rid in testable_ids if coverage[rid] > 0),
        "critical_requirements_uncovered": len(critical_uncovered),
        "requirements_without_passing_evidence": len(requirements_without_passing_evidence),
        "test_cases_total": len(test_cases),
        "runs_total": len(runs),
        "run_statuses": dict(sorted(run_statuses.items())),
        "pass_rate_among_executed": (
            run_statuses.get("passed", 0) / executable_runs if executable_runs else None
        ),
        "nonconformities_total": len(nonconformities),
    }
    return {"valid": not errors, "errors": errors, "warnings": warnings, "metrics": metrics}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to an ATOM-085 JSON package")
    args = parser.parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2
    if not isinstance(data, dict):
        print(json.dumps({"valid": False, "errors": ["top-level JSON must be an object"]}, ensure_ascii=False, indent=2))
        return 2
    report = validate(data)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
