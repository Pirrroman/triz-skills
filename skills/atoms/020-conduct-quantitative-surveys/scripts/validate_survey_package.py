#!/usr/bin/env python3
"""Проверка машинного пакета АТОМА-020 версии 0.3."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


VALID_STATUSES = {
    "qualifying",
    "designing_measurement",
    "designing_sample",
    "drafting_questionnaire",
    "pending_human_pretest",
    "ready_for_human_fieldwork",
    "awaiting_human_export",
    "processing_export",
    "checking_quality",
    "pending_human_release",
    "complete",
    "partial",
    "blocked",
    "not_applicable",
}
VALID_PROFILES = {"standalone", "pb003_innovation_potential"}
VALID_SAMPLING = {"census", "probability", "nonprobability"}
VALID_CHANNELS = {"web", "mobile", "paper", "interviewer_administered", "mixed", "other"}
FIELD_READY_STATUSES = {
    "ready_for_human_fieldwork",
    "awaiting_human_export",
    "processing_export",
    "checking_quality",
    "pending_human_release",
    "complete",
    "partial",
}
POST_FIELD_STATUSES = {
    "processing_export",
    "checking_quality",
    "pending_human_release",
    "complete",
    "partial",
}
DATA_REQUIRED_STATUSES = {"checking_quality", "pending_human_release", "complete", "partial"}
PACKAGE_REQUIRED_STATUSES = {"pending_human_release", "complete", "partial"}
RELEASE_STATUSES = {"complete", "partial"}
BASE_GATES = {"method_and_scope", "sample_design", "questionnaire_pretest"}
KNOWN_ROUTE_ATOMS = {
    "013", "016", "028", "030", "031", "032", "033", "034", "035", "038",
    "039", "041", "042", "043", "044", "045", "046", "049", "050", "051",
    "054", "055", "056", "058", "062", "063", "078", "079", "080", "081",
    "082", "083", "084", "088",
}
FORBIDDEN_KEYS = {
    "correlations",
    "regression",
    "causal_conclusions",
    "predictions",
    "clusters",
    "data_mining_findings",
    "deep_open_text_themes",
}
SENSITIVE_TRANSFER_KEYS = {"full_name", "phone", "email", "postal_address", "identity_key"}


def normalized_atom(value: Any) -> str:
    digits = "".join(character for character in str(value or "") if character.isdigit())
    return digits.zfill(3) if digits else ""


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def require_keys(value: Any, required: set[str], path: str, errors: list[str]) -> None:
    if not isinstance(value, dict):
        errors.append(f"{path}: ожидается объект")
        return
    missing = sorted(key for key in required if key not in value)
    if missing:
        errors.append(f"{path}: отсутствуют поля {', '.join(missing)}")


def validate_art_001(value: Any, errors: list[str]) -> None:
    required = {
        "id", "version", "target_atom", "research_questions", "intended_use",
        "expected_output", "sufficiency_criteria",
    }
    require_keys(value, required, "art_001", errors)
    if not isinstance(value, dict):
        return
    if normalized_atom(value.get("target_atom")) != "020":
        errors.append("art_001.target_atom: ожидается 020")
    if not nonempty_list(value.get("research_questions")):
        errors.append("art_001.research_questions: требуется непустой список")
    for key in ("id", "version", "intended_use", "expected_output"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_001.{key}: требуется непустая строка")
    if not value.get("sufficiency_criteria"):
        errors.append("art_001.sufficiency_criteria: требуется критерий достаточности")


def validate_governance(value: Any, errors: list[str], warnings: list[str]) -> None:
    required = {
        "human_field_owner", "audience_access_basis", "consent_rules",
        "personal_data_rules", "incentive_rules", "storage_rules",
        "sensitive_question_rules", "raw_export_available",
    }
    require_keys(value, required, "field_governance", errors)
    if not isinstance(value, dict):
        return
    for key in ("human_field_owner", "audience_access_basis"):
        if not nonempty_string(value.get(key)):
            errors.append(f"field_governance.{key}: требуется непустая строка")
    for key in (
        "consent_rules", "personal_data_rules", "incentive_rules",
        "storage_rules", "sensitive_question_rules",
    ):
        if not value.get(key):
            warnings.append(f"field_governance.{key}: правила не описаны")
    if value.get("raw_export_available") is not True:
        warnings.append("field_governance.raw_export_available: без сырого экспорта нельзя завершить 020")


def validate_sample_size(value: Any, errors: list[str]) -> None:
    required = {"target_completed", "calculation_basis", "parameters"}
    require_keys(value, required, "art_060.sample_size", errors)
    if not isinstance(value, dict):
        return
    target = value.get("target_completed")
    if not isinstance(target, int) or isinstance(target, bool) or target <= 0:
        errors.append("art_060.sample_size.target_completed: требуется положительное целое")
    if not nonempty_string(value.get("calculation_basis")):
        errors.append("art_060.sample_size.calculation_basis: требуется основание")
    if not isinstance(value.get("parameters"), dict) or not value.get("parameters"):
        errors.append("art_060.sample_size.parameters: требуются сохранённые параметры")


def validate_art_060(
    value: Any,
    sampling_mode: str,
    channel: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    required = {
        "artifact_id", "version", "population", "observation_unit", "reference_period",
        "geography", "estimands", "sampling_mode", "sampling_frame", "coverage_risks",
        "inclusion_exclusion", "sample_size", "selection_procedure", "subgroup_plan",
        "channel", "human_field_owner", "consent_privacy", "pilot_plan",
        "field_close_rule", "inference_boundary",
    }
    require_keys(value, required, "art_060", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-060":
        errors.append("art_060.artifact_id: ожидается АРТ-060")
    if value.get("sampling_mode") != sampling_mode:
        errors.append("art_060.sampling_mode: не согласовано с верхним уровнем")
    if value.get("channel") != channel:
        errors.append("art_060.channel: не согласовано с верхним уровнем")
    for key in (
        "version", "population", "observation_unit", "reference_period", "geography",
        "human_field_owner", "field_close_rule", "inference_boundary",
    ):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_060.{key}: требуется непустая строка")
    if not nonempty_list(value.get("estimands")):
        errors.append("art_060.estimands: требуется непустой список")
    if not isinstance(value.get("coverage_risks"), list):
        errors.append("art_060.coverage_risks: ожидается список")
    validate_sample_size(value.get("sample_size"), errors)
    frame = value.get("sampling_frame")
    procedure = value.get("selection_procedure")
    if not isinstance(frame, dict):
        errors.append("art_060.sampling_frame: ожидается объект")
        frame = {}
    if not isinstance(procedure, dict):
        errors.append("art_060.selection_procedure: ожидается объект")
        procedure = {}
    if sampling_mode == "probability":
        for key in ("source_ref", "version", "coverage"):
            if not frame.get(key):
                errors.append(f"art_060.sampling_frame.{key}: требуется для probability")
        for key in ("method", "seed"):
            if not procedure.get(key):
                errors.append(f"art_060.selection_procedure.{key}: требуется для probability")
    elif sampling_mode == "nonprobability":
        if not frame.get("access_path"):
            errors.append("art_060.sampling_frame.access_path: требуется для nonprobability")
        boundary = str(value.get("inference_boundary", "")).lower()
        if not any(token in boundary for token in ("модел", "полученн", "огранич", "respond")):
            errors.append("art_060.inference_boundary: явно ограничить/описать модельную зависимость nonprobability")
        warnings.append("nonprobability: размер, квоты и калибровка не создают вероятностную репрезентативность")
    elif sampling_mode == "census":
        if not frame.get("coverage"):
            errors.append("art_060.sampling_frame.coverage: требуется для census")


def questionnaire_versions(value: Any) -> set[str]:
    versions: set[str] = set()
    if not isinstance(value, dict):
        return versions
    if nonempty_string(value.get("version")):
        versions.add(value["version"])
    history = value.get("version_history", [])
    if isinstance(history, list):
        for entry in history:
            if isinstance(entry, dict) and nonempty_string(entry.get("version")):
                versions.add(entry["version"])
    return versions


def validate_questions(value: Any, errors: list[str]) -> None:
    if not isinstance(value, list) or not value:
        errors.append("art_061.questions: требуется непустой список")
        return
    required = {
        "question_id", "research_question_refs", "construct", "variable_id", "wording",
        "response_type", "options", "required_policy", "recall_period",
        "routing_conditions", "planned_use",
    }
    question_ids: set[str] = set()
    variable_ids: set[str] = set()
    for index, question in enumerate(value):
        path = f"art_061.questions[{index}]"
        require_keys(question, required, path, errors)
        if not isinstance(question, dict):
            continue
        for key, seen in (("question_id", question_ids), ("variable_id", variable_ids)):
            item = question.get(key)
            if not nonempty_string(item):
                errors.append(f"{path}.{key}: требуется непустая строка")
            elif item in seen:
                errors.append(f"{path}.{key}: дублирующееся значение {item}")
            else:
                seen.add(item)
        if not nonempty_list(question.get("research_question_refs")):
            errors.append(f"{path}.research_question_refs: требуется непустой список")
        if not nonempty_string(question.get("wording")):
            errors.append(f"{path}.wording: требуется формулировка")
        if not isinstance(question.get("routing_conditions"), list):
            errors.append(f"{path}.routing_conditions: ожидается список")
        if not nonempty_list(question.get("planned_use")):
            errors.append(f"{path}.planned_use: требуется планируемое использование")


def test_status(value: Any) -> str:
    return str(value.get("status", "")) if isinstance(value, dict) else ""


def validate_art_061(value: Any, field_ready: bool, errors: list[str]) -> set[str]:
    required = {
        "artifact_id", "version", "language", "questions", "routing_logic",
        "introduction_consent", "completion_flow", "device_accessibility",
        "cognitive_test", "technical_test", "human_pilot", "version_history",
    }
    require_keys(value, required, "art_061", errors)
    if not isinstance(value, dict):
        return set()
    if value.get("artifact_id") != "АРТ-061":
        errors.append("art_061.artifact_id: ожидается АРТ-061")
    for key in ("version", "language", "introduction_consent", "completion_flow"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_061.{key}: требуется непустая строка")
    validate_questions(value.get("questions"), errors)
    if not isinstance(value.get("routing_logic"), list):
        errors.append("art_061.routing_logic: ожидается список")
    if field_ready:
        if test_status(value.get("technical_test")) != "completed_by_human":
            errors.append("art_061.technical_test.status: требуется completed_by_human")
        if test_status(value.get("human_pilot")) not in {"completed_by_human", "approved_after_human_pilot"}:
            errors.append("art_061.human_pilot.status: требуется фактический человеческий пилот")
        if test_status(value.get("cognitive_test")) not in {"completed_by_human", "not_required_with_rationale"}:
            errors.append("art_061.cognitive_test.status: требуется проверка или обоснованное not_required")
    return questionnaire_versions(value)


def validate_art_062(value: Any, field_ready: bool, errors: list[str], warnings: list[str]) -> None:
    required = {
        "artifact_id", "version", "questionnaire_version", "variable_dictionary",
        "missing_codes", "structural_missing_rules", "quality_flags", "exclusion_rules",
        "derived_variables", "scale_scoring", "open_text_policy", "weights_plan",
        "design_variables", "basic_estimates_plan", "privacy_output_rules",
        "code_versioning", "approved_before_field",
    }
    require_keys(value, required, "art_062", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-062":
        errors.append("art_062.artifact_id: ожидается АРТ-062")
    for key in ("version", "questionnaire_version", "open_text_policy"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_062.{key}: требуется непустая строка")
    for key in (
        "variable_dictionary", "missing_codes", "quality_flags", "exclusion_rules",
        "basic_estimates_plan", "code_versioning",
    ):
        if not value.get(key):
            errors.append(f"art_062.{key}: не должно быть пустым")
    if len(value.get("quality_flags", [])) < 2:
        warnings.append("art_062.quality_flags: желательно использовать несколько независимых сигналов")
    if field_ready and value.get("approved_before_field") is not True:
        errors.append("art_062.approved_before_field: должно быть true до массового поля")


def validate_raw_export(value: Any, versions: set[str], errors: list[str]) -> None:
    required = {
        "source_ref", "checksum", "immutable", "collected_by_human", "human_field_owner",
        "field_start", "field_end", "questionnaire_versions", "channel",
        "recruitment_metadata", "field_metadata", "received_at",
    }
    require_keys(value, required, "raw_export", errors)
    if not isinstance(value, dict):
        return
    if value.get("immutable") is not True:
        errors.append("raw_export.immutable: должно быть true")
    if value.get("collected_by_human") is not True:
        errors.append("raw_export.collected_by_human: требуется фактический человеческий/уполномоченный полевой контур")
    for key in ("source_ref", "checksum", "human_field_owner", "field_start", "field_end", "received_at"):
        if not nonempty_string(value.get(key)):
            errors.append(f"raw_export.{key}: требуется непустая строка")
    actual_versions = set(value.get("questionnaire_versions", [])) if isinstance(value.get("questionnaire_versions"), list) else set()
    if not actual_versions:
        errors.append("raw_export.questionnaire_versions: требуется непустой список")
    elif not actual_versions.issubset(versions):
        errors.append("raw_export.questionnaire_versions: есть версия вне АРТ-061/version_history")


def validate_art_018(
    value: Any,
    sampling_mode: str,
    raw_export: Any,
    errors: list[str],
    warnings: list[str],
) -> None:
    required = {
        "artifact_id", "version", "raw_export_ref", "data_ref", "data_checksum",
        "questionnaire_versions", "processing_spec_version", "row_id", "population_scope",
        "observation_unit", "selection_status", "weight_fields", "design_fields",
        "variable_dictionary", "missingness", "exclusions_log", "quality_flags",
        "processing_code_ref", "rights", "limitations",
    }
    require_keys(value, required, "art_018", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-018":
        errors.append("art_018.artifact_id: ожидается АРТ-018")
    for key in (
        "version", "raw_export_ref", "data_ref", "data_checksum", "processing_spec_version",
        "row_id", "population_scope", "observation_unit", "selection_status",
        "processing_code_ref",
    ):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_018.{key}: требуется непустая строка")
    if isinstance(raw_export, dict) and value.get("raw_export_ref") != raw_export.get("source_ref"):
        errors.append("art_018.raw_export_ref: не совпадает с raw_export.source_ref")
    for key in ("variable_dictionary", "missingness", "exclusions_log", "quality_flags", "limitations"):
        if not isinstance(value.get(key), list):
            errors.append(f"art_018.{key}: ожидается список")
    if sampling_mode == "probability":
        if not nonempty_list(value.get("weight_fields")):
            errors.append("art_018.weight_fields: требуется базовый/итоговый вес для probability")
        if not nonempty_list(value.get("design_fields")):
            errors.append("art_018.design_fields: требуются вероятности/страты/кластеры для probability")
    elif value.get("weight_fields"):
        warnings.append("art_018.weight_fields: для nonprobability/census объяснить модель и не заявлять вероятностный вывод")


def validate_art_063(value: Any, status: str, sampling_mode: str, errors: list[str]) -> None:
    required = {
        "artifact_id", "version", "survey_spec_version", "questionnaire_versions",
        "processing_spec_version", "data_package_version", "field_evidence",
        "respondent_flow", "coverage_nonresponse", "quality_summary", "weights_summary",
        "basic_results", "sensitivity", "limitations", "deep_analysis_not_performed",
        "next_questions", "human_decision",
    }
    require_keys(value, required, "art_063", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-063":
        errors.append("art_063.artifact_id: ожидается АРТ-063")
    if value.get("deep_analysis_not_performed") is not True:
        errors.append("art_063.deep_analysis_not_performed: должно быть true")
    for key in (
        "version", "survey_spec_version", "processing_spec_version", "data_package_version",
        "field_evidence", "coverage_nonresponse", "quality_summary", "weights_summary",
    ):
        if not value.get(key):
            errors.append(f"art_063.{key}: не должно быть пустым")
    for key in ("questionnaire_versions", "respondent_flow", "basic_results", "sensitivity", "limitations", "next_questions"):
        if not isinstance(value.get(key), list):
            errors.append(f"art_063.{key}: ожидается список")
    if sampling_mode == "nonprobability" and not value.get("limitations"):
        errors.append("art_063.limitations: для nonprobability нужны явные ограничения")
    decision = value.get("human_decision")
    if status == "complete" and decision != "release":
        errors.append("art_063.human_decision: для complete требуется release")
    if status == "partial" and decision not in {"partial_release", "stop"}:
        errors.append("art_063.human_decision: для partial требуется partial_release или stop")


def gate_records(value: Any, errors: list[str]) -> tuple[set[str], dict[str, dict[str, Any]]]:
    if not isinstance(value, list):
        errors.append("human_gates: ожидается список")
        return set(), {}
    approved: set[str] = set()
    records: dict[str, dict[str, Any]] = {}
    for index, gate in enumerate(value):
        path = f"human_gates[{index}]"
        require_keys(gate, {"gate", "status", "decided_by", "decided_at", "notes"}, path, errors)
        if not isinstance(gate, dict):
            continue
        name = str(gate.get("gate", ""))
        records[name] = gate
        if gate.get("status") == "approved":
            approved.add(name)
        for key in ("decided_by", "decided_at"):
            if not nonempty_string(gate.get(key)):
                errors.append(f"{path}.{key}: требуется непустая строка")
    return approved, records


def validate_routing(value: Any, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(value, list):
        errors.append("routing: ожидается список")
        return
    for index, route in enumerate(value):
        path = f"routing[{index}]"
        require_keys(route, {"target_atom", "artifacts", "reason", "limitations"}, path, errors)
        if not isinstance(route, dict):
            continue
        atom = normalized_atom(route.get("target_atom"))
        if atom not in KNOWN_ROUTE_ATOMS:
            warnings.append(f"{path}.target_atom: {atom or 'пусто'} требует решения 016")
        if not nonempty_list(route.get("artifacts")):
            errors.append(f"{path}.artifacts: нужен хотя бы один артефакт")
        if not nonempty_string(route.get("reason")):
            errors.append(f"{path}.reason: требуется причина маршрута")


def scan_keys(value: Any, path: str, errors: list[str], warnings: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            if key in FORBIDDEN_KEYS:
                errors.append(f"{child_path}: специализированный вывод запрещён внутри АТОМА-020")
            if key in SENSITIVE_TRANSFER_KEYS:
                warnings.append(f"{child_path}: проверить необходимость и разрешение переноса прямого идентификатора")
            scan_keys(child, child_path, errors, warnings)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            scan_keys(child, f"{path}[{index}]", errors, warnings)


def validate_package(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["корень: ожидается JSON-объект"], warnings

    required = {
        "atom_id", "card_version", "status", "profile", "sampling_mode", "channel",
        "art_001", "field_governance", "art_060", "art_061", "art_062", "raw_export",
        "art_018", "art_063", "human_gates", "limitations", "routing",
    }
    require_keys(data, required, "package", errors)
    if normalized_atom(data.get("atom_id")) != "020":
        errors.append("atom_id: ожидается 020")
    if str(data.get("card_version")) != "0.3":
        errors.append("card_version: каноническая версия карточки — 0.3")

    status = data.get("status")
    profile = data.get("profile")
    sampling_mode = data.get("sampling_mode")
    channel = data.get("channel")
    if status not in VALID_STATUSES:
        errors.append("status: неизвестный статус")
    if profile not in VALID_PROFILES:
        errors.append("profile: неизвестный профиль")
    if sampling_mode not in VALID_SAMPLING:
        errors.append("sampling_mode: неизвестный режим")
    if channel not in VALID_CHANNELS:
        errors.append("channel: неизвестный канал")

    validate_art_001(data.get("art_001"), errors)
    validate_governance(data.get("field_governance"), errors, warnings)
    field_ready = status in FIELD_READY_STATUSES

    art_060 = data.get("art_060")
    art_061 = data.get("art_061")
    art_062 = data.get("art_062")
    if field_ready and art_060 is None:
        errors.append("art_060: обязателен перед полем")
    elif art_060 is not None:
        validate_art_060(art_060, sampling_mode, channel, errors, warnings)
    if field_ready and art_061 is None:
        errors.append("art_061: обязателен перед полем")
        versions: set[str] = set()
    elif art_061 is not None:
        versions = validate_art_061(art_061, field_ready, errors)
    else:
        versions = set()
    if field_ready and art_062 is None:
        errors.append("art_062: обязателен перед полем")
    elif art_062 is not None:
        validate_art_062(art_062, field_ready, errors, warnings)

    raw_export = data.get("raw_export")
    if status in POST_FIELD_STATUSES:
        if raw_export is None:
            errors.append("raw_export: обязателен после фактического поля")
        else:
            validate_raw_export(raw_export, versions, errors)
    elif raw_export is not None:
        validate_raw_export(raw_export, versions, errors)
        warnings.append("raw_export: присутствует до post-field статуса; проверить состояние")

    art_018 = data.get("art_018")
    if status in DATA_REQUIRED_STATUSES:
        if art_018 is None:
            errors.append("art_018: обязателен для checking_quality и выпуска")
        else:
            validate_art_018(art_018, sampling_mode, raw_export, errors, warnings)
    elif art_018 is not None:
        validate_art_018(art_018, sampling_mode, raw_export, errors, warnings)

    art_063 = data.get("art_063")
    if status in PACKAGE_REQUIRED_STATUSES:
        if art_063 is None:
            errors.append("art_063: обязателен для pending_human_release/complete/partial")
        else:
            validate_art_063(art_063, status, sampling_mode, errors)
    elif art_063 is not None:
        validate_art_063(art_063, status, sampling_mode, errors)

    approved, gates = gate_records(data.get("human_gates"), errors)
    if field_ready:
        missing = BASE_GATES - approved
        if missing:
            errors.append(f"human_gates: не утверждены {', '.join(sorted(missing))}")
    if status in POST_FIELD_STATUSES and "field_execution" not in approved:
        errors.append("human_gates: после поля требуется approved field_execution")
    if status in POST_FIELD_STATUSES and isinstance(raw_export, dict):
        field_gate = gates.get("field_execution", {})
        if field_gate.get("raw_export_ref") != raw_export.get("source_ref"):
            errors.append("human_gates.field_execution.raw_export_ref: не совпадает с raw_export.source_ref")
    if status in RELEASE_STATUSES and "release_and_route" not in approved:
        errors.append("human_gates: для complete/partial требуется approved release_and_route")

    if not isinstance(data.get("limitations"), list):
        errors.append("limitations: ожидается список")
    if sampling_mode == "nonprobability" and status in RELEASE_STATUSES and not data.get("limitations"):
        errors.append("limitations: для nonprobability нужны явные ограничения")
    validate_routing(data.get("routing"), errors, warnings)
    scan_keys(data, "package", errors, warnings)
    return errors, warnings


def load_json(path: str) -> Any:
    if path == "-":
        return json.load(sys.stdin)
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМА-020")
    parser.add_argument("path", help="Путь к JSON или - для stdin")
    args = parser.parse_args()
    try:
        data = load_json(args.path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate_package(data)
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"FAIL: errors={len(errors)} warnings={len(warnings)}")
        return 1
    print(f"PASS: errors=0 warnings={len(warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
