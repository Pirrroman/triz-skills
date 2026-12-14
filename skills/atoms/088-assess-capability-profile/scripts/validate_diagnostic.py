#!/usr/bin/env python3
"""Validate the core invariants of an ATOM-088 diagnostic JSON package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


TOP_LEVEL = ("art_296", "art_297", "art_298", "art_299", "art_300")
VALID_MODES = {"DEFINE_RUBRIC", "UPDATE", "FINALIZE"}
VALID_DEVELOPMENT = {"U", 0, 1, 2, 3, 4, "0", "1", "2", "3", "4"}
VALID_EVIDENCE = {"E0", "E1", "E2", "E3"}
VALID_RELEVANCE = {"low", "medium", "high"}


def nonempty(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def validate(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    for key in TOP_LEVEL:
        if not isinstance(data.get(key), dict):
            errors.append(f"{key}: missing object")
    if errors:
        return errors, warnings

    spec = data["art_296"]
    for field in (
        "assessment_id",
        "version",
        "mode",
        "object_id",
        "object_name",
        "perimeter",
        "analysis_level",
        "snapshot_date",
        "purpose",
        "criteria_model_version",
        "development_scale",
        "evidence_scale",
        "missing_rule",
        "stop_rule",
    ):
        if not nonempty(spec.get(field)):
            errors.append(f"art_296.{field}: required")
    if spec.get("mode") not in VALID_MODES:
        errors.append("art_296.mode: must be DEFINE_RUBRIC, UPDATE, or FINALIZE")
    if spec.get("development_scale") != "U/0-4":
        errors.append("art_296.development_scale: must be 'U/0-4'")
    if spec.get("evidence_scale") != "E0-E3":
        errors.append("art_296.evidence_scale: must be 'E0-E3'")
    if "not zero" not in str(spec.get("missing_rule", "")).lower():
        errors.append("art_296.missing_rule: must state that U is not zero")

    criteria = data["art_297"].get("criteria")
    if not isinstance(criteria, list) or not criteria:
        errors.append("art_297.criteria: non-empty list required")
        criteria = []
    criterion_ids: list[str] = []
    for index, criterion in enumerate(criteria):
        prefix = f"art_297.criteria[{index}]"
        if not isinstance(criterion, dict):
            errors.append(f"{prefix}: must be object")
            continue
        for field in ("criterion_id", "name", "capability_definition", "anchors", "na_rule"):
            if not nonempty(criterion.get(field)):
                errors.append(f"{prefix}.{field}: required")
        cid = str(criterion.get("criterion_id", ""))
        if cid:
            criterion_ids.append(cid)
        anchors = criterion.get("anchors", {})
        if isinstance(anchors, dict):
            for level in ("0", "1", "2", "3", "4"):
                if not nonempty(anchors.get(level)):
                    errors.append(f"{prefix}.anchors.{level}: required")
        else:
            errors.append(f"{prefix}.anchors: must be object")
    if len(criterion_ids) != len(set(criterion_ids)):
        errors.append("art_297.criteria: criterion_id values must be unique")
    criterion_set = set(criterion_ids)

    assessments = data["art_298"].get("assessments")
    if not isinstance(assessments, list) or not assessments:
        errors.append("art_298.assessments: non-empty list required")
        assessments = []
    assessment_by_id: dict[str, dict[str, Any]] = {}
    for index, assessment in enumerate(assessments):
        prefix = f"art_298.assessments[{index}]"
        if not isinstance(assessment, dict):
            errors.append(f"{prefix}: must be object")
            continue
        cid = str(assessment.get("criterion_id", ""))
        if cid not in criterion_set:
            errors.append(f"{prefix}.criterion_id: unknown criterion '{cid}'")
        if cid in assessment_by_id:
            errors.append(f"{prefix}.criterion_id: duplicate latest assessment for '{cid}'")
        assessment_by_id[cid] = assessment
        level = assessment.get("development_level")
        evidence = assessment.get("evidence_level")
        refs = assessment.get("evidence_refs", [])
        counter_refs = assessment.get("counterevidence_refs", [])
        if level not in VALID_DEVELOPMENT:
            errors.append(f"{prefix}.development_level: use U or 0-4")
        if evidence not in VALID_EVIDENCE:
            errors.append(f"{prefix}.evidence_level: use E0-E3")
        if not isinstance(refs, list) or not isinstance(counter_refs, list):
            errors.append(f"{prefix}: evidence_refs and counterevidence_refs must be lists")
            refs, counter_refs = [], []
        if len(refs) != len(set(map(str, refs))):
            errors.append(f"{prefix}.evidence_refs: duplicate references")
        if level != "U":
            if not nonempty(assessment.get("rationale")):
                errors.append(f"{prefix}.rationale: required for level 0-4")
            if evidence == "E0" or not (refs or counter_refs):
                errors.append(f"{prefix}: level 0-4 requires qualified evidence; use U when data are insufficient")
        if str(level) == "0" and evidence in {"E0", "E1"}:
            errors.append(f"{prefix}: level 0 is proven absence and cannot rely on E0/E1")

    gaps = data["art_299"].get("gaps")
    if not isinstance(gaps, list):
        errors.append("art_299.gaps: must be list")
        gaps = []
    gap_ids: set[str] = set()
    for index, gap in enumerate(gaps):
        prefix = f"art_299.gaps[{index}]"
        if not isinstance(gap, dict):
            errors.append(f"{prefix}: must be object")
            continue
        cid = str(gap.get("criterion_id", ""))
        if cid not in criterion_set:
            errors.append(f"{prefix}.criterion_id: unknown criterion '{cid}'")
        gap_ids.add(cid)
        if gap.get("decision_relevance") not in VALID_RELEVANCE:
            errors.append(f"{prefix}.decision_relevance: use low, medium, or high")
        for field in ("gap_type", "change_condition", "minimum_evidence", "stop_condition", "status"):
            if not nonempty(gap.get(field)):
                errors.append(f"{prefix}.{field}: required")

    for cid, assessment in assessment_by_id.items():
        if (
            assessment.get("development_level") == "U"
            or assessment.get("evidence_level") in {"E0", "E1"}
            or nonempty(assessment.get("conflicts"))
        ) and cid not in gap_ids:
            warnings.append(
                f"{cid}: U/E0-E1/conflict has no gap route; document non-decision-relevance or add ART-299 entry"
            )

    profile = data["art_300"].get("profile")
    if not isinstance(profile, list) or not profile:
        errors.append("art_300.profile: non-empty list required")
        profile = []
    profile_ids: set[str] = set()
    for index, row in enumerate(profile):
        prefix = f"art_300.profile[{index}]"
        if not isinstance(row, dict):
            errors.append(f"{prefix}: must be object")
            continue
        cid = str(row.get("criterion_id", ""))
        profile_ids.add(cid)
        if cid not in assessment_by_id:
            errors.append(f"{prefix}.criterion_id: no matching latest ART-298 assessment")
            continue
        assessment = assessment_by_id[cid]
        if row.get("development_level") != assessment.get("development_level"):
            errors.append(f"{prefix}.development_level: differs from ART-298")
        if row.get("evidence_level") != assessment.get("evidence_level"):
            errors.append(f"{prefix}.evidence_level: differs from ART-298")
    missing_profile = criterion_set - profile_ids
    if missing_profile:
        errors.append("art_300.profile: missing criteria " + ", ".join(sorted(missing_profile)))

    aggregation = data["art_300"].get("aggregation")
    policy = spec.get("aggregation_policy")
    if aggregation is not None:
        if not isinstance(aggregation, dict):
            errors.append("art_300.aggregation: must be null or object")
        else:
            for field in (
                "weights",
                "compensation_policy",
                "treatment_of_U_NA",
                "sensitivity_analysis",
                "human_approved",
            ):
                if not nonempty(aggregation.get(field)):
                    errors.append(f"art_300.aggregation.{field}: required")
            if aggregation.get("human_approved") is not True:
                errors.append("art_300.aggregation.human_approved: must be true")
            if not nonempty(policy):
                errors.append("art_296.aggregation_policy: required when aggregation is present")

    if spec.get("mode") in {"UPDATE", "FINALIZE"} and not nonempty(data["art_300"].get("changes")):
        warnings.append("art_300.changes: UPDATE/FINALIZE should record changes or explicitly state no change")

    return errors, warnings


def self_test() -> int:
    valid = {
        "art_296": {
            "assessment_id": "T1",
            "version": "0.1",
            "mode": "DEFINE_RUBRIC",
            "object_id": "O1",
            "object_name": "Object",
            "perimeter": "Unit",
            "analysis_level": "Business unit",
            "snapshot_date": "2026-08-22",
            "purpose": "Decision support",
            "criteria_model_version": "M1",
            "development_scale": "U/0-4",
            "evidence_scale": "E0-E3",
            "missing_rule": "U is not zero",
            "aggregation_policy": None,
            "stop_rule": "Explicit stop",
        },
        "art_297": {
            "criteria": [{
                "criterion_id": "C1",
                "name": "Capability",
                "capability_definition": "Repeatable capability",
                "anchors": {str(i): f"Level {i}" for i in range(5)},
                "na_rule": "Not applicable only by scope",
            }]
        },
        "art_298": {
            "assessments": [{
                "criterion_id": "C1",
                "development_level": "U",
                "evidence_level": "E0",
                "evidence_refs": [],
                "counterevidence_refs": [],
                "rationale": "Insufficient data",
                "conflicts": [],
            }]
        },
        "art_299": {
            "gaps": [{
                "criterion_id": "C1",
                "gap_type": "missing-evidence",
                "decision_relevance": "high",
                "change_condition": "Direct observation",
                "minimum_evidence": "One qualified observation",
                "stop_condition": "Level can be distinguished",
                "status": "open",
            }]
        },
        "art_300": {
            "profile": [{
                "criterion_id": "C1",
                "development_level": "U",
                "evidence_level": "E0",
            }],
            "changes": [],
            "aggregation": None,
        },
    }
    good_errors, _ = validate(valid)
    invalid = json.loads(json.dumps(valid))
    invalid["art_298"]["assessments"][0].update({
        "development_level": 0,
        "evidence_level": "E0",
    })
    invalid["art_300"]["profile"][0]["development_level"] = 0
    bad_errors, _ = validate(invalid)
    if good_errors or not bad_errors:
        print(json.dumps({"self_test": "failed", "valid_errors": good_errors, "invalid_errors": bad_errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"self_test": "passed", "invalid_case_errors": bad_errors}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.path is None:
        parser.error("path is required unless --self-test is used")
    try:
        data = json.loads(args.path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    if not isinstance(data, dict):
        print(json.dumps({"valid": False, "errors": ["top level must be object"], "warnings": []}, ensure_ascii=False, indent=2))
        return 1
    errors, warnings = validate(data)
    print(json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
