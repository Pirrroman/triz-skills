#!/usr/bin/env python3
"""Validate the structural contract of an ATOM-024 benchmark package."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


ALLOWED_PROFILES = {
    "standalone",
    "pb001_disrupt",
    "pb002_quarterly_trends",
    "pb003_innovation_potential",
}

ALLOWED_STATUSES = {
    "blocked_inputs",
    "blocked_access",
    "scope_change_required",
    "not_applicable",
    "partial",
    "pending_human_approval",
    "complete",
}

ALLOWED_ANALYSIS_LEVELS = {
    "organization",
    "product",
    "service",
    "process",
    "function",
}

ALLOWED_COMPARATOR_TYPES = {
    "focus",
    "direct_competitor",
    "substitute",
    "boundary_case",
}

ALLOWED_DIRECTIONS = {"higher", "lower", "target", "descriptive"}
ALLOWED_VALUE_STATUSES = {
    "available",
    "missing",
    "not_disclosed",
    "not_found",
    "not_applicable",
}
ALLOWED_VALUE_TYPES = {"observed", "estimated"}
ALLOWED_COMPARABILITY = {"high", "medium", "low", "incomparable", "not_assessed"}
ALLOWED_CONFIDENCE = {"high", "medium", "low", "not_assessable"}
ALLOWED_PRACTICE_EVIDENCE = {
    "hypothesis_only",
    "observed_practice",
    "association_only",
}

QUALITY_FLAGS = (
    "question_and_decision_fixed",
    "unit_and_scope_fixed",
    "boundary_checked",
    "comparator_set_precommitted",
    "metric_passports_precommitted",
    "focus_baseline_comparable_or_limit_explicit",
    "observations_traceable",
    "raw_and_normalized_separated",
    "missing_never_treated_as_zero",
    "comparability_assessed",
    "gaps_reproducible",
    "weights_precommitted_or_not_used",
    "sensitivity_done_or_not_applicable",
    "causality_separated",
    "transferability_limits_explicit",
    "search_stop_rule_met_or_not_applicable",
    "residual_questions_routed",
    "human_gates_passed",
)

HUMAN_GATE_FLAGS = (
    "scope_approved",
    "comparator_set_approved_before_interpretation",
    "critical_metrics_approved",
    "weights_precommitted_or_not_used",
    "disputed_comparability_resolved_or_disclosed",
    "practice_interpretation_approved_or_left_as_hypothesis",
    "final_package_approved",
)


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def mapping(self, value: Any, path: str) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            self.error(path, "expected object")
            return None
        return value

    def array(self, value: Any, path: str) -> list[Any] | None:
        if not isinstance(value, list):
            self.error(path, "expected array")
            return None
        return value

    def require_keys(self, obj: dict[str, Any], keys: tuple[str, ...], path: str) -> None:
        for key in keys:
            if key not in obj:
                self.error(f"{path}.{key}", "required key is missing")

    def require_nonempty(self, obj: dict[str, Any], key: str, path: str) -> Any:
        value = obj.get(key)
        if value is None or value == "" or value == [] or value == {}:
            self.error(f"{path}.{key}", "required and must be non-empty")
        return value


def validate_art_001(v: Validator, value: Any, strict: bool) -> None:
    art = v.mapping(value, "$.art_001")
    if art is None:
        return

    required = (
        "artifact_id",
        "version",
        "target_atom",
        "question",
        "dependent_decision",
        "expected_output",
        "sufficiency_criterion",
        "focus_object",
        "analysis_level",
        "as_of_date",
        "period_or_time_window",
        "geography",
        "segment_scope",
        "allowed_sources",
        "access_constraints",
        "human_decision_owner",
    )
    if strict:
        for key in required:
            v.require_nonempty(art, key, "$.art_001")

    if art.get("target_atom") not in {"024", 24}:
        v.error("$.art_001.target_atom", "must target atom 024")
    level = art.get("analysis_level")
    if level is not None and level not in ALLOWED_ANALYSIS_LEVELS:
        v.error("$.art_001.analysis_level", "invalid analysis level")


def validate_comparators(
    v: Validator, value: Any, strict: bool
) -> tuple[dict[str, dict[str, Any]], str | None, set[str]]:
    items = v.array(value, "$.comparators")
    if items is None:
        return {}, None, set()
    if strict and len(items) < 2:
        v.error("$.comparators", "complete package needs focus plus at least one competitor")

    by_id: dict[str, dict[str, Any]] = {}
    focus_ids: list[str] = []
    direct_ids: set[str] = set()
    required = (
        "object_id",
        "name",
        "object_role",
        "comparator_type",
        "analysis_level",
        "inclusion_basis",
        "approved_before_interpretation",
    )

    for index, raw in enumerate(items):
        path = f"$.comparators[{index}]"
        item = v.mapping(raw, path)
        if item is None:
            continue
        v.require_keys(item, required, path)
        object_id = item.get("object_id")
        if not isinstance(object_id, str) or not object_id:
            v.error(f"{path}.object_id", "must be a non-empty string")
            continue
        if object_id in by_id:
            v.error(f"{path}.object_id", "duplicate object_id")
        by_id[object_id] = item

        role = item.get("object_role")
        comparator_type = item.get("comparator_type")
        if role not in {"focus", "competitor"}:
            v.error(f"{path}.object_role", "must be focus or competitor")
        if comparator_type not in ALLOWED_COMPARATOR_TYPES:
            v.error(f"{path}.comparator_type", "invalid comparator type")
        if role == "focus":
            focus_ids.append(object_id)
            if comparator_type != "focus":
                v.error(f"{path}.comparator_type", "focus object must use comparator_type=focus")
        elif comparator_type == "focus":
            v.error(f"{path}.comparator_type", "competitor cannot use comparator_type=focus")
        elif comparator_type == "direct_competitor":
            direct_ids.add(object_id)

        level = item.get("analysis_level")
        if level not in ALLOWED_ANALYSIS_LEVELS:
            v.error(f"{path}.analysis_level", "invalid analysis level")
        basis = item.get("inclusion_basis")
        if not isinstance(basis, list) or not basis:
            v.error(f"{path}.inclusion_basis", "must be a non-empty array")
        if item.get("approved_before_interpretation") is not True and strict:
            v.error(
                f"{path}.approved_before_interpretation",
                "must be true for status=complete",
            )

    if len(focus_ids) != 1:
        v.error("$.comparators", "must contain exactly one focus object")
    if strict and not direct_ids:
        v.error("$.comparators", "complete package needs at least one direct competitor")
    return by_id, focus_ids[0] if len(focus_ids) == 1 else None, direct_ids


def validate_metrics(
    v: Validator, value: Any, strict: bool
) -> tuple[dict[str, dict[str, Any]], set[str]]:
    items = v.array(value, "$.metric_passports")
    if items is None:
        return {}, set()
    if strict and not items:
        v.error("$.metric_passports", "complete package needs at least one metric passport")

    by_id: dict[str, dict[str, Any]] = {}
    score_ids: set[str] = set()
    required = (
        "metric_id",
        "name",
        "exact_definition",
        "formula",
        "unit",
        "preference_direction",
        "period_or_date",
        "geography",
        "segment_scope",
        "allowed_normalization",
        "comparability_rule",
        "decision_use",
        "critical",
        "include_in_summary_score",
        "weight",
    )

    for index, raw in enumerate(items):
        path = f"$.metric_passports[{index}]"
        item = v.mapping(raw, path)
        if item is None:
            continue
        v.require_keys(item, required, path)
        metric_id = item.get("metric_id")
        if not isinstance(metric_id, str) or not metric_id:
            v.error(f"{path}.metric_id", "must be a non-empty string")
            continue
        if metric_id in by_id:
            v.error(f"{path}.metric_id", "duplicate metric_id")
        by_id[metric_id] = item

        if item.get("preference_direction") not in ALLOWED_DIRECTIONS:
            v.error(f"{path}.preference_direction", "invalid preference direction")
        if not isinstance(item.get("critical"), bool):
            v.error(f"{path}.critical", "must be boolean")
        include = item.get("include_in_summary_score")
        if not isinstance(include, bool):
            v.error(f"{path}.include_in_summary_score", "must be boolean")
        elif include:
            score_ids.add(metric_id)
            weight = item.get("weight")
            if not isinstance(weight, (int, float)) or isinstance(weight, bool) or weight < 0:
                v.error(f"{path}.weight", "scored metric needs a non-negative numeric weight")
        elif item.get("weight") is not None:
            v.warn(f"{path}.weight", "weight is ignored because metric is not in summary score")
    return by_id, score_ids


def validate_observation(v: Validator, raw: Any, path: str) -> dict[str, Any] | None:
    item = v.mapping(raw, path)
    if item is None:
        return None
    required = (
        "observation_id",
        "object_id",
        "object_role",
        "metric_id",
        "metric_name",
        "metric_definition",
        "preference_direction",
        "value_status",
        "raw_value",
        "raw_unit",
        "period_or_date",
        "geography",
        "segment_scope",
        "source_refs",
        "value_type",
        "estimation_method",
        "normalized_value",
        "normalized_unit",
        "normalization_method",
        "comparability",
        "limitation_reason",
        "gap_vs_focus_or_reference",
        "gap_formula",
        "confidence",
        "comment",
    )
    v.require_keys(item, required, path)

    status = item.get("value_status")
    if status not in ALLOWED_VALUE_STATUSES:
        v.error(f"{path}.value_status", "invalid value status")
    if status == "available":
        if item.get("raw_value") is None:
            v.error(f"{path}.raw_value", "available value cannot be null")
        refs = item.get("source_refs")
        if not isinstance(refs, list) or not refs:
            v.error(f"{path}.source_refs", "available value needs source references")
    elif item.get("raw_value") is not None:
        v.error(f"{path}.raw_value", "unavailable value must use null, never zero or an imputation")

    value_type = item.get("value_type")
    if value_type not in ALLOWED_VALUE_TYPES:
        v.error(f"{path}.value_type", "invalid value type")
    if value_type == "estimated" and not item.get("estimation_method"):
        v.error(f"{path}.estimation_method", "estimated value needs a transparent method")

    direction = item.get("preference_direction")
    if direction not in ALLOWED_DIRECTIONS:
        v.error(f"{path}.preference_direction", "invalid preference direction")
    comparability = item.get("comparability")
    if comparability not in ALLOWED_COMPARABILITY:
        v.error(f"{path}.comparability", "invalid comparability")
    if comparability == "incomparable" and item.get("gap_vs_focus_or_reference") is not None:
        v.error(f"{path}.gap_vs_focus_or_reference", "incomparable observation cannot have a numeric gap")
    if comparability in {"low", "incomparable"} and not item.get("limitation_reason"):
        v.error(f"{path}.limitation_reason", "low/incomparable observation needs a reason")
    if item.get("confidence") not in ALLOWED_CONFIDENCE:
        v.error(f"{path}.confidence", "invalid confidence")
    return item


def validate_art_013(
    v: Validator, value: Any, strict: bool
) -> tuple[list[dict[str, Any]], str | None]:
    art = v.mapping(value, "$.art_013")
    if art is None:
        return [], None
    if art.get("schema_version") != "0.1":
        v.error("$.art_013.schema_version", "must equal 0.1")
    comparison_id = art.get("comparison_id")
    if strict and not comparison_id:
        v.error("$.art_013.comparison_id", "required for status=complete")
    observations = v.array(art.get("observations"), "$.art_013.observations")
    if observations is None:
        return [], comparison_id
    if strict and len(observations) < 2:
        v.error("$.art_013.observations", "complete package needs at least two observations")

    valid: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(observations):
        path = f"$.art_013.observations[{index}]"
        item = validate_observation(v, raw, path)
        if item is None:
            continue
        observation_id = item.get("observation_id")
        if not isinstance(observation_id, str) or not observation_id:
            v.error(f"{path}.observation_id", "must be a non-empty string")
        elif observation_id in seen_ids:
            v.error(f"{path}.observation_id", "duplicate observation_id")
        else:
            seen_ids.add(observation_id)
        valid.append(item)
    return valid, comparison_id


def validate_practice_hypotheses(v: Validator, value: Any) -> None:
    items = v.array(value, "$.art_014.practice_hypotheses")
    if items is None:
        return
    for index, raw in enumerate(items):
        path = f"$.art_014.practice_hypotheses[{index}]"
        item = v.mapping(raw, path)
        if item is None:
            continue
        for key in (
            "hypothesis",
            "evidence_status",
            "supporting_observation_refs",
            "alternative_explanations",
            "transferability_conditions",
            "next_check",
        ):
            v.require_nonempty(item, key, path)
        if item.get("evidence_status") not in ALLOWED_PRACTICE_EVIDENCE:
            v.error(f"{path}.evidence_status", "must not claim proven causality")


def validate_art_014(v: Validator, value: Any, strict: bool) -> dict[str, Any] | None:
    art = v.mapping(value, "$.art_014")
    if art is None:
        return None
    if art.get("schema_version") != "0.1":
        v.error("$.art_014.schema_version", "must equal 0.1")

    required = (
        "purpose_and_decision",
        "focus_object",
        "scope",
        "comparator_set_rationale",
        "measurement_passport_summary",
        "art_013_ref",
        "key_gaps_and_relative_strengths",
        "incomparable_or_missing_data",
        "temporal_dynamics_if_available",
        "practice_hypotheses",
        "summary_score_used",
        "summary_score_method",
        "summary_score_sensitivity",
        "limitations",
        "sources_and_search_log_refs",
        "questions_for_follow_up",
        "recommended_update_date",
        "handoff",
    )
    if strict:
        v.require_keys(art, required, "$.art_014")
        for key in (
            "purpose_and_decision",
            "focus_object",
            "scope",
            "comparator_set_rationale",
            "measurement_passport_summary",
            "art_013_ref",
            "recommended_update_date",
        ):
            v.require_nonempty(art, key, "$.art_014")

    for key in (
        "key_gaps_and_relative_strengths",
        "incomparable_or_missing_data",
        "temporal_dynamics_if_available",
        "practice_hypotheses",
        "summary_score_sensitivity",
        "limitations",
        "sources_and_search_log_refs",
        "questions_for_follow_up",
        "handoff",
    ):
        if key in art and not isinstance(art.get(key), list):
            v.error(f"$.art_014.{key}", "must be an array")

    validate_practice_hypotheses(v, art.get("practice_hypotheses", []))
    used = art.get("summary_score_used")
    if not isinstance(used, bool):
        v.error("$.art_014.summary_score_used", "must be boolean")
    elif used:
        if not art.get("summary_score_method"):
            v.error("$.art_014.summary_score_method", "required when summary score is used")
        if not art.get("summary_score_sensitivity"):
            v.error("$.art_014.summary_score_sensitivity", "required when summary score is used")
    return art


def validate_source_artifacts(v: Validator, data: dict[str, Any], strict: bool) -> None:
    performed = data.get("external_search_performed")
    if not isinstance(performed, bool):
        v.error("$.external_search_performed", "must be boolean")
        return
    if not performed:
        return

    art_004 = v.mapping(data.get("art_004"), "$.art_004")
    art_005 = v.mapping(data.get("art_005"), "$.art_005")
    if art_004 is not None:
        sources = v.array(art_004.get("sources"), "$.art_004.sources")
        if strict and sources is not None and not sources:
            v.error("$.art_004.sources", "external search needs at least one source")
    if art_005 is not None:
        iterations = v.array(art_005.get("search_iterations"), "$.art_005.search_iterations")
        if strict and iterations is not None and not iterations:
            v.error("$.art_005.search_iterations", "external search needs at least one iteration")


def validate_flags(
    v: Validator,
    value: Any,
    path: str,
    flags: tuple[str, ...],
    strict: bool,
) -> None:
    obj = v.mapping(value, path)
    if obj is None:
        return
    for flag in flags:
        if flag not in obj:
            v.error(f"{path}.{flag}", "required key is missing")
        elif not isinstance(obj.get(flag), bool):
            v.error(f"{path}.{flag}", "must be boolean")
        elif strict and obj.get(flag) is not True:
            v.error(f"{path}.{flag}", "must be true for status=complete")


def cross_validate(
    v: Validator,
    comparators: dict[str, dict[str, Any]],
    focus_id: str | None,
    direct_ids: set[str],
    metrics: dict[str, dict[str, Any]],
    score_ids: set[str],
    observations: list[dict[str, Any]],
    comparison_id: str | None,
    art_014: dict[str, Any] | None,
    strict: bool,
) -> None:
    by_metric_object: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for index, observation in enumerate(observations):
        path = f"$.art_013.observations[{index}]"
        object_id = observation.get("object_id")
        metric_id = observation.get("metric_id")
        if object_id not in comparators:
            v.error(f"{path}.object_id", "does not reference comparators[]")
        else:
            expected_role = comparators[object_id].get("object_role")
            if observation.get("object_role") != expected_role:
                v.error(f"{path}.object_role", "does not match comparator object_role")
        if metric_id not in metrics:
            v.error(f"{path}.metric_id", "does not reference metric_passports[]")
        else:
            passport = metrics[metric_id]
            if observation.get("metric_definition") != passport.get("exact_definition"):
                v.warn(f"{path}.metric_definition", "differs from metric passport")
            if observation.get("preference_direction") != passport.get("preference_direction"):
                v.error(f"{path}.preference_direction", "does not match metric passport")
        if isinstance(metric_id, str) and isinstance(object_id, str):
            if object_id in by_metric_object[metric_id]:
                v.warn(path, "duplicate object x metric row; verify comparison granularity")
            by_metric_object[metric_id][object_id] = observation

    comparable_pair_found = False
    critical_without_pair: list[str] = []
    for metric_id, passport in metrics.items():
        rows = by_metric_object.get(metric_id, {})
        focus = rows.get(focus_id) if focus_id else None
        pair_for_metric = False
        if focus and focus.get("value_status") == "available":
            for direct_id in direct_ids:
                competitor = rows.get(direct_id)
                if not competitor or competitor.get("value_status") != "available":
                    continue
                if competitor.get("comparability") in {"high", "medium"}:
                    comparable_pair_found = True
                    pair_for_metric = True
                    break
        if passport.get("critical") is True and not pair_for_metric:
            critical_without_pair.append(metric_id)

    if strict and not comparable_pair_found:
        v.error("$.art_013.observations", "complete package needs at least one comparable focus/direct-competitor pair")
    for metric_id in critical_without_pair:
        v.warn(
            f"$.metric_passports[{metric_id}]",
            "critical metric has no high/medium comparable focus/direct-competitor pair; disclose the gap",
        )

    if art_014 is not None:
        if comparison_id and art_014.get("art_013_ref") != comparison_id:
            v.error("$.art_014.art_013_ref", "must reference art_013.comparison_id")
        score_used = art_014.get("summary_score_used") is True
        if score_used and not score_ids:
            v.error("$.metric_passports", "summary score used but no metric is included")
        if score_ids:
            weight_sum = 0.0
            for metric_id in score_ids:
                weight = metrics[metric_id].get("weight")
                if isinstance(weight, (int, float)) and not isinstance(weight, bool):
                    weight_sum += float(weight)
            if not math.isclose(weight_sum, 1.0, rel_tol=0.0, abs_tol=1e-6):
                v.error("$.metric_passports", f"summary-score weights must sum to 1.0; got {weight_sum}")
        if not score_used and score_ids:
            v.warn("$.metric_passports", "metrics carry summary-score weights but art_014.summary_score_used is false")


def validate_package(data: Any, force_strict: bool) -> Validator:
    v = Validator()
    root = v.mapping(data, "$")
    if root is None:
        return v

    if root.get("atom_id") not in {"024", 24}:
        v.error("$.atom_id", "must equal 024")
    if root.get("atom_version") != "0.2":
        v.error("$.atom_version", "must equal 0.2")
    if root.get("profile") not in ALLOWED_PROFILES:
        v.error("$.profile", "invalid execution profile")
    status = root.get("status")
    if status not in ALLOWED_STATUSES:
        v.error("$.status", "invalid status")
    strict = force_strict or status == "complete"

    if strict:
        for key in (
            "art_001",
            "comparators",
            "metric_passports",
            "art_013",
            "art_014",
            "quality_control",
            "human_gates",
            "external_search_performed",
        ):
            if key not in root:
                v.error(f"$.{key}", "required for strict validation")

    validate_art_001(v, root.get("art_001"), strict)
    comparators, focus_id, direct_ids = validate_comparators(v, root.get("comparators"), strict)
    metrics, score_ids = validate_metrics(v, root.get("metric_passports"), strict)
    observations, comparison_id = validate_art_013(v, root.get("art_013"), strict)
    art_014 = validate_art_014(v, root.get("art_014"), strict)
    validate_source_artifacts(v, root, strict)
    validate_flags(v, root.get("quality_control"), "$.quality_control", QUALITY_FLAGS, strict)
    validate_flags(v, root.get("human_gates"), "$.human_gates", HUMAN_GATE_FLAGS, strict)

    gates = root.get("human_gates")
    if isinstance(gates, dict) and "decisions" in gates and not isinstance(gates.get("decisions"), list):
        v.error("$.human_gates.decisions", "must be an array")

    cross_validate(
        v,
        comparators,
        focus_id,
        direct_ids,
        metrics,
        score_ids,
        observations,
        comparison_id,
        art_014,
        strict,
    )

    if root.get("profile") == "pb003_innovation_potential" and status == "complete":
        if focus_id is None:
            v.error("$.comparators", "PB-003 profile requires an explicit focus baseline")

    if status == "pending_human_approval" and isinstance(gates, dict):
        if all(gates.get(flag) is True for flag in HUMAN_GATE_FLAGS):
            v.warn("$.status", "all human gates are true; verify whether status can advance")
    return v


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to package JSON")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Require a complete package even when status is not complete",
    )
    args = parser.parse_args()

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2

    result = validate_package(data, args.strict)
    for warning in result.warnings:
        print(f"WARNING: {warning}")
    for error in result.errors:
        print(f"ERROR: {error}")

    if result.errors:
        print(f"FAIL: {len(result.errors)} error(s), {len(result.warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(result.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
