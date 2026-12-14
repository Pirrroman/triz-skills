#!/usr/bin/env python3
"""Validate a machine-readable ATOM-051 little-people modeling package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SOURCE_ROUTES = {
    "direct_qualified",
    "from_initial_hypothesis",
    "from_existing_idea",
    "from_042",
    "from_043",
    "from_044",
    "from_045",
    "from_046",
    "from_047",
    "from_048",
    "from_049",
    "from_050",
}

RESULT_STATUSES = {
    "candidate_complete",
    "draft_pending_human_validation",
    "blocked_needs_fact",
    "blocked_needs_human",
    "stopped_no_new_mechanisms",
}

SCENE_TYPES = {
    "current",
    "current_alternative",
    "desired",
    "alternative_desired",
    "hybrid_desired",
}

DESIRED_SCENE_TYPES = {"desired", "alternative_desired", "hybrid_desired"}
CURRENT_SCENE_TYPES = {"current", "current_alternative"}
PROVENANCE = {"AI", "human", "joint"}
REPRESENTATIONS = {"little_people", "neutral_agents"}
VALIDATION_STATUSES = {
    "draft",
    "candidate",
    "qualified",
    "qualified_with_hypotheses",
    "pending_human_validation",
    "rejected",
}
HUMAN_STATUSES = {"pending", "confirmed", "corrected", "rejected", "not_required"}
MATERIALITIES = {"critical", "material", "non_material", "unknown"}
EVIDENCE_STATUSES = {"hypothesis", "requires_check", "qualified_fact"}

FORBIDDEN_RANKING_KEYS = {
    "score",
    "scores",
    "rank",
    "ranking",
    "rating",
    "priority",
    "winner",
    "best",
    "best_idea",
    "selected_winner",
}

ANTHROPOMORPHIC = re.compile(
    r"\b(хоч(?:ет|ется|ут)|бо(?:ится|ятся)|понима(?:ет|ют)|договар(?:ивается|иваются)|"
    r"зна(?:ет|ют)|любит|ненавидит|wants?|fears?|understands?|negotiates?|knows?)\b",
    re.IGNORECASE,
)


def is_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_list(value: Any) -> bool:
    return isinstance(value, list)


def is_nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and len(value) > 0


def walk_forbidden_keys(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in FORBIDDEN_RANKING_KEYS:
                errors.append(f"{path}.{key}: ranking or winner fields are forbidden in ATOM-051")
            walk_forbidden_keys(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            walk_forbidden_keys(child, f"{path}[{index}]", errors)


def require_list_fields(
    obj: dict[str, Any], fields: tuple[str, ...], path: str, errors: list[str]
) -> None:
    for field in fields:
        if not is_list(obj.get(field)):
            errors.append(f"{path}.{field}: array is required")


def warn_anthropomorphism(value: Any, path: str, warnings: list[str]) -> None:
    texts: list[str] = []
    if isinstance(value, str):
        texts = [value]
    elif isinstance(value, list):
        texts = [item for item in value if isinstance(item, str)]
    for text in texts:
        if ANTHROPOMORPHIC.search(text):
            warnings.append(
                f"{path}: anthropomorphic intent remains; translate it into observable behavior or a condition"
            )


def validate_package(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ["root: expected a JSON object"], warnings

    if data.get("atom_id") != "051":
        errors.append("atom_id: expected '051'")
    if data.get("schema_version") != "0.2":
        errors.append("schema_version: expected '0.2'")
    if data.get("execution_context") not in {"system_project", "ad_hoc"}:
        errors.append("execution_context: expected 'system_project' or 'ad_hoc'")
    if data.get("source_route") not in SOURCE_ROUTES:
        errors.append("source_route: unsupported or missing route")
    if data.get("execution_mode") not in {"ai_led", "co_creative"}:
        errors.append("execution_mode: expected 'ai_led' or 'co_creative'")
    if data.get("representation") not in REPRESENTATIONS:
        errors.append("representation: expected 'little_people' or 'neutral_agents'")
    if data.get("result_status") not in RESULT_STATUSES:
        errors.append("result_status: unsupported or missing status")

    require_list_fields(data, ("source_refs", "constraint_refs", "routes"), "root", errors)

    problem_zone = data.get("problem_zone")
    if not isinstance(problem_zone, dict):
        errors.append("problem_zone: object is required")
    else:
        for field in (
            "system_boundary",
            "local_zone",
            "scale",
            "time_interval",
            "undesired_effect",
            "desired_result",
        ):
            if not is_nonempty_text(problem_zone.get(field)):
                errors.append(f"problem_zone.{field}: non-empty text is required")

    scenes = data.get("scenes")
    if not isinstance(scenes, list):
        errors.append("scenes: array is required")
        scenes = []

    scene_by_id: dict[str, dict[str, Any]] = {}
    current_ids: set[str] = set()
    desired_ids: set[str] = set()

    for index, scene in enumerate(scenes):
        path = f"scenes[{index}]"
        if not isinstance(scene, dict):
            errors.append(f"{path}: expected object")
            continue
        scene_id = scene.get("scene_id")
        if not is_nonempty_text(scene_id):
            errors.append(f"{path}.scene_id: non-empty text is required")
            continue
        if scene_id in scene_by_id:
            errors.append(f"{path}.scene_id: duplicate '{scene_id}'")
        scene_by_id[scene_id] = scene

        scene_type = scene.get("scene_type")
        if scene_type not in SCENE_TYPES:
            errors.append(f"{path}.scene_type: unsupported type '{scene_type}'")
        if scene_type in CURRENT_SCENE_TYPES:
            current_ids.add(scene_id)
        if scene_type in DESIRED_SCENE_TYPES:
            desired_ids.add(scene_id)

        version = scene.get("version")
        if not isinstance(version, int) or version < 1:
            errors.append(f"{path}.version: positive integer is required")
        if scene.get("provenance") not in PROVENANCE:
            errors.append(f"{path}.provenance: expected AI, human or joint")
        if scene.get("representation") not in REPRESENTATIONS:
            errors.append(f"{path}.representation: unsupported or missing representation")
        elif scene.get("representation") != data.get("representation"):
            warnings.append(f"{path}.representation: differs from package representation; explain the visible switch")
        if scene.get("validation_status") not in VALIDATION_STATUSES:
            errors.append(f"{path}.validation_status: unsupported or missing status")

        require_list_fields(
            scene,
            (
                "agent_groups",
                "zones",
                "temporal_phases",
                "states_or_transitions",
                "observed_facts",
                "hypotheses",
                "desired_behaviors",
                "unknowns",
            ),
            path,
            errors,
        )
        if not is_nonempty_list(scene.get("agent_groups")):
            errors.append(f"{path}.agent_groups: at least one mapped group is required")
        else:
            for group_index, group in enumerate(scene["agent_groups"]):
                group_path = f"{path}.agent_groups[{group_index}]"
                if not isinstance(group, dict):
                    errors.append(f"{group_path}: expected object")
                    continue
                for field in ("group_id", "maps_to", "role"):
                    if not is_nonempty_text(group.get(field)):
                        errors.append(f"{group_path}.{field}: non-empty text is required")
        if not is_nonempty_list(scene.get("zones")):
            errors.append(f"{path}.zones: at least one local zone is required")
        if not is_nonempty_list(scene.get("temporal_phases")):
            errors.append(f"{path}.temporal_phases: dynamic scene needs at least one phase")
        if not is_nonempty_list(scene.get("states_or_transitions")):
            errors.append(f"{path}.states_or_transitions: dynamic behavior is required")

        if scene_type in CURRENT_SCENE_TYPES:
            if not scene.get("observed_facts") and not scene.get("hypotheses"):
                errors.append(f"{path}: current scene needs facts or explicit hypotheses")
        if scene_type in DESIRED_SCENE_TYPES:
            if not is_nonempty_list(scene.get("desired_behaviors")):
                errors.append(f"{path}.desired_behaviors: desired scene needs behavior without a device")
            if scene.get("embedded_solution") is not False:
                errors.append(f"{path}.embedded_solution: desired scenes must explicitly set false")
            warn_anthropomorphism(scene.get("desired_behaviors"), f"{path}.desired_behaviors", warnings)

    if not current_ids:
        errors.append("scenes: at least one current scene is required")
    if not desired_ids:
        errors.append("scenes: at least one desired or alternative desired scene is required")

    for scene_id, scene in scene_by_id.items():
        parent = scene.get("parent_scene_id")
        if parent is not None and parent not in scene_by_id:
            errors.append(f"scenes.{scene_id}.parent_scene_id: unknown scene '{parent}'")

    differences = data.get("differences")
    if not isinstance(differences, list):
        errors.append("differences: array is required")
        differences = []
    difference_by_id: dict[str, dict[str, Any]] = {}

    for index, difference in enumerate(differences):
        path = f"differences[{index}]"
        if not isinstance(difference, dict):
            errors.append(f"{path}: expected object")
            continue
        difference_id = difference.get("difference_id")
        if not is_nonempty_text(difference_id):
            errors.append(f"{path}.difference_id: non-empty text is required")
            continue
        if difference_id in difference_by_id:
            errors.append(f"{path}.difference_id: duplicate '{difference_id}'")
        difference_by_id[difference_id] = difference

        current_ref = difference.get("current_scene_id")
        desired_ref = difference.get("desired_scene_id")
        if current_ref not in current_ids:
            errors.append(f"{path}.current_scene_id: must reference a current scene")
        if desired_ref not in desired_ids:
            errors.append(f"{path}.desired_scene_id: must reference a desired scene")
        if difference.get("significance") not in {"essential", "supporting", "uncertain"}:
            errors.append(f"{path}.significance: expected essential, supporting or uncertain")
        for field in ("zone", "time"):
            if not is_nonempty_text(difference.get(field)):
                errors.append(f"{path}.{field}: non-empty text is required")
        require_list_fields(difference, ("desired_actions", "required_properties", "unknowns"), path, errors)
        if not is_nonempty_list(difference.get("desired_actions")):
            errors.append(f"{path}.desired_actions: at least one observable action is required")
        if not is_nonempty_list(difference.get("required_properties")):
            errors.append(f"{path}.required_properties: at least one property or condition is required")
        warn_anthropomorphism(difference.get("desired_actions"), f"{path}.desired_actions", warnings)
        warn_anthropomorphism(difference.get("required_properties"), f"{path}.required_properties", warnings)

    translations = data.get("translations")
    if not isinstance(translations, list):
        errors.append("translations: array is required")
        translations = []
    translation_by_id: dict[str, dict[str, Any]] = {}
    translated_difference_ids: set[str] = set()
    referenced_idea_ids: set[str] = set()

    for index, translation in enumerate(translations):
        path = f"translations[{index}]"
        if not isinstance(translation, dict):
            errors.append(f"{path}: expected object")
            continue
        translation_id = translation.get("translation_id")
        if not is_nonempty_text(translation_id):
            errors.append(f"{path}.translation_id: non-empty text is required")
            continue
        if translation_id in translation_by_id:
            errors.append(f"{path}.translation_id: duplicate '{translation_id}'")
        translation_by_id[translation_id] = translation

        difference_id = translation.get("difference_id")
        if difference_id not in difference_by_id:
            errors.append(f"{path}.difference_id: unknown difference '{difference_id}'")
        else:
            translated_difference_ids.add(difference_id)
        for field in ("desired_action", "required_property", "technical_function", "place", "time"):
            if not is_nonempty_text(translation.get(field)):
                errors.append(f"{path}.{field}: non-empty text is required")
        warn_anthropomorphism(translation.get("technical_function"), f"{path}.technical_function", warnings)

        require_list_fields(
            translation,
            (
                "resource_refs",
                "contradiction_refs",
                "vepol_refs",
                "candidate_mechanisms",
                "unknowns",
                "routes",
            ),
            path,
            errors,
        )
        if translation.get("materiality") not in MATERIALITIES:
            errors.append(f"{path}.materiality: unsupported or missing materiality")
        if translation.get("human_status") not in HUMAN_STATUSES:
            errors.append(f"{path}.human_status: unsupported or missing status")
        if (
            data.get("result_status") == "candidate_complete"
            and translation.get("materiality") == "critical"
            and translation.get("human_status") not in {"confirmed", "corrected"}
        ):
            errors.append(f"{path}.human_status: critical completed translation needs human confirmation")

        mechanisms = translation.get("candidate_mechanisms")
        if isinstance(mechanisms, list):
            if not mechanisms and not translation.get("routes") and not translation.get("unknowns"):
                errors.append(f"{path}: provide a mechanism, an unknown, or a route")
            for mechanism_index, mechanism in enumerate(mechanisms):
                mechanism_path = f"{path}.candidate_mechanisms[{mechanism_index}]"
                if not isinstance(mechanism, dict):
                    errors.append(f"{mechanism_path}: expected object")
                    continue
                for field in ("mechanism_id", "description"):
                    if not is_nonempty_text(mechanism.get(field)):
                        errors.append(f"{mechanism_path}.{field}: non-empty text is required")
                require_list_fields(
                    mechanism,
                    ("physical_assumptions", "evidence_refs", "verification_routes", "idea_ids"),
                    mechanism_path,
                    errors,
                )
                if mechanism.get("evidence_status") not in EVIDENCE_STATUSES:
                    errors.append(f"{mechanism_path}.evidence_status: unsupported or missing status")
                if mechanism.get("evidence_status") == "qualified_fact" and not mechanism.get("evidence_refs"):
                    errors.append(f"{mechanism_path}.evidence_refs: qualified fact needs evidence")
                warn_anthropomorphism(mechanism.get("description"), f"{mechanism_path}.description", warnings)
                if isinstance(mechanism.get("idea_ids"), list):
                    for idea_id in mechanism["idea_ids"]:
                        if not is_nonempty_text(idea_id):
                            errors.append(f"{mechanism_path}.idea_ids: every id must be non-empty text")
                        else:
                            referenced_idea_ids.add(idea_id)

    if data.get("result_status") == "candidate_complete":
        for difference_id, difference in difference_by_id.items():
            if difference.get("significance") == "essential" and difference_id not in translated_difference_ids:
                errors.append(f"differences.{difference_id}: essential difference has no technical translation")

    ideas = data.get("ideas")
    if not isinstance(ideas, list):
        errors.append("ideas: array is required")
        ideas = []
    idea_by_id: dict[str, dict[str, Any]] = {}

    for index, idea in enumerate(ideas):
        path = f"ideas[{index}]"
        if not isinstance(idea, dict):
            errors.append(f"{path}: expected object")
            continue
        idea_id = idea.get("idea_id")
        if not is_nonempty_text(idea_id):
            errors.append(f"{path}.idea_id: non-empty text is required")
            continue
        if idea_id in idea_by_id:
            errors.append(f"{path}.idea_id: duplicate '{idea_id}'")
        idea_by_id[idea_id] = idea
        for field in ("original_wording", "normalized_wording", "mechanism"):
            if not is_nonempty_text(idea.get(field)):
                errors.append(f"{path}.{field}: non-empty text is required")
        require_list_fields(
            idea,
            (
                "translation_ids",
                "real_conditions",
                "constraints",
                "conflicts",
                "unknowns",
                "verification_routes",
            ),
            path,
            errors,
        )
        if isinstance(idea.get("translation_ids"), list):
            if not idea["translation_ids"]:
                errors.append(f"{path}.translation_ids: ART-137 idea needs ART-163 traceability")
            for translation_id in idea["translation_ids"]:
                if translation_id not in translation_by_id:
                    errors.append(f"{path}.translation_ids: unknown translation '{translation_id}'")
        if idea.get("evidence_status") not in EVIDENCE_STATUSES:
            errors.append(f"{path}.evidence_status: unsupported or missing status")
        if idea.get("human_status") not in HUMAN_STATUSES:
            errors.append(f"{path}.human_status: unsupported or missing status")

    for idea_id in referenced_idea_ids:
        if idea_id not in idea_by_id:
            errors.append(f"ideas: mechanism references unknown idea '{idea_id}'")
    for idea_id in idea_by_id:
        if idea_id not in referenced_idea_ids:
            warnings.append(f"ideas.{idea_id}: idea is not linked from a candidate mechanism")

    if data.get("execution_mode") == "co_creative":
        evidence = data.get("co_creative_evidence")
        if not isinstance(evidence, dict):
            errors.append("co_creative_evidence: object is required for co_creative mode")
        else:
            require_list_fields(
                evidence,
                ("independent_contributions", "mutual_critiques", "revision_outcomes"),
                "co_creative_evidence",
                errors,
            )
            origins: set[str] = set()
            contributions = evidence.get("independent_contributions")
            if isinstance(contributions, list):
                for index, contribution in enumerate(contributions):
                    path = f"co_creative_evidence.independent_contributions[{index}]"
                    if not isinstance(contribution, dict):
                        errors.append(f"{path}: expected object")
                        continue
                    origin = contribution.get("origin")
                    if origin not in {"AI", "human"}:
                        errors.append(f"{path}.origin: expected AI or human")
                    else:
                        origins.add(origin)
                    if not is_nonempty_list(contribution.get("scene_ids")):
                        errors.append(f"{path}.scene_ids: independent contribution needs scene ids")
                    else:
                        for scene_id in contribution["scene_ids"]:
                            scene = scene_by_id.get(scene_id)
                            if scene is None:
                                errors.append(f"{path}.scene_ids: unknown scene '{scene_id}'")
                            elif origin in {"AI", "human"} and scene.get("provenance") not in {origin, "joint"}:
                                errors.append(
                                    f"{path}.scene_ids: scene '{scene_id}' provenance does not match origin '{origin}'"
                                )
                    if not is_nonempty_text(contribution.get("description")):
                        errors.append(f"{path}.description: independent contribution needs a description")
            if origins != {"AI", "human"}:
                errors.append("co_creative_evidence: independent AI and human contributions are required")
            critiques = evidence.get("mutual_critiques")
            if not is_nonempty_list(critiques):
                errors.append("co_creative_evidence.mutual_critiques: at least one real critique is required")
            else:
                critique_origins: set[str] = set()
                for index, critique_item in enumerate(critiques):
                    path = f"co_creative_evidence.mutual_critiques[{index}]"
                    if not isinstance(critique_item, dict):
                        errors.append(f"{path}: expected object")
                        continue
                    author = critique_item.get("author_origin")
                    target = critique_item.get("target_origin")
                    if author not in {"AI", "human"}:
                        errors.append(f"{path}.author_origin: expected AI or human")
                    else:
                        critique_origins.add(author)
                    if target not in {"AI", "human"} or target == author:
                        errors.append(f"{path}.target_origin: expected the other origin")
                    if not is_nonempty_text(critique_item.get("finding")):
                        errors.append(f"{path}.finding: non-empty critique is required")
                    if not is_list(critique_item.get("affected_scene_ids")):
                        errors.append(f"{path}.affected_scene_ids: array is required")
                    else:
                        for scene_id in critique_item["affected_scene_ids"]:
                            if scene_id not in scene_by_id:
                                errors.append(f"{path}.affected_scene_ids: unknown scene '{scene_id}'")
                if critique_origins != {"AI", "human"}:
                    errors.append("co_creative_evidence.mutual_critiques: critique from AI and human is required")
            if not is_nonempty_list(evidence.get("revision_outcomes")):
                errors.append("co_creative_evidence.revision_outcomes: record at least one retained or revised outcome")
    elif data.get("co_creative_evidence") not in (None, {}):
        warnings.append("co_creative_evidence: ai_led mode does not require ritual dual contributions")

    critique = data.get("critique")
    if not isinstance(critique, dict):
        errors.append("critique: object is required")
    else:
        require_list_fields(
            critique,
            ("structural_issues", "human_corrections", "revised_scene_ids"),
            "critique",
            errors,
        )
        if isinstance(critique.get("revised_scene_ids"), list):
            for scene_id in critique["revised_scene_ids"]:
                if scene_id not in scene_by_id:
                    errors.append(f"critique.revised_scene_ids: unknown scene '{scene_id}'")

    human_validation = data.get("human_validation")
    if not isinstance(human_validation, dict):
        errors.append("human_validation: object is required")
    else:
        if human_validation.get("status") not in {"not_required", "pending", "partial", "completed"}:
            errors.append("human_validation.status: unsupported or missing status")
        require_list_fields(
            human_validation,
            ("gates", "corrections", "open_decisions"),
            "human_validation",
            errors,
        )

    routes = data.get("routes")
    if isinstance(routes, list):
        for index, route in enumerate(routes):
            path = f"routes[{index}]"
            if not isinstance(route, dict):
                errors.append(f"{path}: expected object")
                continue
            if not is_nonempty_text(route.get("target_atom")):
                errors.append(f"{path}.target_atom: non-empty text is required")
            if not is_nonempty_text(route.get("reason")):
                errors.append(f"{path}.reason: non-empty text is required")
            if not is_list(route.get("source_refs")):
                errors.append(f"{path}.source_refs: array is required")

    if not is_nonempty_text(data.get("stopping_reason")):
        errors.append("stopping_reason: non-empty text is required")

    boundary = data.get("claims_boundary")
    if not isinstance(boundary, dict):
        errors.append("claims_boundary: object is required")
    else:
        for field in ("not_physical_simulation", "not_feasibility_proof", "not_final_selection"):
            if boundary.get(field) is not True:
                errors.append(f"claims_boundary.{field}: must be true")

    walk_forbidden_keys(data, "root", errors)
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Path to an ATOM-051 JSON package")
    args = parser.parse_args()

    try:
        data = json.loads(args.path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.path}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate_package(data)
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")

    if errors:
        print(f"FAILED: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"OK: ATOM-051 package is valid ({len(warnings)} warning(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
