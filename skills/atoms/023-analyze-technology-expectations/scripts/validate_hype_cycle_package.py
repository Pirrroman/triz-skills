#!/usr/bin/env python3
"""Validate the structural contract of an ATOM-023 machine-readable package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_PROFILES = {
    "standalone",
    "pb001_disrupt",
    "pb002_quarterly_trends",
}

ALLOWED_SCOPES = {"single", "comparison"}

ALLOWED_STATUSES = {
    "not_applicable",
    "blocked_inputs",
    "blocked_access",
    "scope_change_required",
    "partial",
    "pending_human_approval",
    "complete",
}

CANONICAL_PHASES = {
    "innovation_trigger",
    "peak_of_inflated_expectations",
    "trough_of_disillusionment",
    "slope_of_enlightenment",
    "plateau_of_productivity",
}

REFUSAL_OUTCOMES = {
    "mixed_dynamics",
    "insufficient_data",
    "no_defensible_phase",
}

ALLOWED_CONFIDENCE = {"high", "medium", "low", "not_assessable"}

SIGNAL_FIELDS = (
    "expectations_attention_signals",
    "technical_evidence_signals",
    "adoption_signals",
    "proven_value_signals",
    "market_ecosystem_signals",
)

STOP_FLAGS = (
    "unit_and_context_fixed",
    "phase_rubric_precommitted",
    "time_window_covered_or_limitation_explicit",
    "expectations_attention_covered",
    "adoption_or_proven_value_covered_or_gap_explicit",
    "source_traceability_complete",
    "normalization_documented",
    "contradictory_evidence_checked",
    "actor_and_application_differences_checked",
    "alternative_trajectories_checked",
    "residual_uncertainty_routed",
    "next_review_defined",
    "applicable_human_gates_passed",
)

SEARCH_STOP_FLAGS = (
    "agreed_channels_covered_or_access_gap_documented",
    "targeted_expansion_iteration_completed",
    "diminishing_returns_or_sufficiency_reached",
    "search_gaps_documented",
)


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def require_mapping(self, value: Any, path: str) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            self.error(path, "expected object")
            return None
        return value

    def require_list(self, value: Any, path: str) -> list[Any] | None:
        if not isinstance(value, list):
            self.error(path, "expected array")
            return None
        return value

    def require_nonempty(self, obj: dict[str, Any], key: str, path: str) -> Any:
        value = obj.get(key)
        if value is None or value == "" or value == [] or value == {}:
            self.error(f"{path}.{key}", "required and must be non-empty")
        return value

    def require_bool_true(self, obj: dict[str, Any], key: str, path: str) -> None:
        value = obj.get(key)
        if value is not True:
            self.error(f"{path}.{key}", "must be true for status=complete")


def validate_art_001(v: Validator, value: Any, strict: bool) -> None:
    art = v.require_mapping(value, "$.art_001")
    if art is None:
        return

    required = (
        "artifact_id",
        "version",
        "target_atom",
        "question",
        "dependent_decision",
        "technology_or_approach",
        "application_scenario",
        "observer_groups",
        "as_of_date",
        "time_window",
        "expected_output",
        "sufficiency_criterion",
    )
    if strict:
        for key in required:
            v.require_nonempty(art, key, "$.art_001")

    if art.get("target_atom") not in {"023", 23}:
        v.error("$.art_001.target_atom", "must target atom 023")

    observer_groups = art.get("observer_groups")
    if observer_groups is not None and (
        not isinstance(observer_groups, list) or not observer_groups
    ):
        v.error("$.art_001.observer_groups", "must be a non-empty array")


def validate_signal(v: Validator, signal: Any, path: str) -> None:
    item = v.require_mapping(signal, path)
    if item is None:
        return
    for key in (
        "signal_id",
        "date_or_period",
        "observation",
        "interpretation",
        "source_refs",
    ):
        v.require_nonempty(item, key, path)
    refs = item.get("source_refs")
    if refs is not None and (not isinstance(refs, list) or not refs):
        v.error(f"{path}.source_refs", "must be a non-empty array")
    if item.get("observation") == item.get("interpretation"):
        v.warn(path, "observation and interpretation are identical; verify separation")


def validate_assessment(v: Validator, value: Any, index: int, strict: bool) -> None:
    path = f"$.art_011.assessments[{index}]"
    assessment = v.require_mapping(value, path)
    if assessment is None:
        return

    required = (
        "assessment_id",
        "technology_or_approach",
        "application_scenario",
        "observer_group",
        "as_of_date",
        "time_window",
        "phase_outcome",
        "trajectory_direction",
        "confidence",
        "classification_rationale",
        "alternative_trajectory_or_explanation",
        "limitations",
        "next_review_date",
    )
    if strict:
        for key in required:
            v.require_nonempty(assessment, key, path)

    outcome = assessment.get("phase_outcome")
    if outcome not in CANONICAL_PHASES | REFUSAL_OUTCOMES:
        v.error(
            f"{path}.phase_outcome",
            "must be a canonical phase or an allowed refusal outcome",
        )

    confidence = assessment.get("confidence")
    if confidence not in ALLOWED_CONFIDENCE:
        v.error(f"{path}.confidence", "invalid confidence value")

    signal_lists: dict[str, list[Any]] = {}
    for field in SIGNAL_FIELDS:
        raw = assessment.get(field, [])
        items = v.require_list(raw, f"{path}.{field}")
        if items is None:
            continue
        signal_lists[field] = items
        for signal_index, signal in enumerate(items):
            validate_signal(v, signal, f"{path}.{field}[{signal_index}]")

    if outcome in CANONICAL_PHASES and strict:
        if confidence == "not_assessable":
            v.error(f"{path}.confidence", "canonical phase cannot be not_assessable")
        if not signal_lists.get("expectations_attention_signals"):
            v.error(
                f"{path}.expectations_attention_signals",
                "canonical phase requires temporal expectations/attention evidence",
            )
        if not (
            signal_lists.get("adoption_signals")
            or signal_lists.get("proven_value_signals")
        ):
            v.error(
                path,
                "canonical phase requires adoption or proven-value evidence",
            )
        v.require_nonempty(assessment, "contradictory_evidence", path)
        v.require_nonempty(assessment, "evidence_that_would_change_result", path)

    if outcome in REFUSAL_OUTCOMES:
        v.require_nonempty(assessment, "data_gaps", path)
        if outcome == "mixed_dynamics":
            v.require_nonempty(assessment, "actor_group_differences", path)
        if outcome == "insufficient_data" and confidence in {"high", "medium"}:
            v.warn(
                f"{path}.confidence",
                "insufficient_data normally uses low or not_assessable confidence",
            )


def validate_art_011(v: Validator, value: Any, strict: bool) -> list[dict[str, Any]]:
    art = v.require_mapping(value, "$.art_011")
    if art is None:
        return []
    if art.get("schema_version") != "0.2":
        v.error("$.art_011.schema_version", "must equal 0.2")
    assessments = v.require_list(art.get("assessments"), "$.art_011.assessments")
    if assessments is None:
        return []
    if strict and not assessments:
        v.error("$.art_011.assessments", "must contain at least one assessment")
    for index, assessment in enumerate(assessments):
        validate_assessment(v, assessment, index, strict)
    return [item for item in assessments if isinstance(item, dict)]


def validate_art_012(v: Validator, value: Any, strict: bool) -> None:
    art = v.require_mapping(value, "$.art_012")
    if art is None:
        return
    if art.get("schema_version") != "0.2":
        v.error("$.art_012.schema_version", "must equal 0.2")
    if strict:
        for key in (
            "purpose_and_decision",
            "scope",
            "heuristic_and_precommitted_rules",
            "art_011_ref",
            "signal_plan",
            "timeline_and_turning_points",
            "assessment_summary",
            "alternative_explanations",
            "practical_implications",
            "limitations_and_open_questions",
            "sources_and_search_log_refs",
            "human_gates",
            "next_review_date_and_triggers",
            "handoff",
        ):
            v.require_nonempty(art, key, "$.art_012")


def validate_external_search(v: Validator, root: dict[str, Any], strict: bool) -> None:
    performed = root.get("external_search_performed")
    if not isinstance(performed, bool):
        v.error("$.external_search_performed", "must be boolean")
        return

    art_004 = root.get("art_004", [])
    art_005 = root.get("art_005", [])
    sources = v.require_list(art_004, "$.art_004")
    searches = v.require_list(art_005, "$.art_005")
    if sources is None or searches is None:
        return

    if performed and strict:
        if not sources:
            v.error("$.art_004", "required when external_search_performed=true")
        if not searches:
            v.error("$.art_005", "required when external_search_performed=true")
    if not performed and (sources or searches):
        v.warn(
            "$",
            "ART-004/005 are populated although external_search_performed=false",
        )

    source_ids: set[str] = set()
    for index, raw_source in enumerate(sources):
        path = f"$.art_004[{index}]"
        source = v.require_mapping(raw_source, path)
        if source is None:
            continue
        source_id = v.require_nonempty(source, "source_id", path)
        for key in (
            "url_or_persistent_id",
            "source_class",
            "evidence_role",
            "provenance_group",
            "fitness_for_claim",
            "limitations",
        ):
            v.require_nonempty(source, key, path)
        if isinstance(source_id, str):
            if source_id in source_ids:
                v.error(f"{path}.source_id", "duplicate source_id")
            source_ids.add(source_id)

    for index, raw_search in enumerate(searches):
        path = f"$.art_005[{index}]"
        search = v.require_mapping(raw_search, path)
        if search is None:
            continue
        for key in (
            "date",
            "source_or_database",
            "query",
            "selection_rule",
            "iteration_result_or_stop_reason",
        ):
            v.require_nonempty(search, key, path)


def validate_human_gates(
    v: Validator,
    value: Any,
    assessments: list[dict[str, Any]],
    strict: bool,
) -> None:
    gates = v.require_mapping(value, "$.human_gates")
    if gates is None:
        return

    scope = v.require_mapping(gates.get("scope_approval"), "$.human_gates.scope_approval")
    if scope is not None:
        status = scope.get("status")
        if status not in {"approved", "provided_by_user", "pending"}:
            v.error("$.human_gates.scope_approval.status", "invalid status")
        v.require_nonempty(scope, "provenance", "$.human_gates.scope_approval")
        if strict and status not in {"approved", "provided_by_user"}:
            v.error(
                "$.human_gates.scope_approval.status",
                "scope must be approved for status=complete",
            )

    classification = v.require_mapping(
        gates.get("classification_approval"),
        "$.human_gates.classification_approval",
    )
    disputed = any(item.get("classification_disputed") is True for item in assessments)
    if classification is not None:
        status = classification.get("status")
        if status not in {"approved", "not_required", "pending"}:
            v.error("$.human_gates.classification_approval.status", "invalid status")
        v.require_nonempty(
            classification,
            "reason",
            "$.human_gates.classification_approval",
        )
        if strict and disputed and status != "approved":
            v.error(
                "$.human_gates.classification_approval.status",
                "disputed classification requires human approval",
            )


def validate_stop_rule(v: Validator, value: Any, external_search: bool) -> None:
    stop = v.require_mapping(value, "$.stop_rule")
    if stop is None:
        return
    for flag in STOP_FLAGS:
        v.require_bool_true(stop, flag, "$.stop_rule")
    if external_search:
        for flag in SEARCH_STOP_FLAGS:
            v.require_bool_true(stop, flag, "$.stop_rule")


def validate_incomplete_status(v: Validator, root: dict[str, Any]) -> None:
    for key in ("completed_work", "blocking_issues", "impact_on_conclusion", "next_action"):
        v.require_nonempty(root, key, "$")


def validate_package(root: Any) -> Validator:
    v = Validator()
    package = v.require_mapping(root, "$")
    if package is None:
        return v

    if package.get("atom") not in {"023", 23}:
        v.error("$.atom", "must equal 023")
    if package.get("atom_version") != "0.4":
        v.error("$.atom_version", "must equal 0.4")
    if package.get("standard_version") != "1.14":
        v.error("$.standard_version", "must equal 1.14")
    if package.get("execution_profile") not in ALLOWED_PROFILES:
        v.error("$.execution_profile", "invalid execution profile")
    if package.get("analysis_scope") not in ALLOWED_SCOPES:
        v.error("$.analysis_scope", "must be single or comparison")

    status = package.get("status")
    if status not in ALLOWED_STATUSES:
        v.error("$.status", "invalid status")
        status = None

    strict = status == "complete"
    package_like = status in {"partial", "pending_human_approval", "complete"}

    if package_like:
        validate_art_001(v, package.get("art_001"), strict)
        assessments = validate_art_011(v, package.get("art_011"), strict)
        validate_art_012(v, package.get("art_012"), strict)
        validate_external_search(v, package, strict)
        validate_human_gates(v, package.get("human_gates"), assessments, strict)
    else:
        assessments = []
        if status is not None:
            validate_incomplete_status(v, package)

    if strict:
        external_search = package.get("external_search_performed") is True
        validate_stop_rule(v, package.get("stop_rule"), external_search)
        handoff = v.require_list(package.get("handoff"), "$.handoff")
        if handoff is not None and not handoff:
            v.error("$.handoff", "must contain at least one addressed handoff")

    return v


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate an ATOM-023 Hype Cycle analysis package"
    )
    parser.add_argument("package", type=Path, help="Path to package JSON")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        with args.package.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 2

    result = validate_package(data)
    if result.errors:
        print(f"INVALID: {len(result.errors)} error(s)", file=sys.stderr)
        for item in result.errors:
            print(f"- {item}", file=sys.stderr)
    else:
        print("VALID")

    if result.warnings:
        print(f"WARNINGS: {len(result.warnings)}", file=sys.stderr)
        for item in result.warnings:
            print(f"- {item}", file=sys.stderr)

    return 1 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
