#!/usr/bin/env python3
"""Validate a machine-readable АТОМ-075 knowledge package.

The validator intentionally uses only the Python standard library. It checks
cross-artifact references and methodological invariants that JSON Schema alone
cannot express. Exit 0 means no errors; warnings may remain and must be shown to
the human approver.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


FINAL_PACKAGE_STATUSES = {
    "approved",
    "approved_with_conditions",
    "internal_case_only",
}
APPROVED_ITEM_STATUSES = {
    "approved",
    "approved_with_conditions",
    "internal_case_only",
}
EPISTEMIC_STATUSES = {
    "fact",
    "derived_conclusion",
    "human_interpretation",
    "hypothesis",
    "generalized_lesson",
    "negative_result",
}
GENERALIZATION_LEVELS = {
    "case_only",
    "reusable_with_conditions",
    "pattern_candidate",
}
RUN_MODES = {"PRIMARY", "DELTA_AFTER_077", "AUDIT"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_dict(report: Report, value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        report.error(path, "expected object")
        return {}
    return value


def require_list(report: Report, value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        report.error(path, "expected array")
        return []
    return value


def require_keys(report: Report, obj: dict[str, Any], keys: list[str], path: str) -> None:
    for key in keys:
        if key not in obj:
            report.error(f"{path}.{key}", "required field is missing")


def check_nonempty(report: Report, value: Any, path: str) -> None:
    if not is_nonempty_string(value):
        report.error(path, "must be a non-empty string")


def check_string_list(
    report: Report,
    value: Any,
    path: str,
    *,
    allow_empty: bool = True,
) -> list[str]:
    items = require_list(report, value, path)
    if not allow_empty and not items:
        report.error(path, "must contain at least one item")
    out: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        item_path = f"{path}[{index}]"
        if not is_nonempty_string(item):
            report.error(item_path, "must be a non-empty string")
            continue
        normalized = item.strip()
        if normalized in seen:
            report.warn(item_path, "duplicate value")
        seen.add(normalized)
        out.append(normalized)
    return out


def check_source_ref(report: Report, value: Any, path: str) -> dict[str, Any]:
    source = require_dict(report, value, path)
    require_keys(report, source, ["source_id", "version", "location"], path)
    for key in ("source_id", "version", "location"):
        if key in source:
            check_nonempty(report, source[key], f"{path}.{key}")
    return source


def check_source_refs(
    report: Report,
    value: Any,
    path: str,
    *,
    allow_empty: bool = False,
) -> list[dict[str, Any]]:
    refs = require_list(report, value, path)
    if not allow_empty and not refs:
        report.error(path, "must contain at least one exact source reference")
    return [check_source_ref(report, ref, f"{path}[{index}]") for index, ref in enumerate(refs)]


def check_human_approval(report: Report, value: Any, path: str, *, required: bool) -> None:
    if value is None:
        if required:
            report.error(path, "final human decision is required")
        return
    approval = require_dict(report, value, path)
    require_keys(report, approval, ["person_or_role", "decision_date", "scope"], path)
    for key in ("person_or_role", "decision_date", "scope"):
        if key in approval:
            check_nonempty(report, approval[key], f"{path}.{key}")


def unique_id_map(
    report: Report,
    items: list[Any],
    id_key: str,
    path: str,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(items):
        item_path = f"{path}[{index}]"
        item = require_dict(report, raw, item_path)
        value = item.get(id_key)
        if not is_nonempty_string(value):
            report.error(f"{item_path}.{id_key}", "must be a non-empty identifier")
            continue
        identifier = value.strip()
        if identifier in result:
            report.error(f"{item_path}.{id_key}", f"duplicate identifier {identifier!r}")
        else:
            result[identifier] = item
    return result


def validate_run(report: Report, package: dict[str, Any]) -> dict[str, Any]:
    run = require_dict(report, package.get("run"), "run")
    require_keys(report, run, ["task_id", "mode", "cutoff_date", "sources"], "run")
    for key in ("task_id", "cutoff_date"):
        if key in run:
            check_nonempty(report, run[key], f"run.{key}")
    mode = run.get("mode")
    if mode not in RUN_MODES:
        report.error("run.mode", f"must be one of {sorted(RUN_MODES)}")
    sources = check_source_refs(report, run.get("sources"), "run.sources")
    source_ids = {ref.get("source_id") for ref in sources}

    if mode == "DELTA_AFTER_077":
        check_nonempty(report, run.get("base_package_version"), "run.base_package_version")
        delta_refs = check_source_refs(report, run.get("delta_sources"), "run.delta_sources")
        delta_ids = {ref.get("source_id") for ref in delta_refs}
        if not delta_ids.intersection({"ART-289", "ART-290", "ART-291", "ART-292"}):
            report.warn(
                "run.delta_sources",
                "delta-after-077 has no ART-289–292 reference; explain the changed facts",
            )
    elif mode == "PRIMARY" and source_ids.intersection({"ART-289", "ART-290", "ART-291", "ART-292"}):
        report.warn(
            "run.mode",
            "PRIMARY includes post-077 sources; verify whether DELTA_AFTER_077 is the correct mode",
        )
    return run


def validate_art281(report: Report, art: Any) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    obj = require_dict(report, art, "artifacts.ART-281")
    require_keys(report, obj, ["version", "reviewed_scope", "candidates"], "artifacts.ART-281")
    check_nonempty(report, obj.get("version"), "artifacts.ART-281.version")
    check_nonempty(report, obj.get("reviewed_scope"), "artifacts.ART-281.reviewed_scope")
    candidates = require_list(report, obj.get("candidates"), "artifacts.ART-281.candidates")
    candidate_map = unique_id_map(report, candidates, "candidate_id", "artifacts.ART-281.candidates")
    required = [
        "summary",
        "candidate_type",
        "source_refs",
        "future_user_or_scenario",
        "task_specific_part",
        "potentially_transferable_part",
        "transfer_basis",
        "epistemic_status",
        "dependencies",
        "confidentiality_and_rights",
        "disposition",
        "disposition_reason",
    ]
    dispositions = {
        "knowledge_card",
        "template",
        "route_candidate",
        "calibration",
        "case_only",
        "archive_only",
        "reject",
    }
    for index, candidate in enumerate(candidates):
        path = f"artifacts.ART-281.candidates[{index}]"
        if not isinstance(candidate, dict):
            continue
        require_keys(report, candidate, required, path)
        check_source_refs(report, candidate.get("source_refs"), f"{path}.source_refs")
        if candidate.get("epistemic_status") not in EPISTEMIC_STATUSES:
            report.error(f"{path}.epistemic_status", "invalid epistemic status")
        if candidate.get("disposition") not in dispositions:
            report.error(f"{path}.disposition", "invalid disposition")
        for key in (
            "summary",
            "future_user_or_scenario",
            "task_specific_part",
            "potentially_transferable_part",
            "transfer_basis",
            "confidentiality_and_rights",
            "disposition_reason",
        ):
            if key in candidate:
                check_nonempty(report, candidate[key], f"{path}.{key}")
    return obj, candidate_map


def validate_art282(
    report: Report,
    art: Any,
    candidate_map: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    obj = require_dict(report, art, "artifacts.ART-282")
    require_keys(report, obj, ["version", "knowledge_units"], "artifacts.ART-282")
    check_nonempty(report, obj.get("version"), "artifacts.ART-282.version")
    units = require_list(report, obj.get("knowledge_units"), "artifacts.ART-282.knowledge_units")
    unit_map = unique_id_map(report, units, "knowledge_id", "artifacts.ART-282.knowledge_units")
    required = [
        "candidate_id",
        "version",
        "title",
        "knowledge_type",
        "statement",
        "epistemic_status",
        "source_refs",
        "source_context",
        "applicability",
        "inapplicability",
        "counterexamples",
        "verify_in_new_context",
        "generalization_level",
        "independent_case_count",
        "causal_ambiguity",
        "confidence",
        "confidentiality_and_rights",
        "allowed_audience",
        "owner",
        "review_trigger",
        "status",
    ]
    for index, unit in enumerate(units):
        path = f"artifacts.ART-282.knowledge_units[{index}]"
        if not isinstance(unit, dict):
            continue
        require_keys(report, unit, required, path)
        candidate_id = unit.get("candidate_id")
        if candidate_id not in candidate_map:
            report.error(f"{path}.candidate_id", "does not exist in ART-281")
        elif candidate_map[candidate_id].get("disposition") not in {"knowledge_card", "case_only"}:
            report.error(
                f"{path}.candidate_id",
                "ART-281 disposition does not permit an ART-282 card",
            )
        check_source_refs(report, unit.get("source_refs"), f"{path}.source_refs")
        for key in ("applicability", "inapplicability", "verify_in_new_context", "allowed_audience"):
            check_string_list(report, unit.get(key), f"{path}.{key}", allow_empty=False)
        check_string_list(report, unit.get("counterexamples"), f"{path}.counterexamples")
        if unit.get("epistemic_status") not in EPISTEMIC_STATUSES:
            report.error(f"{path}.epistemic_status", "invalid epistemic status")
        if unit.get("generalization_level") not in GENERALIZATION_LEVELS:
            report.error(f"{path}.generalization_level", "invalid generalization level")
        count = unit.get("independent_case_count")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            report.error(f"{path}.independent_case_count", "must be a non-negative integer")
        statement = str(unit.get("statement", "")).lower()
        if count == 1 and any(term in statement for term in ("лучшая практика", "best practice", "всегда ")):
            report.error(
                f"{path}.statement",
                "one case is stated as a universal or best practice",
            )
        if unit.get("generalization_level") == "pattern_candidate" and isinstance(count, int) and count < 2:
            report.warn(
                f"{path}.generalization_level",
                "pattern candidate is based on fewer than two independent cases",
            )
        status = unit.get("status")
        check_human_approval(
            report,
            unit.get("human_approval"),
            f"{path}.human_approval",
            required=status in APPROVED_ITEM_STATUSES,
        )
    return obj, unit_map


def validate_art283(
    report: Report,
    art: Any,
    candidate_map: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    obj = require_dict(report, art, "artifacts.ART-283")
    require_keys(report, obj, ["version", "reviewed_scope", "items"], "artifacts.ART-283")
    check_nonempty(report, obj.get("version"), "artifacts.ART-283.version")
    check_nonempty(report, obj.get("reviewed_scope"), "artifacts.ART-283.reviewed_scope")
    items = require_list(report, obj.get("items"), "artifacts.ART-283.items")
    item_map = unique_id_map(report, items, "item_id", "artifacts.ART-283.items")
    if not items and not is_nonempty_string(obj.get("absence_reason")):
        report.error("artifacts.ART-283.absence_reason", "required when no reusable template exists")
    for index, item in enumerate(items):
        path = f"artifacts.ART-283.items[{index}]"
        if not isinstance(item, dict):
            continue
        require_keys(
            report,
            item,
            [
                "candidate_id",
                "purpose",
                "source_refs",
                "removed_project_specifics",
                "parameters",
                "non_removable_constraints",
                "usage_instructions",
                "minimum_prerequisites",
                "misuse_warning",
                "confidentiality_and_rights",
                "status",
            ],
            path,
        )
        candidate_id = item.get("candidate_id")
        if candidate_id not in candidate_map:
            report.error(f"{path}.candidate_id", "does not exist in ART-281")
        elif candidate_map[candidate_id].get("disposition") != "template":
            report.error(f"{path}.candidate_id", "ART-281 disposition is not template")
        check_source_refs(report, item.get("source_refs"), f"{path}.source_refs")
        if not require_list(report, item.get("parameters"), f"{path}.parameters"):
            report.warn(f"{path}.parameters", "no parameters; verify this is not a copied project document")
        check_string_list(report, item.get("non_removable_constraints"), f"{path}.non_removable_constraints", allow_empty=False)
        check_human_approval(
            report,
            item.get("human_approval"),
            f"{path}.human_approval",
            required=item.get("status") in APPROVED_ITEM_STATUSES,
        )
    return obj, item_map


def validate_art284(
    report: Report,
    art: Any,
    candidate_map: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    obj = require_dict(report, art, "artifacts.ART-284")
    require_keys(report, obj, ["version", "status", "route_candidates"], "artifacts.ART-284")
    check_nonempty(report, obj.get("version"), "artifacts.ART-284.version")
    routes = require_list(report, obj.get("route_candidates"), "artifacts.ART-284.route_candidates")
    route_map = unique_id_map(report, routes, "route_candidate_id", "artifacts.ART-284.route_candidates")
    if not routes and not is_nonempty_string(obj.get("absence_reason")):
        report.error("artifacts.ART-284.absence_reason", "required when no route candidate exists")
    if obj.get("status") == "no_candidate" and routes:
        report.error("artifacts.ART-284.status", "no_candidate conflicts with non-empty route_candidates")
    for index, route in enumerate(routes):
        path = f"artifacts.ART-284.route_candidates[{index}]"
        if not isinstance(route, dict):
            continue
        candidate_id = route.get("candidate_id")
        if candidate_id not in candidate_map:
            report.error(f"{path}.candidate_id", "does not exist in ART-281")
        elif candidate_map[candidate_id].get("disposition") != "route_candidate":
            report.error(f"{path}.candidate_id", "ART-281 disposition is not route_candidate")
        if route.get("automatic_execution_prohibited") is not True:
            report.error(f"{path}.automatic_execution_prohibited", "must be true")
        source_cases = require_list(report, route.get("source_cases"), f"{path}.source_cases")
        if not source_cases:
            report.error(f"{path}.source_cases", "must contain at least one actual case")
        if route.get("maturity") == "supported_by_multiple_cases" and len(source_cases) < 2:
            report.error(f"{path}.maturity", "multiple-case maturity needs at least two cases")
    return obj, route_map


def validate_art285(report: Report, art: Any, mode: Any) -> dict[str, Any]:
    obj = require_dict(report, art, "artifacts.ART-285")
    require_keys(
        report,
        obj,
        ["version", "status", "source_estimate_refs", "records", "comparability_limits"],
        "artifacts.ART-285",
    )
    check_nonempty(report, obj.get("version"), "artifacts.ART-285.version")
    estimate_refs = check_source_refs(
        report,
        obj.get("source_estimate_refs"),
        "artifacts.ART-285.source_estimate_refs",
    )
    estimate_ids = {ref.get("source_id") for ref in estimate_refs}
    for required_id in ("ART-249", "ART-251"):
        if required_id not in estimate_ids:
            report.error(
                "artifacts.ART-285.source_estimate_refs",
                f"missing immutable source {required_id}",
            )
    status = obj.get("status")
    if status not in {"awaiting_fact", "partial", "closed"}:
        report.error("artifacts.ART-285.status", "invalid calibration status")
    fact_ref = obj.get("fact_ref")
    if status == "awaiting_fact":
        if fact_ref is not None:
            report.warn("artifacts.ART-285.fact_ref", "fact is present while status is awaiting_fact")
        check_nonempty(report, obj.get("next_trigger"), "artifacts.ART-285.next_trigger")
    else:
        checked = check_source_ref(report, fact_ref, "artifacts.ART-285.fact_ref")
        if mode == "DELTA_AFTER_077" and checked.get("source_id") != "ART-291":
            report.warn(
                "artifacts.ART-285.fact_ref.source_id",
                "post-077 calibration should normally use ART-291 as canonical fact",
            )
    check_string_list(report, obj.get("comparability_limits"), "artifacts.ART-285.comparability_limits")
    return obj


def validate_art286(
    report: Report,
    art: Any,
    artifacts: dict[str, Any],
    unit_map: dict[str, dict[str, Any]],
    template_map: dict[str, dict[str, Any]],
    candidate_map: dict[str, dict[str, Any]],
    run: dict[str, Any],
) -> dict[str, Any]:
    obj = require_dict(report, art, "artifacts.ART-286")
    require_keys(
        report,
        obj,
        [
            "version",
            "status",
            "artifact_versions",
            "approved_knowledge_ids",
            "approved_template_ids",
            "route_status",
            "calibration_status",
            "negative_results_and_warnings",
            "excluded_items",
            "access_rules",
            "review_triggers",
            "reuse_instruction",
        ],
        "artifacts.ART-286",
    )
    check_nonempty(report, obj.get("version"), "artifacts.ART-286.version")
    status = obj.get("status")
    if status not in {
        "draft",
        "blocked",
        "needs_revision",
        "internal_case_only",
        "approved_with_conditions",
        "approved",
        "obsolete",
    }:
        report.error("artifacts.ART-286.status", "invalid package status")
    check_human_approval(
        report,
        obj.get("human_approval"),
        "artifacts.ART-286.human_approval",
        required=status in FINAL_PACKAGE_STATUSES,
    )
    versions = require_dict(report, obj.get("artifact_versions"), "artifacts.ART-286.artifact_versions")
    for artifact_id in ("ART-281", "ART-282", "ART-283", "ART-284", "ART-285"):
        expected = artifacts.get(artifact_id, {}).get("version") if isinstance(artifacts.get(artifact_id), dict) else None
        actual = versions.get(artifact_id)
        if actual != expected:
            report.error(
                f"artifacts.ART-286.artifact_versions.{artifact_id}",
                f"must equal current artifact version {expected!r}",
            )

    approved_knowledge = check_string_list(
        report,
        obj.get("approved_knowledge_ids"),
        "artifacts.ART-286.approved_knowledge_ids",
    )
    for knowledge_id in approved_knowledge:
        unit = unit_map.get(knowledge_id)
        if unit is None:
            report.error(
                "artifacts.ART-286.approved_knowledge_ids",
                f"unknown ART-282 id {knowledge_id!r}",
            )
        elif unit.get("status") not in APPROVED_ITEM_STATUSES:
            report.error(
                "artifacts.ART-286.approved_knowledge_ids",
                f"{knowledge_id!r} is not human-approved",
            )

    approved_templates = check_string_list(
        report,
        obj.get("approved_template_ids"),
        "artifacts.ART-286.approved_template_ids",
    )
    for template_id in approved_templates:
        item = template_map.get(template_id)
        if item is None:
            report.error(
                "artifacts.ART-286.approved_template_ids",
                f"unknown ART-283 id {template_id!r}",
            )
        elif item.get("status") not in APPROVED_ITEM_STATUSES:
            report.error(
                "artifacts.ART-286.approved_template_ids",
                f"{template_id!r} is not human-approved",
            )

    if obj.get("calibration_status") != artifacts.get("ART-285", {}).get("status"):
        report.error(
            "artifacts.ART-286.calibration_status",
            "must match ART-285 status",
        )
    check_nonempty(report, obj.get("access_rules"), "artifacts.ART-286.access_rules")
    check_string_list(report, obj.get("review_triggers"), "artifacts.ART-286.review_triggers", allow_empty=False)
    reuse_instruction = obj.get("reuse_instruction")
    check_nonempty(report, reuse_instruction, "artifacts.ART-286.reuse_instruction")
    if is_nonempty_string(reuse_instruction):
        lower = reuse_instruction.lower()
        if "контекст" not in lower and "context" not in lower:
            report.warn(
                "artifacts.ART-286.reuse_instruction",
                "instruction should explicitly require checking the new context",
            )

    warnings = check_string_list(
        report,
        obj.get("negative_results_and_warnings"),
        "artifacts.ART-286.negative_results_and_warnings",
    )
    assessment = obj.get("negative_results_assessment")
    negative_candidates = {
        candidate_id: candidate
        for candidate_id, candidate in candidate_map.items()
        if candidate.get("candidate_type") == "negative_result"
        or candidate.get("epistemic_status") == "negative_result"
    }
    if negative_candidates and not warnings:
        report.error(
            "artifacts.ART-286.negative_results_and_warnings",
            "negative-result candidates exist but the final package has no warning",
        )
    if not negative_candidates and not warnings and assessment != "none_found_after_review":
        report.error(
            "artifacts.ART-286.negative_results_assessment",
            "state none_found_after_review or include the reviewed negative results",
        )

    if run.get("mode") == "DELTA_AFTER_077":
        base = run.get("base_package_version")
        if obj.get("replaces_package_version") != base:
            report.error(
                "artifacts.ART-286.replaces_package_version",
                "must equal run.base_package_version in delta mode",
            )
        check_string_list(report, obj.get("changed_items"), "artifacts.ART-286.changed_items", allow_empty=False)
    return obj


def validate_package(package: Any) -> Report:
    report = Report()
    root = require_dict(report, package, "$" )
    require_keys(report, root, ["schema_version", "atom_id", "run", "artifacts"], "$")
    if root.get("schema_version") != "0.1":
        report.error("schema_version", "must equal '0.1'")
    if root.get("atom_id") != "075":
        report.error("atom_id", "must equal '075'")

    run = validate_run(report, root)
    artifacts = require_dict(report, root.get("artifacts"), "artifacts")
    for artifact_id in ("ART-281", "ART-282", "ART-283", "ART-284", "ART-285", "ART-286"):
        if artifact_id not in artifacts:
            report.error(f"artifacts.{artifact_id}", "required artifact is missing")

    _, candidate_map = validate_art281(report, artifacts.get("ART-281"))
    _, unit_map = validate_art282(report, artifacts.get("ART-282"), candidate_map)
    _, template_map = validate_art283(report, artifacts.get("ART-283"), candidate_map)
    validate_art284(report, artifacts.get("ART-284"), candidate_map)
    validate_art285(report, artifacts.get("ART-285"), run.get("mode"))
    validate_art286(
        report,
        artifacts.get("ART-286"),
        artifacts,
        unit_map,
        template_map,
        candidate_map,
        run,
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an АТОМ-075 JSON package")
    parser.add_argument("package", type=Path, help="Path to atom075 package JSON")
    parser.add_argument("--json", action="store_true", help="Print the validation report as JSON")
    args = parser.parse_args()

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read package: {exc}", file=sys.stderr)
        return 2

    report = validate_package(data)
    if args.json:
        print(
            json.dumps(
                {
                    "valid": not report.errors,
                    "errors": report.errors,
                    "warnings": report.warnings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for message in report.errors:
            print(f"ERROR: {message}")
        for message in report.warnings:
            print(f"WARNING: {message}")
        print(
            f"RESULT: {'VALID' if not report.errors else 'INVALID'}; "
            f"errors={len(report.errors)}; warnings={len(report.warnings)}"
        )
    return 0 if not report.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
