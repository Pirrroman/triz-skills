#!/usr/bin/env python3
"""Validate an ATOM-046 evolution analysis JSON package.

The validator checks observable artifact contracts and epistemic invariants. It
does not judge whether a TRIZ interpretation or engineering mechanism is true.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


EXECUTION_MODES = {"system_project", "ad_hoc", "resume", "audit", "comparative"}
EVIDENCE_MODES = {"historical", "comparative", "low_evidence"}
EXECUTION_STATUSES = {
    "draft_pending_human_validation",
    "provisional_source_bounded",
    "validated_for_handoff",
    "rejected",
    "not_applicable",
}
LINE_STATUSES = {
    "observed",
    "partially_observed",
    "counterevidence_present",
    "unknown",
    "not_applicable",
}
EVIDENCE_STATUSES = {
    "documented",
    "measured",
    "patent_or_product",
    "expert_statement",
    "analog_evidence",
    "unknown",
}
VALIDATION_STATUSES = {"pending", "accepted", "accepted_with_changes", "rejected"}
MATURITY_STATUSES = {"direction", "candidate_mechanism", "concrete_idea"}
IDEA_STATUSES = {"generated_unvalidated", "human_selected_for_development", "rejected"}
LIBRARY_COVERAGES = {"complete_declared", "project_subset", "source_bounded_subset"}

PROHIBITED_KEYS = {
    "forecast_date",
    "forecast_probability",
    "probability",
    "likelihood",
    "saturation_date",
    "evolution_score",
    "total_score",
    "overall_score",
    "ranking",
    "rank",
    "winner",
}
DETERMINISTIC_PATTERNS = [
    re.compile(r"\bнеизбежн", re.IGNORECASE),
    re.compile(r"\bгарантированн", re.IGNORECASE),
    re.compile(r"обязательно\s+(произойд|случит|станет)", re.IGNORECASE),
    re.compile(r"\bwill\s+inevitably\b", re.IGNORECASE),
    re.compile(r"\bguaranteed\s+future\b", re.IGNORECASE),
]
NEGATED_BOUNDARY_PATTERNS = [
    re.compile(r"\bне\s+является\b.*\b(прогноз|гарант)", re.IGNORECASE),
    re.compile(r"\bне\s+(считать|трактовать|означает)\b.*\b(неизбеж|гарант|прогноз)", re.IGNORECASE),
    re.compile(r"\bнельзя\b.*\b(неизбеж|гарант|прогноз)", re.IGNORECASE),
]


def load_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"Файл не найден: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Некорректный JSON {path}: {exc}") from exc


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and len(value) > 0


def require_mapping(value: Any, path: str, errors: list[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        errors.append(f"{path}: ожидается объект")
        return {}
    return value


def require_list(value: Any, path: str, errors: list[str]) -> list[Any]:
    if not isinstance(value, list):
        errors.append(f"{path}: ожидается список")
        return []
    return value


def require_string_fields(obj: dict[str, Any], fields: list[str], path: str, errors: list[str]) -> None:
    for field in fields:
        if not is_nonempty_string(obj.get(field)):
            errors.append(f"{path}.{field}: требуется непустая строка")


def duplicate_values(values: list[Any]) -> set[Any]:
    seen: set[Any] = set()
    duplicates: set[Any] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return duplicates


def walk(value: Any, path: str = "$", depth: int = 0):
    if depth > 100:
        return
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, f"{path}.{key}", depth + 1)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}[{index}]", depth + 1)


def check_prohibited_content(package: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    for path, value in walk(package):
        key = path.rsplit(".", 1)[-1] if "." in path else ""
        if key in PROHIBITED_KEYS:
            errors.append(f"{path}: поле запрещено контрактом 046")
        if isinstance(value, str):
            if any(pattern.search(value) for pattern in NEGATED_BOUNDARY_PATTERNS):
                continue
            for pattern in DETERMINISTIC_PATTERNS:
                if pattern.search(value):
                    warnings.append(f"{path}: формулировка похожа на детерминированный прогноз")
                    break


def validate_library_document(library: Any, errors: list[str], warnings: list[str], prefix: str) -> set[str]:
    doc = require_mapping(library, prefix, errors)
    require_string_fields(
        doc,
        ["library_schema", "schema_version", "library_id", "version", "school_or_owner", "coverage", "scope_note"],
        prefix,
        errors,
    )
    if doc.get("coverage") not in LIBRARY_COVERAGES:
        errors.append(f"{prefix}.coverage: недопустимое значение")
    source_refs = require_list(doc.get("source_refs"), f"{prefix}.source_refs", errors)
    if not source_refs:
        errors.append(f"{prefix}.source_refs: требуется хотя бы один источник")
    lines = require_list(doc.get("lines"), f"{prefix}.lines", errors)
    line_ids: list[str] = []
    for index, raw_line in enumerate(lines):
        path = f"{prefix}.lines[{index}]"
        line = require_mapping(raw_line, path, errors)
        require_string_fields(line, ["line_id", "name_ru", "family", "definition"], path, errors)
        line_id = line.get("line_id")
        if is_nonempty_string(line_id):
            line_ids.append(line_id)
        for field in [
            "analysis_questions",
            "candidate_direction_prompts",
            "evidence_requirements",
            "counterevidence_questions",
            "special_constraints",
            "source_refs",
        ]:
            require_list(line.get(field), f"{path}.{field}", errors)
        if not is_nonempty_list(line.get("source_refs")):
            errors.append(f"{path}.source_refs: требуется происхождение определения")
    duplicates = duplicate_values(line_ids)
    if duplicates:
        errors.append(f"{prefix}.lines: повторяющиеся line_id: {sorted(duplicates)}")
    if not line_ids:
        errors.append(f"{prefix}.lines: библиотека не содержит линий")
    if doc.get("coverage") == "source_bounded_subset":
        warnings.append(f"{prefix}: используется ограниченная источниками библиотека")
    return set(line_ids)


def validate_package(package: Any, explicit_library_path: Path | None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    root = require_mapping(package, "$", errors)

    if root.get("package_schema") != "atom-046-evolution-analysis-package":
        errors.append("$.package_schema: ожидается atom-046-evolution-analysis-package")
    if root.get("schema_version") != "0.1":
        errors.append("$.schema_version: поддерживается версия 0.1")

    atom = require_mapping(root.get("atom"), "$.atom", errors)
    if atom.get("id") != "046":
        errors.append("$.atom.id: ожидается 046")
    if atom.get("card_version") != "0.1":
        errors.append("$.atom.card_version: ожидается 0.1")

    execution = require_mapping(root.get("execution"), "$.execution", errors)
    if execution.get("mode") not in EXECUTION_MODES:
        errors.append("$.execution.mode: недопустимый режим")
    if execution.get("evidence_mode") not in EVIDENCE_MODES:
        errors.append("$.execution.evidence_mode: недопустимый доказательный режим")
    if execution.get("status") not in EXECUTION_STATUSES:
        errors.append("$.execution.status: недопустимый статус")

    library_meta = require_mapping(execution.get("library"), "$.execution.library", errors)
    require_string_fields(
        library_meta,
        ["library_id", "version", "school_or_owner", "source", "coverage", "accessed_at"],
        "$.execution.library",
        errors,
    )
    if library_meta.get("coverage") not in LIBRARY_COVERAGES:
        errors.append("$.execution.library.coverage: недопустимое значение")
    required_line_ids = require_list(
        library_meta.get("required_line_ids"), "$.execution.library.required_line_ids", errors
    )
    if not required_line_ids or not all(is_nonempty_string(item) for item in required_line_ids):
        errors.append("$.execution.library.required_line_ids: нужен непустой список line_id")
    if duplicate_values(required_line_ids):
        errors.append("$.execution.library.required_line_ids: line_id не должны повторяться")
    require_list(library_meta.get("taxonomy_mapping_refs"), "$.execution.library.taxonomy_mapping_refs", errors)

    library_path = explicit_library_path
    if library_path is None and library_meta.get("library_id") == "atom-046-source-bounded":
        library_path = Path(__file__).resolve().parent.parent / "references" / "evolution-line-library.json"

    verified_library_line_ids: set[str] | None = None
    if library_path is not None:
        try:
            library_doc = load_json(library_path)
            verified_library_line_ids = validate_library_document(
                library_doc, errors, warnings, f"library:{library_path.name}"
            )
            if isinstance(library_doc, dict):
                if library_doc.get("library_id") != library_meta.get("library_id"):
                    errors.append("$.execution.library.library_id: не совпадает с файлом библиотеки")
                if library_doc.get("version") != library_meta.get("version"):
                    errors.append("$.execution.library.version: не совпадает с файлом библиотеки")
                if library_doc.get("coverage") != library_meta.get("coverage"):
                    errors.append("$.execution.library.coverage: не совпадает с файлом библиотеки")
        except ValueError as exc:
            errors.append(str(exc))
    elif library_meta.get("coverage") == "complete_declared":
        warnings.append("$.execution.library: полный заявленный охват не сверён с файлом библиотеки")

    required_set = {item for item in required_line_ids if is_nonempty_string(item)}
    if verified_library_line_ids is not None:
        unknown_required = required_set - verified_library_line_ids
        if unknown_required:
            errors.append(f"$.execution.library.required_line_ids: отсутствуют в библиотеке: {sorted(unknown_required)}")

    task = require_mapping(root.get("task"), "$.task", errors)
    require_string_fields(
        task,
        [
            "task_ref",
            "object_name",
            "system_level",
            "boundary",
            "main_useful_function",
            "result_recipient",
            "supersystem_context",
            "analysis_question",
        ],
        "$.task",
        errors,
    )
    require_list(task.get("known_constraints"), "$.task.known_constraints", errors)
    require_list(task.get("known_unknowns"), "$.task.known_unknowns", errors)

    inputs = require_mapping(root.get("inputs"), "$.inputs", errors)
    for field in ["artifact_refs", "historical_sources", "analog_sources", "missing_inputs"]:
        require_list(inputs.get(field), f"$.inputs.{field}", errors)
    if execution.get("evidence_mode") == "historical" and not is_nonempty_list(inputs.get("historical_sources")):
        errors.append("$.inputs.historical_sources: режим historical требует источники")
    if execution.get("evidence_mode") == "comparative" and not is_nonempty_list(inputs.get("analog_sources")):
        errors.append("$.inputs.analog_sources: режим comparative требует аналоги")

    art_150 = require_mapping(root.get("art_150"), "$.art_150", errors)
    require_string_fields(art_150, ["artifact_id", "version", "object_ref"], "$.art_150", errors)
    records = require_list(art_150.get("records"), "$.art_150.records", errors)
    record_ids: list[str] = []
    record_line_ids: list[str] = []
    for index, raw_record in enumerate(records):
        path = f"$.art_150.records[{index}]"
        record = require_mapping(raw_record, path, errors)
        require_string_fields(
            record,
            ["record_id", "line_id", "line_name", "system_scope", "line_interpretation", "status_basis"],
            path,
            errors,
        )
        record_id = record.get("record_id")
        line_id = record.get("line_id")
        if is_nonempty_string(record_id):
            record_ids.append(record_id)
        if is_nonempty_string(line_id):
            record_line_ids.append(line_id)
        status = record.get("applicability_status")
        if status not in LINE_STATUSES:
            errors.append(f"{path}.applicability_status: недопустимый статус")
        observations = require_list(record.get("historical_observations"), f"{path}.historical_observations", errors)
        if status in {"observed", "partially_observed", "counterevidence_present"} and not observations:
            errors.append(f"{path}.historical_observations: статус {status} требует наблюдения")
        for obs_index, raw_observation in enumerate(observations):
            obs_path = f"{path}.historical_observations[{obs_index}]"
            observation = require_mapping(raw_observation, obs_path, errors)
            require_string_fields(
                observation,
                ["observation_id", "period_or_generation", "subsystem", "observed_change_without_triz_label"],
                obs_path,
                errors,
            )
            sources = require_list(observation.get("source_refs"), f"{obs_path}.source_refs", errors)
            evidence_status = observation.get("evidence_status")
            if evidence_status not in EVIDENCE_STATUSES:
                errors.append(f"{obs_path}.evidence_status: недопустимый статус")
            if evidence_status != "unknown" and not sources:
                errors.append(f"{obs_path}.source_refs: доказательное наблюдение требует источник")
        for field in [
            "already_realized_steps",
            "alternative_interpretations",
            "counterevidence",
            "uneven_development_or_contradiction",
            "sigmoid_hypotheses",
            "future_transition_hypotheses",
            "unknowns",
            "evidence_routes",
        ]:
            require_list(record.get(field), f"{path}.{field}", errors)
        if status == "counterevidence_present" and not is_nonempty_list(record.get("counterevidence")):
            errors.append(f"{path}.counterevidence: статус требует контрсвидетельство")
        if record.get("human_validation") not in VALIDATION_STATUSES:
            errors.append(f"{path}.human_validation: недопустимый статус")
        sigmoid_items = record.get("sigmoid_hypotheses") if isinstance(record.get("sigmoid_hypotheses"), list) else []
        for sigmoid_index, raw_sigmoid in enumerate(sigmoid_items):
            sigmoid_path = f"{path}.sigmoid_hypotheses[{sigmoid_index}]"
            sigmoid = require_mapping(raw_sigmoid, sigmoid_path, errors)
            require_string_fields(
                sigmoid,
                [
                    "parameter_name",
                    "parameter_definition",
                    "unit_or_scale",
                    "qualitative_stage_hypothesis",
                    "uncertainty",
                ],
                sigmoid_path,
                errors,
            )
            if not is_nonempty_list(sigmoid.get("observation_refs")):
                errors.append(f"{sigmoid_path}.observation_refs: S-гипотеза требует наблюдения")
            require_list(sigmoid.get("alternatives"), f"{sigmoid_path}.alternatives", errors)

    for label, values in [("record_id", record_ids), ("line_id", record_line_ids)]:
        duplicates = duplicate_values(values)
        if duplicates:
            errors.append(f"$.art_150.records: повторяющиеся {label}: {sorted(duplicates)}")
    missing_line_records = required_set - set(record_line_ids)
    if missing_line_records:
        errors.append(f"$.art_150.records: нет записей для линий {sorted(missing_line_records)}")

    art_151 = require_mapping(root.get("art_151"), "$.art_151", errors)
    require_string_fields(art_151, ["artifact_id", "version"], "$.art_151", errors)
    transitions = require_list(art_151.get("transitions"), "$.art_151.transitions", errors)
    transition_ids: list[str] = []
    transition_by_id: dict[str, dict[str, Any]] = {}
    for index, raw_transition in enumerate(transitions):
        path = f"$.art_151.transitions[{index}]"
        transition = require_mapping(raw_transition, path, errors)
        require_string_fields(
            transition,
            [
                "transition_id",
                "from_state",
                "affected_subsystem_or_function",
                "structural_or_functional_change",
                "expected_useful_effect",
                "evidence_basis",
            ],
            path,
            errors,
        )
        transition_id = transition.get("transition_id")
        if is_nonempty_string(transition_id):
            transition_ids.append(transition_id)
            transition_by_id[transition_id] = transition
        source_records = require_list(
            transition.get("source_art_150_record_refs"), f"{path}.source_art_150_record_refs", errors
        )
        source_lines = require_list(transition.get("source_line_ids"), f"{path}.source_line_ids", errors)
        if not source_records:
            errors.append(f"{path}.source_art_150_record_refs: требуется трассировка к АРТ-150")
        if not source_lines:
            errors.append(f"{path}.source_line_ids: требуется хотя бы одна линия")
        bad_records = set(source_records) - set(record_ids)
        if bad_records:
            errors.append(f"{path}.source_art_150_record_refs: неизвестные ссылки {sorted(bad_records)}")
        bad_lines = set(source_lines) - set(record_line_ids)
        if bad_lines:
            errors.append(f"{path}.source_line_ids: неизвестные линии {sorted(bad_lines)}")
        for field in [
            "constraints_and_conflicts",
            "known_required_resources",
            "unknowns",
            "links_to_ifr",
            "links_to_su_field_models",
            "compatible_transition_refs",
            "conflicting_transition_refs",
            "routes",
        ]:
            require_list(transition.get(field), f"{path}.{field}", errors)
        maturity = transition.get("maturity")
        if maturity not in MATURITY_STATUSES:
            errors.append(f"{path}.maturity: недопустимый статус")
        art_137_ref = transition.get("art_137_ref")
        if maturity == "concrete_idea" and not is_nonempty_string(art_137_ref):
            errors.append(f"{path}.art_137_ref: concrete_idea требует ссылку")
        if maturity != "concrete_idea" and art_137_ref is not None:
            errors.append(f"{path}.art_137_ref: допустим только для concrete_idea")
        if transition.get("human_validation") not in VALIDATION_STATUSES:
            errors.append(f"{path}.human_validation: недопустимый статус")
    duplicates = duplicate_values(transition_ids)
    if duplicates:
        errors.append(f"$.art_151.transitions: повторяющиеся transition_id: {sorted(duplicates)}")

    ideas = require_list(root.get("art_137_updates"), "$.art_137_updates", errors)
    idea_ids: list[str] = []
    for index, raw_idea in enumerate(ideas):
        path = f"$.art_137_updates[{index}]"
        idea = require_mapping(raw_idea, path, errors)
        require_string_fields(
            idea,
            [
                "idea_id",
                "idea_version",
                "source_transition_id",
                "what_changes",
                "mechanism",
                "expected_useful_effect",
            ],
            path,
            errors,
        )
        require_list(idea.get("constraints_and_new_harms"), f"{path}.constraints_and_new_harms", errors)
        require_list(idea.get("unknowns"), f"{path}.unknowns", errors)
        if idea.get("status") not in IDEA_STATUSES:
            errors.append(f"{path}.status: недопустимый статус")
        idea_id = idea.get("idea_id")
        source_transition_id = idea.get("source_transition_id")
        if is_nonempty_string(idea_id):
            idea_ids.append(idea_id)
        transition = transition_by_id.get(source_transition_id)
        if transition is None:
            errors.append(f"{path}.source_transition_id: неизвестный переход")
        else:
            if transition.get("maturity") != "concrete_idea":
                errors.append(f"{path}: исходный переход не имеет maturity concrete_idea")
            if transition.get("art_137_ref") != idea_id:
                errors.append(f"{path}.idea_id: не совпадает с art_137_ref перехода")
    duplicates = duplicate_values(idea_ids)
    if duplicates:
        errors.append(f"$.art_137_updates: повторяющиеся idea_id: {sorted(duplicates)}")

    concrete_refs = {
        transition.get("art_137_ref")
        for transition in transitions
        if isinstance(transition, dict) and transition.get("maturity") == "concrete_idea"
    }
    missing_ideas = {ref for ref in concrete_refs if is_nonempty_string(ref)} - set(idea_ids)
    if missing_ideas:
        errors.append(f"$.art_137_updates: отсутствуют идеи для ссылок {sorted(missing_ideas)}")
    if not ideas:
        warnings.append("$.art_137_updates: конкретных идей нет; убедитесь, что причина отражена в АРТ-152")

    art_152 = require_mapping(root.get("art_152"), "$.art_152", errors)
    require_string_fields(
        art_152,
        [
            "artifact_id",
            "version",
            "purpose_and_scope",
            "library_summary",
            "historical_evidence_summary",
            "art_150_ref",
            "art_151_ref",
            "supported_disputed_unknown_lines",
            "parameter_specific_sigmoid_summary",
            "human_validation_summary",
            "epistemic_boundary",
        ],
        "$.art_152",
        errors,
    )
    for field in [
        "historical_limitations",
        "art_137_refs",
        "transition_combinations_and_conflicts",
        "research_and_resource_requirements",
        "routes",
    ]:
        require_list(art_152.get(field), f"$.art_152.{field}", errors)
    if art_152.get("art_150_ref") != art_150.get("artifact_id"):
        errors.append("$.art_152.art_150_ref: не совпадает с $.art_150.artifact_id")
    if art_152.get("art_151_ref") != art_151.get("artifact_id"):
        errors.append("$.art_152.art_151_ref: не совпадает с $.art_151.artifact_id")
    if set(art_152.get("art_137_refs", [])) != set(idea_ids):
        errors.append("$.art_152.art_137_refs: должны точно соответствовать art_137_updates")
    boundary_text = str(art_152.get("epistemic_boundary", "")).lower()
    if "не является" not in boundary_text or "прогноз" not in boundary_text:
        warnings.append("$.art_152.epistemic_boundary: явно отделите пакет от гарантированного прогноза")

    human_decisions = require_list(root.get("human_decisions"), "$.human_decisions", errors)
    decision_statuses: dict[str, str] = {}
    for index, raw_decision in enumerate(human_decisions):
        path = f"$.human_decisions[{index}]"
        decision = require_mapping(raw_decision, path, errors)
        require_string_fields(decision, ["decision_type", "status", "basis"], path, errors)
        if decision.get("status") not in VALIDATION_STATUSES:
            errors.append(f"{path}.status: недопустимый статус")
        if is_nonempty_string(decision.get("decision_type")):
            decision_statuses[decision["decision_type"]] = decision.get("status")

    if execution.get("status") == "validated_for_handoff":
        if execution.get("evidence_mode") == "low_evidence":
            errors.append("$.execution.status: low_evidence нельзя выдать как validated_for_handoff")
        required_decisions = {
            "boundary_and_function",
            "history_and_comparability",
            "line_mapping_and_counterevidence",
            "engineering_plausibility",
        }
        if library_meta.get("coverage") == "source_bounded_subset":
            required_decisions.add("library_coverage")
        accepted = {"accepted", "accepted_with_changes"}
        missing_decisions = {
            name for name in required_decisions if decision_statuses.get(name) not in accepted
        }
        if missing_decisions:
            errors.append(
                "$.human_decisions: для validated_for_handoff не приняты проверки "
                + ", ".join(sorted(missing_decisions))
            )

    telemetry = root.get("telemetry")
    if not isinstance(telemetry, dict):
        errors.append("$.telemetry: ожидается объект")

    check_prohibited_content(root, errors, warnings)
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверка JSON-пакета АТОМА-046")
    parser.add_argument("package", type=Path, help="Путь к evolution-package.json")
    parser.add_argument("--library", type=Path, help="Путь к выбранной библиотеке линий")
    args = parser.parse_args()

    try:
        package = load_json(args.package)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2

    errors, warnings = validate_package(package, args.library)
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")

    if errors:
        print(f"FAIL: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"OK: package is structurally valid; {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
