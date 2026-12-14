#!/usr/bin/env python3
"""Validate a machine-readable ATOM-045 Su-Field package."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


PACKAGE_STATUSES = {
    "draft_pending_human_validation",
    "validated_for_handoff",
    "blocked_input",
    "blocked_evidence",
    "not_applicable",
}
EXECUTION_CONTEXTS = {"system_project", "ad_hoc", "from_ariz", "resume", "audit"}
MODEL_ROLES = {"initial", "alternative", "intermediate", "target"}
PRESENCE = {"present", "missing", "unknown"}
EVIDENCE_STATUSES = {"confirmed", "hypothesis", "needs_check"}
COMPLETENESS = {"full", "incomplete", "linked_set"}
INTERACTION_CHARACTERS = {
    "useful_sufficient",
    "useful_insufficient",
    "useful_excessive",
    "harmful",
    "uncontrollable_or_unstable",
    "absent",
    "ambiguous",
}
HUMAN_MODEL_STATUSES = {"unreviewed", "confirmed", "corrected", "rejected"}
TRANSFORMATION_CLASSES = {
    "add_missing_element",
    "modify_substance_1",
    "modify_substance_2",
    "modify_or_replace_field",
    "add_intermediary_or_substance",
    "add_additional_field",
    "split_link_or_restructure_local_models",
    "attenuate_shield_redirect_or_compensate_harm",
    "strengthen_or_control_useful_action",
    "use_existing_resource",
    "other_explicit",
}
PHYSICAL_CHECK_STATUSES = {"unverified", "needs_check", "supported", "refuted"}
IDEA_STATUSES = {
    "raw_candidate",
    "normalized",
    "needs_clarification",
    "explicit_conflict",
    "routed_to_next_generator",
    "routed_to_058",
}
HUMAN_VALIDATION_STATUSES = {"pending", "completed", "not_required"}
DISCLAIMER_FRAGMENTS = (
    "не доказывают физическую осуществимость",
    "не доказывает физическую осуществимость",
)
SUSPICIOUS_FIELD_PHRASES = (
    "поле влияния",
    "поле цены",
    "поле стоимости",
    "социальное поле",
    "организационное поле",
)


def present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def require_fields(obj: Any, fields: list[str], path: str, errors: list[str]) -> None:
    if not isinstance(obj, dict):
        errors.append(f"{path}: expected object")
        return
    for field in fields:
        if field not in obj:
            errors.append(f"{path}.{field}: missing field")


def require_nonempty(obj: dict[str, Any], fields: list[str], path: str, errors: list[str]) -> None:
    for field in fields:
        if field in obj and not present(obj[field]):
            errors.append(f"{path}.{field}: must not be empty")


def validate_substance_slot(slot: Any, path: str, errors: list[str], warnings: list[str]) -> None:
    require_fields(slot, ["presence", "object_name", "model_role", "source_refs", "evidence_status"], path, errors)
    if not isinstance(slot, dict):
        return
    presence = slot.get("presence")
    if presence not in PRESENCE:
        errors.append(f"{path}.presence: unsupported value {presence!r}")
    if slot.get("evidence_status") not in EVIDENCE_STATUSES:
        errors.append(f"{path}.evidence_status: unsupported value")
    if presence == "present":
        require_nonempty(slot, ["object_name", "model_role", "source_refs"], path, errors)
    elif present(slot.get("object_name")) and slot.get("evidence_status") == "confirmed":
        warnings.append(f"{path}: non-present slot has a confirmed object; check presence")


def validate_field_slot(slot: Any, path: str, errors: list[str], warnings: list[str]) -> None:
    require_fields(
        slot,
        [
            "presence",
            "physical_interaction",
            "direction",
            "ontology_ref",
            "source_refs",
            "evidence_status",
            "non_metaphorical_check",
        ],
        path,
        errors,
    )
    if not isinstance(slot, dict):
        return
    presence = slot.get("presence")
    if presence not in PRESENCE:
        errors.append(f"{path}.presence: unsupported value {presence!r}")
    if slot.get("evidence_status") not in EVIDENCE_STATUSES:
        errors.append(f"{path}.evidence_status: unsupported value")
    if presence == "present":
        require_nonempty(
            slot,
            ["physical_interaction", "direction", "ontology_ref", "source_refs"],
            path,
            errors,
        )
        if slot.get("non_metaphorical_check") is not True:
            errors.append(f"{path}.non_metaphorical_check: present field requires true")
        interaction = str(slot.get("physical_interaction", "")).lower()
        if any(phrase in interaction for phrase in SUSPICIOUS_FIELD_PHRASES):
            warnings.append(f"{path}.physical_interaction: looks metaphorical; verify physical substrate")
    elif slot.get("non_metaphorical_check") is True:
        warnings.append(f"{path}.non_metaphorical_check: true while field is not present")


def validate(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot read valid JSON: {exc}"], warnings

    require_fields(
        data,
        [
            "package_version",
            "atom",
            "execution_context",
            "status",
            "source_task",
            "focus",
            "reference_versions",
            "models",
            "transformations",
            "ideas",
            "human_validation",
            "handoff",
            "disclaimer",
        ],
        "$",
        errors,
    )
    if errors:
        return errors, warnings

    if str(data.get("atom")) != "045":
        errors.append("$.atom: must be '045'")
    if data.get("execution_context") not in EXECUTION_CONTEXTS:
        errors.append("$.execution_context: unsupported value")
    if data.get("status") not in PACKAGE_STATUSES:
        errors.append("$.status: unsupported value")
    disclaimer = str(data.get("disclaimer", "")).lower()
    if not any(fragment in disclaimer for fragment in DISCLAIMER_FRAGMENTS):
        errors.append("$.disclaimer: must state that the result does not prove physical feasibility")

    focus = data.get("focus")
    require_fields(
        focus,
        ["technical_system", "useful_function", "undesired_effect", "boundary"],
        "$.focus",
        errors,
    )
    if isinstance(focus, dict) and data.get("status") not in {"blocked_input", "not_applicable"}:
        require_nonempty(
            focus,
            ["technical_system", "useful_function", "undesired_effect", "boundary"],
            "$.focus",
            errors,
        )
    if data.get("status") == "not_applicable":
        if not isinstance(focus, dict) or not present(focus.get("not_applicable_reason")):
            errors.append("$.focus.not_applicable_reason: required for not_applicable")

    refs = data.get("reference_versions")
    require_fields(
        refs,
        ["notation_version", "transformation_library_id", "transformation_library_version"],
        "$.reference_versions",
        errors,
    )
    if isinstance(refs, dict) and data.get("status") not in {"blocked_input", "not_applicable"}:
        require_nonempty(
            refs,
            ["notation_version", "transformation_library_id", "transformation_library_version"],
            "$.reference_versions",
            errors,
        )

    models = data.get("models")
    if not isinstance(models, list):
        errors.append("$.models: expected array")
        models = []
    if data.get("status") not in {"blocked_input", "blocked_evidence", "not_applicable"} and not models:
        errors.append("$.models: at least one model is required")

    model_ids: set[str] = set()
    models_by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(models):
        item_path = f"$.models[{index}]"
        require_fields(
            item,
            [
                "id",
                "version",
                "model_role",
                "source_refs",
                "focus_function",
                "undesired_effect",
                "boundary",
                "local_level",
                "substance_1",
                "substance_2",
                "field",
                "additional_elements",
                "completeness",
                "interaction_character",
                "defect_description",
                "defect_basis_refs",
                "constraints_refs",
                "ikr_refs",
                "linked_model_refs",
                "previous_model_refs",
                "transformation_refs",
                "alternative_mapping_refs",
                "human_status",
                "human_reason",
            ],
            item_path,
            errors,
        )
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", ""))
        if not item_id:
            errors.append(f"{item_path}.id: must not be empty")
        elif item_id in model_ids:
            errors.append(f"{item_path}.id: duplicate {item_id!r}")
        else:
            model_ids.add(item_id)
            models_by_id[item_id] = item
        if item.get("model_role") not in MODEL_ROLES:
            errors.append(f"{item_path}.model_role: unsupported value")
        if item.get("completeness") not in COMPLETENESS:
            errors.append(f"{item_path}.completeness: unsupported value")
        if item.get("interaction_character") not in INTERACTION_CHARACTERS:
            errors.append(f"{item_path}.interaction_character: unsupported value")
        if item.get("human_status") not in HUMAN_MODEL_STATUSES:
            errors.append(f"{item_path}.human_status: unsupported value")
        require_nonempty(
            item,
            ["source_refs", "focus_function", "boundary", "local_level", "defect_description"],
            item_path,
            errors,
        )
        validate_substance_slot(item.get("substance_1"), f"{item_path}.substance_1", errors, warnings)
        validate_substance_slot(item.get("substance_2"), f"{item_path}.substance_2", errors, warnings)
        validate_field_slot(item.get("field"), f"{item_path}.field", errors, warnings)

        slots = [item.get("substance_1"), item.get("substance_2"), item.get("field")]
        presences = [slot.get("presence") for slot in slots if isinstance(slot, dict)]
        if item.get("completeness") == "full" and any(value != "present" for value in presences):
            errors.append(f"{item_path}.completeness: full model requires all three slots present")
        if item.get("completeness") == "incomplete" and presences and all(value == "present" for value in presences):
            warnings.append(f"{item_path}.completeness: incomplete but all slots are present")
        if item.get("completeness") == "linked_set" and not present(item.get("linked_model_refs")):
            errors.append(f"{item_path}.linked_model_refs: linked_set requires linked models")
        if item.get("model_role") == "target" and not present(item.get("previous_model_refs")):
            warnings.append(f"{item_path}.previous_model_refs: target model should reference its source")

    transformations = data.get("transformations")
    if not isinstance(transformations, list):
        errors.append("$.transformations: expected array")
        transformations = []
    transformation_ids: set[str] = set()
    transformation_idea_refs: list[tuple[str, str]] = []
    for index, item in enumerate(transformations):
        item_path = f"$.transformations[{index}]"
        require_fields(
            item,
            [
                "id",
                "version",
                "source_model_id",
                "diagnosis",
                "diagnosis_basis_refs",
                "library_id",
                "library_version",
                "transformation_id",
                "transformation_class",
                "changed_elements",
                "resource",
                "target_model_id",
                "expected_effect_change",
                "new_interactions_and_risks",
                "constraint_conflicts",
                "idea_refs",
                "requires_canonical_standard",
                "route_047",
                "requires_systematic_resource_search",
                "route_049",
                "physical_check_status",
                "human_status",
            ],
            item_path,
            errors,
        )
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", ""))
        if not item_id:
            errors.append(f"{item_path}.id: must not be empty")
        elif item_id in transformation_ids:
            errors.append(f"{item_path}.id: duplicate {item_id!r}")
        else:
            transformation_ids.add(item_id)
        source_id = str(item.get("source_model_id", ""))
        target_id = str(item.get("target_model_id", ""))
        if source_id not in model_ids:
            errors.append(f"{item_path}.source_model_id: unknown model {source_id!r}")
        if target_id not in model_ids:
            errors.append(f"{item_path}.target_model_id: unknown model {target_id!r}")
        if source_id and source_id == target_id:
            errors.append(f"{item_path}: source and target models must differ")
        transformation_class = item.get("transformation_class")
        if transformation_class not in TRANSFORMATION_CLASSES:
            errors.append(f"{item_path}.transformation_class: unsupported value")
        if transformation_class == "other_explicit" and item.get("local_extension_pending_review") is not True:
            errors.append(f"{item_path}.local_extension_pending_review: required for other_explicit")
        require_nonempty(
            item,
            [
                "diagnosis",
                "diagnosis_basis_refs",
                "library_id",
                "library_version",
                "transformation_id",
                "changed_elements",
                "expected_effect_change",
            ],
            item_path,
            errors,
        )
        if isinstance(refs, dict):
            if present(item.get("library_id")) and item.get("library_id") != refs.get("transformation_library_id"):
                errors.append(f"{item_path}.library_id: differs from package reference")
            if present(item.get("library_version")) and item.get("library_version") != refs.get("transformation_library_version"):
                errors.append(f"{item_path}.library_version: differs from package reference")
        resource = item.get("resource")
        require_fields(resource, ["description", "status", "source_refs"], f"{item_path}.resource", errors)
        if isinstance(resource, dict) and resource.get("status") not in EVIDENCE_STATUSES:
            errors.append(f"{item_path}.resource.status: unsupported value")
        if item.get("physical_check_status") not in PHYSICAL_CHECK_STATUSES:
            errors.append(f"{item_path}.physical_check_status: unsupported value")
        if item.get("human_status") not in HUMAN_MODEL_STATUSES:
            errors.append(f"{item_path}.human_status: unsupported value")
        if item.get("requires_canonical_standard") is True and not present(item.get("route_047")):
            errors.append(f"{item_path}.route_047: required when canonical standard is needed")
        if item.get("requires_systematic_resource_search") is True and not present(item.get("route_049")):
            errors.append(f"{item_path}.route_049: required when systematic resource search is needed")
        idea_refs = item.get("idea_refs")
        if not isinstance(idea_refs, list):
            errors.append(f"{item_path}.idea_refs: expected array")
        else:
            transformation_idea_refs.extend((item_path, str(ref)) for ref in idea_refs)
        target_model = models_by_id.get(target_id)
        if target_model and target_model.get("model_role") not in {"target", "intermediate"}:
            warnings.append(f"{item_path}.target_model_id: target model role is not target/intermediate")

    ideas = data.get("ideas")
    if not isinstance(ideas, list):
        errors.append("$.ideas: expected array")
        ideas = []
    idea_ids: set[str] = set()
    for index, item in enumerate(ideas):
        item_path = f"$.ideas[{index}]"
        require_fields(
            item,
            [
                "id",
                "version",
                "origin_atom",
                "session_or_source",
                "source_material_refs",
                "exact_original_wording",
                "normalized_wording",
                "idea_type",
                "problem_or_job_or_desired_result",
                "proposed_mechanism",
                "assumption_refs",
                "constraint_refs",
                "explicit_conflict",
                "relations",
                "cluster",
                "trace_ref",
                "unknowns",
                "provenance",
                "status",
            ],
            item_path,
            errors,
        )
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", ""))
        if not item_id:
            errors.append(f"{item_path}.id: must not be empty")
        elif item_id in idea_ids:
            errors.append(f"{item_path}.id: duplicate {item_id!r}")
        else:
            idea_ids.add(item_id)
        if str(item.get("origin_atom")) != "045":
            errors.append(f"{item_path}.origin_atom: must be '045'")
        if item.get("status") not in IDEA_STATUSES:
            errors.append(f"{item_path}.status: unsupported value")
        require_nonempty(
            item,
            [
                "session_or_source",
                "source_material_refs",
                "normalized_wording",
                "idea_type",
                "problem_or_job_or_desired_result",
                "proposed_mechanism",
                "trace_ref",
            ],
            item_path,
            errors,
        )
        if str(item.get("trace_ref", "")) not in transformation_ids:
            errors.append(f"{item_path}.trace_ref: must reference a transformation")
        for forbidden_key in ("score", "rank", "quality_score", "priority_score"):
            if forbidden_key in item:
                errors.append(f"{item_path}.{forbidden_key}: ranking is not allowed in ATOM-045")

    for item_path, idea_ref in transformation_idea_refs:
        if idea_ref not in idea_ids:
            errors.append(f"{item_path}.idea_refs: unknown idea {idea_ref!r}")

    human = data.get("human_validation")
    require_fields(
        human,
        ["status", "decisions", "unresolved_physical_questions"],
        "$.human_validation",
        errors,
    )
    if isinstance(human, dict) and human.get("status") not in HUMAN_VALIDATION_STATUSES:
        errors.append("$.human_validation.status: unsupported value")
    if data.get("status") == "validated_for_handoff":
        if not isinstance(human, dict) or human.get("status") != "completed":
            errors.append("$.human_validation.status: validated package requires completed")
        confirmed_initial = any(
            item.get("model_role") in {"initial", "alternative"}
            and item.get("human_status") in {"confirmed", "corrected"}
            for item in models
            if isinstance(item, dict)
        )
        if not confirmed_initial:
            errors.append("$.models: validated package requires a human-confirmed initial mapping")
        if transformations and not any(
            item.get("human_status") in {"confirmed", "corrected"}
            for item in transformations
            if isinstance(item, dict)
        ):
            errors.append("$.transformations: validated package requires a human-confirmed branch")

    handoff = data.get("handoff")
    require_fields(handoff, ["routes", "return_to_ariz_branch"], "$.handoff", errors)
    routes: list[Any] = []
    if isinstance(handoff, dict):
        routes = handoff.get("routes", [])
        if not isinstance(routes, list):
            errors.append("$.handoff.routes: expected array")
            routes = []
    if data.get("execution_context") == "from_ariz":
        if not isinstance(handoff, dict) or not present(handoff.get("return_to_ariz_branch")):
            errors.append("$.handoff.return_to_ariz_branch: required for from_ariz")
    if data.get("status") == "not_applicable" and not routes:
        errors.append("$.handoff.routes: not_applicable package requires a route")

    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: validate_su_field_package.py path/to/su-field-package.json", file=sys.stderr)
        return 2

    errors, warnings = validate(Path(sys.argv[1]))
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"INVALID: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"VALID: 0 error(s), {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
