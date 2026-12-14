#!/usr/bin/env python3
"""Проверка машинного пакета АТОМА-078 без внешних зависимостей."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


VALID_STATUSES = {
    "qualifying",
    "designing",
    "familiarizing",
    "pending_codebook_approval",
    "calibrating",
    "candidate_coding",
    "coding",
    "synthesizing",
    "pending_human_review",
    "complete",
    "partial",
    "blocked",
    "not_applicable",
}
VALID_PROFILES = {"standalone", "pb001_disrupt", "pb003_innovation_potential"}
VALID_CODE_ORIGINS = {"inductive", "deductive", "hybrid"}
VALID_MEANING_LEVELS = {"semantic", "latent"}
VALID_ORGANIZATIONS = {"structured_coding", "reflexive_thematic", "qualitative_content"}
VALID_COMPARISONS = {"within_case", "cross_case", "between_groups", "between_sources"}
VALID_INCLUSION = {"included", "excluded", "unavailable", "pending"}
VALID_CODE_LEVELS = {"descriptive", "interpretive"}
VALID_CODE_STATUSES = {"draft", "active", "merged", "split", "retired"}
VALID_ANNOTATION_STATUSES = {"candidate", "accepted", "under_review", "rejected", "recoded"}
VALID_CODER_ROLES = {"human", "ai"}
VALID_ASSIGNMENT_MODES = {"primary", "repeat", "audit"}
VALID_REVIEW = {"not_required", "pending", "approved", "rejected", "revised"}
VALID_CALIBRATION_RESULTS = {"not_run", "passed", "failed", "not_applicable"}
VALID_CALIBRATION_DECISIONS = {
    "approved_for_bulk",
    "candidate_only",
    "revise_and_recalibrate",
    "human_coding",
    "not_applicable",
}
VALID_FINDING_TYPES = {"category", "theme", "pattern", "contrast", "negative_case", "finding"}
VALID_CLAIM_TYPES = {"description", "interpretation", "hypothesis"}
VALID_RELEASE_DECISIONS = {"release", "partial_release", "revise", "stop"}

EARLY_STATUSES = {"qualifying", "blocked", "not_applicable"}
CODEBOOK_STATUSES = {
    "pending_codebook_approval",
    "calibrating",
    "candidate_coding",
    "coding",
    "synthesizing",
    "pending_human_review",
    "complete",
    "partial",
}
CODING_STATUSES = {
    "candidate_coding",
    "coding",
    "synthesizing",
    "pending_human_review",
    "complete",
    "partial",
}
FINDING_STATUSES = {"synthesizing", "pending_human_review", "complete", "partial"}
PACKAGE_STATUSES = {"pending_human_review", "complete", "partial"}
RELEASE_STATUSES = {"complete", "partial"}

REQUIRED_GATES = {
    "method_and_scope",
    "corpus_and_access",
    "codebook_and_calibration",
    "interpretation_and_findings",
    "release_and_route",
}
REQUIRED_QUALITY_CHECKS = {
    "traceability",
    "coverage",
    "context",
    "code_drift",
    "regime_fit",
    "negative_cases",
    "cross_case_integrity",
    "machine_calibration",
    "ai_error_and_omission_audit",
    "privacy_and_quotation",
    "no_population_prevalence",
    "no_causal_claim",
    "final_human_review",
}
ALLOWED_ROUTE_ATOMS = {
    "011",
    "016",
    "017",
    "018",
    "019",
    "020",
    "026",
    "027",
    "028",
    "029",
    "034",
    "040",
    "041",
    "042",
    "043",
    "044",
    "045",
    "046",
    "049",
    "050",
    "051",
    "054",
    "055",
    "056",
    "058",
    "062",
    "080",
    "084",
    "088",
}
FORBIDDEN_CONTACT_KEYS = {
    "full_name",
    "legal_name",
    "email",
    "phone",
    "address",
    "contact_key",
    "identity_key",
    "passport",
    "raw_identity",
}
FORBIDDEN_CLAIM_KEYS = {
    "population_prevalence",
    "representative_sample",
    "causal_effect",
    "proven_cause",
    "synthetic_quote",
    "saturation_claim",
}


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def require_keys(obj: Any, keys: set[str], path: str, errors: list[str]) -> None:
    if not isinstance(obj, dict):
        errors.append(f"{path}: ожидается объект")
        return
    for key in sorted(keys):
        if key not in obj:
            errors.append(f"{path}.{key}: отсутствует обязательное поле")


def require_artifact(value: Any, artifact_id: str, schema_version: str, path: str, errors: list[str]) -> None:
    require_keys(value, {"artifact_id", "schema_version", "version"}, path, errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != artifact_id:
        errors.append(f"{path}.artifact_id: ожидается {artifact_id}")
    if str(value.get("schema_version", "")) != schema_version:
        errors.append(f"{path}.schema_version: ожидается {schema_version}")
    if not nonempty_string(value.get("version")):
        errors.append(f"{path}.version: требуется непустая строка")


def scan_forbidden(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            if lowered in FORBIDDEN_CONTACT_KEYS:
                errors.append(f"{path}.{key}: прямой идентификатор/контакт запрещён в переносимом пакете")
            if lowered in FORBIDDEN_CLAIM_KEYS:
                errors.append(f"{path}.{key}: запрещён необоснованный популяционный/причинный/синтетический вывод")
            scan_forbidden(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            scan_forbidden(child, f"{path}[{index}]", errors)


def validate_mode(value: Any, errors: list[str]) -> dict[str, Any]:
    required = {"code_origin", "meaning_level", "organization", "comparisons"}
    require_keys(value, required, "mode", errors)
    if not isinstance(value, dict):
        return {}
    if value.get("code_origin") not in VALID_CODE_ORIGINS:
        errors.append("mode.code_origin: неизвестное происхождение кодов")
    if value.get("meaning_level") not in VALID_MEANING_LEVELS:
        errors.append("mode.meaning_level: ожидается semantic или latent")
    if value.get("organization") not in VALID_ORGANIZATIONS:
        errors.append("mode.organization: неизвестная организация анализа")
    comparisons = value.get("comparisons")
    if not nonempty_list(comparisons):
        errors.append("mode.comparisons: требуется хотя бы один вид сравнения")
    elif any(item not in VALID_COMPARISONS for item in comparisons):
        errors.append("mode.comparisons: найден неизвестный вид сравнения")
    return value


def validate_art_001(value: Any, status: str, errors: list[str]) -> None:
    if value is None and status in EARLY_STATUSES:
        return
    required = {
        "id",
        "version",
        "target_atom",
        "research_questions",
        "intended_use",
        "expected_output",
        "sufficiency_criteria",
        "allowed_claim_scope",
        "owner",
    }
    require_keys(value, required, "art_001", errors)
    if not isinstance(value, dict):
        return
    if str(value.get("target_atom", "")).lstrip("0") != "78":
        errors.append("art_001.target_atom: должен указывать на 078")
    if not nonempty_list(value.get("research_questions")):
        errors.append("art_001.research_questions: нужен хотя бы один исследовательский вопрос")
    for key in ("id", "version", "intended_use", "expected_output", "sufficiency_criteria", "allowed_claim_scope", "owner"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_001.{key}: требуется непустая строка")


def validate_art_075(value: Any, mode: dict[str, Any], errors: list[str]) -> str | None:
    required = {
        "artifact_id",
        "schema_version",
        "version",
        "research_questions",
        "intended_use",
        "corpus_boundary",
        "case_definition",
        "analysis_unit",
        "coding_unit",
        "code_origin",
        "meaning_level",
        "organization",
        "comparisons",
        "negative_case_policy",
        "familiarization_plan",
        "calibration_plan",
        "quality_criteria",
        "human_checkpoints",
        "privacy_and_quotation_rules",
        "completion_criteria",
    }
    require_artifact(value, "АРТ-075", "0.2", "art_075", errors)
    require_keys(value, required, "art_075", errors)
    if not isinstance(value, dict):
        return None
    if not nonempty_list(value.get("research_questions")):
        errors.append("art_075.research_questions: нужен хотя бы один вопрос")
    for key in ("intended_use", "corpus_boundary", "case_definition", "analysis_unit", "coding_unit"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_075.{key}: требуется непустая строка")
    for key in ("code_origin", "meaning_level", "organization"):
        if mode and value.get(key) != mode.get(key):
            errors.append(f"art_075.{key}: не согласовано с mode.{key}")
    if mode and value.get("comparisons") != mode.get("comparisons"):
        errors.append("art_075.comparisons: не согласовано с mode.comparisons")
    for key in ("negative_case_policy", "familiarization_plan", "quality_criteria", "human_checkpoints", "completion_criteria"):
        if not value.get(key):
            errors.append(f"art_075.{key}: поле не должно быть пустым")
    return str(value.get("version", "")) or None


def validate_coverage(value: Any, path: str, coded_key: str, errors: list[str]) -> dict[str, int]:
    keys = {"declared_units", coded_key, "excluded_units", "unavailable_units", "pending_units"}
    require_keys(value, keys, path, errors)
    if not isinstance(value, dict):
        return {}
    result: dict[str, int] = {}
    for key in keys:
        number = value.get(key)
        if not isinstance(number, int) or number < 0:
            errors.append(f"{path}.{key}: ожидается неотрицательное целое")
        else:
            result[key] = number
    if len(result) == len(keys):
        total = result[coded_key] + result["excluded_units"] + result["unavailable_units"] + result["pending_units"]
        if result["declared_units"] != total:
            errors.append(f"{path}: сумма статусов {total} не равна declared_units {result['declared_units']}")
    return result


def validate_art_076(value: Any, errors: list[str], warnings: list[str]) -> tuple[str | None, set[str], set[str], dict[str, int]]:
    required = {"artifact_id", "schema_version", "version", "items", "coverage"}
    require_artifact(value, "АРТ-076", "0.1", "art_076", errors)
    require_keys(value, required, "art_076", errors)
    if not isinstance(value, dict):
        return None, set(), set(), {}
    items = value.get("items")
    if not isinstance(items, list) or not items:
        errors.append("art_076.items: требуется непустой список корпуса")
        items = []
    manifest_ids: set[str] = set()
    case_ids: set[str] = set()
    item_required = {
        "manifest_item_id",
        "source_type",
        "source_id",
        "source_version",
        "case_id",
        "analysis_unit",
        "coding_unit",
        "context",
        "language",
        "translation_provenance",
        "inclusion_status",
        "exclusion_reason",
        "rights",
        "source_ref",
        "quality_notes",
    }
    for index, item in enumerate(items):
        path = f"art_076.items[{index}]"
        require_keys(item, item_required, path, errors)
        if not isinstance(item, dict):
            continue
        manifest_id = item.get("manifest_item_id")
        if not nonempty_string(manifest_id):
            errors.append(f"{path}.manifest_item_id: требуется непустой ИД")
        elif manifest_id in manifest_ids:
            errors.append(f"{path}.manifest_item_id: дублирующийся ИД")
        else:
            manifest_ids.add(manifest_id)
        case_id = item.get("case_id")
        if not nonempty_string(case_id):
            errors.append(f"{path}.case_id: требуется псевдонимный ИД случая")
        else:
            case_ids.add(case_id)
        if item.get("inclusion_status") not in VALID_INCLUSION:
            errors.append(f"{path}.inclusion_status: неизвестный статус")
        if item.get("inclusion_status") != "included" and not nonempty_string(item.get("exclusion_reason")):
            errors.append(f"{path}.exclusion_reason: для исключения/недоступности/ожидания нужна причина")
        if item.get("inclusion_status") == "included" and not nonempty_string(item.get("source_ref")):
            errors.append(f"{path}.source_ref: включённая единица должна ссылаться на источник")
        if not item.get("rights"):
            errors.append(f"{path}.rights: правила использования не заданы")
        if not item.get("quality_notes"):
            warnings.append(f"{path}.quality_notes: качество/полнота не прокомментированы")
    coverage = validate_coverage(value.get("coverage"), "art_076.coverage", "processed_units", errors)
    if coverage and coverage.get("declared_units") != len(items):
        errors.append("art_076.coverage.declared_units: должно равняться числу элементов манифеста")
    return str(value.get("version", "")) or None, manifest_ids, case_ids, coverage


def validate_art_077(value: Any, spec_version: str | None, errors: list[str]) -> tuple[str | None, dict[str, set[str]]]:
    required = {
        "artifact_id",
        "schema_version",
        "version",
        "specification_version",
        "codes",
        "version_history",
        "recoding_decision",
    }
    require_artifact(value, "АРТ-077", "0.1", "art_077", errors)
    require_keys(value, required, "art_077", errors)
    if not isinstance(value, dict):
        return None, {}
    if spec_version and value.get("specification_version") != spec_version:
        errors.append("art_077.specification_version: не совпадает с АРТ-075")
    codes = value.get("codes")
    if not isinstance(codes, list) or not codes:
        errors.append("art_077.codes: требуется непустой список кодов")
        codes = []
    code_versions: dict[str, set[str]] = {}
    code_required = {
        "code_id",
        "code_version",
        "name",
        "definition",
        "level",
        "origin",
        "include_rules",
        "exclude_rules",
        "positive_examples",
        "boundary_examples",
        "status",
        "human_review_status",
    }
    for index, code in enumerate(codes):
        path = f"art_077.codes[{index}]"
        require_keys(code, code_required, path, errors)
        if not isinstance(code, dict):
            continue
        code_id = code.get("code_id")
        code_version = code.get("code_version")
        if not nonempty_string(code_id) or not nonempty_string(code_version):
            errors.append(f"{path}: code_id и code_version обязательны")
        else:
            versions = code_versions.setdefault(code_id, set())
            if code_version in versions:
                errors.append(f"{path}: дублирующаяся пара code_id/code_version")
            versions.add(code_version)
        if code.get("level") not in VALID_CODE_LEVELS:
            errors.append(f"{path}.level: неизвестный уровень")
        if code.get("origin") not in VALID_CODE_ORIGINS:
            errors.append(f"{path}.origin: неизвестное происхождение")
        if code.get("status") not in VALID_CODE_STATUSES:
            errors.append(f"{path}.status: неизвестный статус")
        if code.get("human_review_status") not in VALID_REVIEW:
            errors.append(f"{path}.human_review_status: неизвестный статус проверки")
        for key in ("name", "definition"):
            if not nonempty_string(code.get(key)):
                errors.append(f"{path}.{key}: требуется непустая строка")
        for key in ("include_rules", "exclude_rules", "positive_examples", "boundary_examples"):
            if not isinstance(code.get(key), list):
                errors.append(f"{path}.{key}: ожидается список")
    return str(value.get("version", "")) or None, code_versions


def validate_calibration(
    value: Any,
    organization: str | None,
    manifest_ids: set[str],
    codebook_version: str | None,
    errors: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    required = {
        "bulk_machine_coding_planned",
        "reference_subset_item_ids",
        "reference_annotation_ids",
        "criterion",
        "critical_error_classes",
        "model_version",
        "instruction_version",
        "codebook_version",
        "result",
        "human_decision",
    }
    require_keys(value, required, "calibration", errors)
    if not isinstance(value, dict):
        return {}
    planned = value.get("bulk_machine_coding_planned")
    if not isinstance(planned, bool):
        errors.append("calibration.bulk_machine_coding_planned: ожидается boolean")
    result = value.get("result")
    if not isinstance(result, dict) or result.get("status") not in VALID_CALIBRATION_RESULTS:
        errors.append("calibration.result.status: неизвестный результат")
        result_status = None
    else:
        result_status = result.get("status")
    decision = value.get("human_decision")
    if decision not in VALID_CALIBRATION_DECISIONS:
        errors.append("calibration.human_decision: неизвестное решение")
    if codebook_version and value.get("codebook_version") != codebook_version:
        errors.append("calibration.codebook_version: не совпадает с АРТ-077")
    reference_items = value.get("reference_subset_item_ids")
    if not isinstance(reference_items, list):
        errors.append("calibration.reference_subset_item_ids: ожидается список")
        reference_items = []
    unknown_items = set(reference_items) - manifest_ids
    if unknown_items:
        errors.append(f"calibration.reference_subset_item_ids: неизвестные элементы {sorted(unknown_items)}")
    if planned:
        if organization != "structured_coding":
            errors.append("calibration: массовое машинное кодирование разрешено только для structured_coding")
        if not reference_items:
            errors.append("calibration.reference_subset_item_ids: для массовой разметки нужен human reference subset")
        if not nonempty_list(value.get("reference_annotation_ids")):
            errors.append("calibration.reference_annotation_ids: нужны эталонные человеческие аннотации")
        if not value.get("criterion"):
            errors.append("calibration.criterion: критерий допуска должен быть задан заранее")
        if not nonempty_list(value.get("critical_error_classes")):
            errors.append("calibration.critical_error_classes: нужны классы критичных ошибок")
        for key in ("model_version", "instruction_version", "codebook_version"):
            if not nonempty_string(value.get(key)):
                errors.append(f"calibration.{key}: требуется точная версия")
        if decision == "approved_for_bulk" and result_status != "passed":
            errors.append("calibration: approved_for_bulk требует result.status=passed")
        if result_status == "failed" and decision == "approved_for_bulk":
            errors.append("calibration: непрошедшую калибровку нельзя допускать к массовой разметке")
        if len({item for item in reference_items if item}) == 1:
            warnings.append("calibration.reference_subset_item_ids: эталон содержит только одну единицу; проверить разнообразие")
    elif decision == "approved_for_bulk":
        errors.append("calibration: approved_for_bulk несовместимо с bulk_machine_coding_planned=false")
    return value


def validate_art_078(
    value: Any,
    manifest_version: str | None,
    codebook_version: str | None,
    manifest_ids: set[str],
    code_versions: dict[str, set[str]],
    calibration: dict[str, Any],
    status: str,
    errors: list[str],
    warnings: list[str],
) -> tuple[str | None, set[str], dict[str, Any]]:
    required = {
        "artifact_id",
        "schema_version",
        "version",
        "manifest_version",
        "codebook_version",
        "annotations",
        "coverage",
        "bulk_machine_coding",
        "audit",
    }
    require_artifact(value, "АРТ-078", "0.2", "art_078", errors)
    require_keys(value, required, "art_078", errors)
    if not isinstance(value, dict):
        return None, set(), {}
    if manifest_version and value.get("manifest_version") != manifest_version:
        errors.append("art_078.manifest_version: не совпадает с АРТ-076")
    if codebook_version and value.get("codebook_version") != codebook_version:
        errors.append("art_078.codebook_version: не совпадает с АРТ-077")
    annotations = value.get("annotations")
    if not isinstance(annotations, list):
        errors.append("art_078.annotations: ожидается список")
        annotations = []
    if status in {"coding", "synthesizing", "pending_human_review", "complete", "partial"} and not annotations:
        errors.append("art_078.annotations: для текущего статуса нужен непустой слой кодирования")
    annotation_ids: set[str] = set()
    annotation_required = {
        "annotation_id",
        "manifest_item_id",
        "source_locator",
        "code_id",
        "code_version",
        "context_note",
        "coder_role",
        "assignment_mode",
        "analytic_memo",
        "ambiguity",
        "alternative_code_ids",
        "status",
        "negative_case",
        "model_version",
        "instruction_version",
        "calibration_status",
        "in_reference_subset",
        "human_review_status",
        "audit_result",
    }
    for index, annotation in enumerate(annotations):
        path = f"art_078.annotations[{index}]"
        require_keys(annotation, annotation_required, path, errors)
        if not isinstance(annotation, dict):
            continue
        annotation_id = annotation.get("annotation_id")
        if not nonempty_string(annotation_id):
            errors.append(f"{path}.annotation_id: требуется непустой ИД")
        elif annotation_id in annotation_ids:
            errors.append(f"{path}.annotation_id: дублирующийся ИД")
        else:
            annotation_ids.add(annotation_id)
        if annotation.get("manifest_item_id") not in manifest_ids:
            errors.append(f"{path}.manifest_item_id: неизвестный элемент АРТ-076")
        code_id = annotation.get("code_id")
        code_version = annotation.get("code_version")
        if code_id not in code_versions or code_version not in code_versions.get(code_id, set()):
            errors.append(f"{path}: неизвестная пара code_id/code_version")
        if not nonempty_string(annotation.get("source_locator")):
            errors.append(f"{path}.source_locator: нужна точная ссылка на первичный фрагмент")
        if annotation.get("coder_role") not in VALID_CODER_ROLES:
            errors.append(f"{path}.coder_role: ожидается human или ai")
        if annotation.get("assignment_mode") not in VALID_ASSIGNMENT_MODES:
            errors.append(f"{path}.assignment_mode: неизвестный режим назначения")
        if annotation.get("status") not in VALID_ANNOTATION_STATUSES:
            errors.append(f"{path}.status: неизвестный статус")
        if annotation.get("human_review_status") not in VALID_REVIEW:
            errors.append(f"{path}.human_review_status: неизвестный статус проверки")
        if not isinstance(annotation.get("alternative_code_ids"), list):
            errors.append(f"{path}.alternative_code_ids: ожидается список")
        if annotation.get("coder_role") == "ai":
            if not nonempty_string(annotation.get("model_version")) or not nonempty_string(annotation.get("instruction_version")):
                errors.append(f"{path}: ИИ-аннотация должна хранить версии модели и инструкции")
            if annotation.get("status") == "accepted":
                calibrated = calibration.get("result", {}).get("status") == "passed" and calibration.get("human_decision") == "approved_for_bulk"
                human_approved = annotation.get("human_review_status") == "approved"
                if not calibrated and not human_approved:
                    errors.append(f"{path}: принятую ИИ-аннотацию должна покрывать калибровка или человеческая проверка")
    bulk = value.get("bulk_machine_coding")
    if not isinstance(bulk, bool):
        errors.append("art_078.bulk_machine_coding: ожидается boolean")
    elif bulk:
        if calibration.get("result", {}).get("status") != "passed" or calibration.get("human_decision") != "approved_for_bulk":
            errors.append("art_078.bulk_machine_coding: массовая разметка требует пройденной и одобренной калибровки")
    coverage = validate_coverage(value.get("coverage"), "art_078.coverage", "coded_units", errors)
    audit = value.get("audit")
    audit_required = {
        "accepted_sample_checked",
        "disputed_checked",
        "unannotated_sample_checked",
        "source_trace_checked",
        "missed_code_review",
        "error_classes",
    }
    require_keys(audit, audit_required, "art_078.audit", errors)
    if isinstance(audit, dict):
        for key in ("accepted_sample_checked", "disputed_checked", "unannotated_sample_checked", "source_trace_checked", "missed_code_review"):
            if not isinstance(audit.get(key), bool):
                errors.append(f"art_078.audit.{key}: ожидается boolean")
        if bulk and not all(audit.get(key) is True for key in ("accepted_sample_checked", "unannotated_sample_checked", "source_trace_checked", "missed_code_review")):
            errors.append("art_078.audit: массовая разметка требует аудита принятых кодов, пропусков и source trace")
        if not isinstance(audit.get("error_classes"), list):
            errors.append("art_078.audit.error_classes: ожидается список")
    reference_annotations = set(calibration.get("reference_annotation_ids", []))
    unknown_reference_annotations = reference_annotations - annotation_ids
    if unknown_reference_annotations:
        errors.append(f"calibration.reference_annotation_ids: неизвестные аннотации {sorted(unknown_reference_annotations)}")
    if coverage and status == "complete" and coverage.get("pending_units", 0) > 0:
        errors.append("art_078.coverage.pending_units: complete не допускает ожидающие единицы")
    if bulk and not any(isinstance(a, dict) and a.get("coder_role") == "ai" for a in annotations):
        warnings.append("art_078.bulk_machine_coding=true, но ИИ-аннотации отсутствуют")
    return str(value.get("version", "")) or None, annotation_ids, audit if isinstance(audit, dict) else {}


def validate_art_079(
    value: Any,
    code_versions: dict[str, set[str]],
    annotation_ids: set[str],
    case_ids: set[str],
    mode: dict[str, Any],
    status: str,
    errors: list[str],
    warnings: list[str],
) -> tuple[str | None, set[str], set[str]]:
    required = {"artifact_id", "schema_version", "version", "findings"}
    require_artifact(value, "АРТ-079", "0.1", "art_079", errors)
    require_keys(value, required, "art_079", errors)
    if not isinstance(value, dict):
        return None, set(), set()
    findings = value.get("findings")
    if not isinstance(findings, list) or not findings:
        errors.append("art_079.findings: требуется непустой список")
        findings = []
    finding_ids: set[str] = set()
    negative_finding_ids: set[str] = set()
    finding_required = {
        "finding_id",
        "finding_version",
        "type",
        "title",
        "central_idea",
        "code_ids",
        "annotation_ids",
        "supporting_case_ids",
        "contradicting_case_ids",
        "boundaries",
        "within_case_notes",
        "cross_case_notes",
        "alternative_readings",
        "meaning_level",
        "claim_type",
        "evidence_strength",
        "cannot_claim",
        "human_review_status",
        "next_validation_route",
    }
    for index, finding in enumerate(findings):
        path = f"art_079.findings[{index}]"
        require_keys(finding, finding_required, path, errors)
        if not isinstance(finding, dict):
            continue
        finding_id = finding.get("finding_id")
        if not nonempty_string(finding_id):
            errors.append(f"{path}.finding_id: требуется непустой ИД")
        elif finding_id in finding_ids:
            errors.append(f"{path}.finding_id: дублирующийся ИД")
        else:
            finding_ids.add(finding_id)
        if finding.get("type") not in VALID_FINDING_TYPES:
            errors.append(f"{path}.type: неизвестный тип")
        elif finding.get("type") == "negative_case":
            negative_finding_ids.add(str(finding_id))
        for key in ("title", "central_idea", "evidence_strength"):
            if not nonempty_string(finding.get(key)):
                errors.append(f"{path}.{key}: требуется непустая строка")
        unknown_codes = set(finding.get("code_ids", [])) - set(code_versions)
        if unknown_codes:
            errors.append(f"{path}.code_ids: неизвестные коды {sorted(unknown_codes)}")
        finding_annotations = finding.get("annotation_ids")
        if not nonempty_list(finding_annotations):
            errors.append(f"{path}.annotation_ids: нужна доказательная ссылка")
        else:
            unknown_annotations = set(finding_annotations) - annotation_ids
            if unknown_annotations:
                errors.append(f"{path}.annotation_ids: неизвестные аннотации {sorted(unknown_annotations)}")
        supporting_cases = finding.get("supporting_case_ids")
        if not nonempty_list(supporting_cases):
            errors.append(f"{path}.supporting_case_ids: нужен хотя бы один поддерживающий случай")
        else:
            unknown_cases = set(supporting_cases) - case_ids
            if unknown_cases:
                errors.append(f"{path}.supporting_case_ids: неизвестные случаи {sorted(unknown_cases)}")
        contradicting_cases = finding.get("contradicting_case_ids")
        if not isinstance(contradicting_cases, list):
            errors.append(f"{path}.contradicting_case_ids: ожидается список")
        else:
            unknown_cases = set(contradicting_cases) - case_ids
            if unknown_cases:
                errors.append(f"{path}.contradicting_case_ids: неизвестные случаи {sorted(unknown_cases)}")
        if finding.get("meaning_level") not in VALID_MEANING_LEVELS:
            errors.append(f"{path}.meaning_level: неизвестный уровень")
        if finding.get("claim_type") not in VALID_CLAIM_TYPES:
            errors.append(f"{path}.claim_type: допускаются только description/interpretation/hypothesis")
        if finding.get("human_review_status") not in VALID_REVIEW:
            errors.append(f"{path}.human_review_status: неизвестный статус")
        if not isinstance(finding.get("cannot_claim"), list) or not finding.get("cannot_claim"):
            errors.append(f"{path}.cannot_claim: нужно явно указать границы утверждения")
        if not isinstance(finding.get("alternative_readings"), list):
            errors.append(f"{path}.alternative_readings: ожидается список")
        human_required = (
            finding.get("meaning_level") == "latent"
            or finding.get("claim_type") == "interpretation"
            or mode.get("organization") == "reflexive_thematic"
        )
        if status == "complete" and human_required and finding.get("human_review_status") != "approved":
            errors.append(f"{path}: интерпретативный/латентный вывод complete требует человеческого утверждения")
    if not negative_finding_ids:
        warnings.append("art_079.findings: нет отдельной записи negative_case; подтвердить, что поиск выполнен и результат отражён")
    return str(value.get("version", "")) or None, finding_ids, negative_finding_ids


def validate_art_080(
    value: Any,
    versions: dict[str, str | None],
    finding_ids: set[str],
    negative_finding_ids: set[str],
    status: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    required = {
        "artifact_id",
        "schema_version",
        "version",
        "specification_version",
        "manifest_version",
        "codebook_version",
        "coding_layer_version",
        "findings_version",
        "coverage_summary",
        "calibration_summary",
        "audit_summary",
        "key_finding_ids",
        "negative_case_ids",
        "quality_checks",
        "limitations",
        "not_studied",
        "unresolved_contradictions",
        "human_decision",
        "next_routes",
    }
    require_artifact(value, "АРТ-080", "0.2", "art_080", errors)
    require_keys(value, required, "art_080", errors)
    if not isinstance(value, dict):
        return
    mapping = {
        "specification_version": "art_075",
        "manifest_version": "art_076",
        "codebook_version": "art_077",
        "coding_layer_version": "art_078",
        "findings_version": "art_079",
    }
    for field, version_key in mapping.items():
        if versions.get(version_key) and value.get(field) != versions[version_key]:
            errors.append(f"art_080.{field}: не совпадает с {version_key}")
    key_findings = value.get("key_finding_ids")
    if not nonempty_list(key_findings):
        errors.append("art_080.key_finding_ids: нужен хотя бы один ключевой вывод")
    else:
        unknown = set(key_findings) - finding_ids
        if unknown:
            errors.append(f"art_080.key_finding_ids: неизвестные выводы {sorted(unknown)}")
    listed_negative = value.get("negative_case_ids")
    if not isinstance(listed_negative, list):
        errors.append("art_080.negative_case_ids: ожидается список")
    else:
        unknown = set(listed_negative) - finding_ids
        if unknown:
            errors.append(f"art_080.negative_case_ids: неизвестные записи {sorted(unknown)}")
        if negative_finding_ids - set(listed_negative):
            warnings.append("art_080.negative_case_ids: не все negative_case из АРТ-079 включены")
    checks = value.get("quality_checks")
    require_keys(checks, REQUIRED_QUALITY_CHECKS, "art_080.quality_checks", errors)
    if isinstance(checks, dict):
        for key in REQUIRED_QUALITY_CHECKS:
            if not isinstance(checks.get(key), bool):
                errors.append(f"art_080.quality_checks.{key}: ожидается boolean")
        if status == "complete":
            failed = sorted(key for key in REQUIRED_QUALITY_CHECKS if checks.get(key) is not True)
            if failed:
                errors.append(f"art_080.quality_checks: complete требует успешных проверок {failed}")
    decision = value.get("human_decision")
    if decision not in VALID_RELEASE_DECISIONS:
        errors.append("art_080.human_decision: неизвестное решение")
    if status == "complete" and decision != "release":
        errors.append("art_080.human_decision: complete требует release")
    if status == "partial" and decision not in {"partial_release", "stop"}:
        errors.append("art_080.human_decision: partial требует partial_release или stop")
    if not isinstance(value.get("limitations"), list):
        errors.append("art_080.limitations: ожидается список")
    if not isinstance(value.get("unresolved_contradictions"), list):
        errors.append("art_080.unresolved_contradictions: ожидается список")
    if not isinstance(value.get("next_routes"), list):
        errors.append("art_080.next_routes: ожидается список")


def validate_gates(value: Any, status: str, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(value, list):
        errors.append("human_gates: ожидается список")
        return
    approved: set[str] = set()
    seen: set[str] = set()
    for index, gate in enumerate(value):
        path = f"human_gates[{index}]"
        require_keys(gate, {"gate", "status", "decided_by", "decided_at", "notes"}, path, errors)
        if not isinstance(gate, dict):
            continue
        name = gate.get("gate")
        if name in seen:
            warnings.append(f"{path}.gate: повторная запись контрольной точки; проверить версии")
        seen.add(str(name))
        if gate.get("status") == "approved":
            approved.add(str(name))
            if not nonempty_string(gate.get("decided_by")) or not nonempty_string(gate.get("decided_at")):
                errors.append(f"{path}: утверждение должно иметь человека и дату")
    if status == "complete":
        missing = REQUIRED_GATES - approved
        if missing:
            errors.append(f"human_gates: для complete не утверждены {sorted(missing)}")
    if status == "partial" and "release_and_route" not in approved:
        errors.append("human_gates: partial требует утверждённую release_and_route")


def validate_routing(value: Any, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(value, list):
        errors.append("routing: ожидается список")
        return
    for index, route in enumerate(value):
        path = f"routing[{index}]"
        require_keys(route, {"target_atom", "reason", "artifacts", "limitations", "status"}, path, errors)
        if not isinstance(route, dict):
            continue
        target = str(route.get("target_atom", "")).zfill(3)
        if target not in ALLOWED_ROUTE_ATOMS:
            warnings.append(f"{path}.target_atom: нестандартный маршрут {target}; требуется обоснование через 016")
        if not nonempty_string(route.get("reason")):
            errors.append(f"{path}.reason: требуется основание")
        if not nonempty_list(route.get("artifacts")):
            errors.append(f"{path}.artifacts: нужен передаваемый артефакт")
        if not isinstance(route.get("limitations"), list):
            errors.append(f"{path}.limitations: ожидается список")
    if not value:
        warnings.append("routing: следующий маршрут не задан")


def validate_package(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["корень JSON: ожидается объект"], warnings

    top_required = {
        "atom_id",
        "card_version",
        "status",
        "profile",
        "mode",
        "art_001",
        "art_075",
        "art_076",
        "art_077",
        "calibration",
        "art_078",
        "art_079",
        "art_080",
        "human_gates",
        "limitations",
        "routing",
    }
    require_keys(data, top_required, "root", errors)
    if str(data.get("atom_id", "")).lstrip("0") != "78":
        errors.append("atom_id: ожидается 078")
    if str(data.get("card_version", "")) != "0.4":
        errors.append("card_version: ожидается 0.4")
    status = data.get("status")
    if status not in VALID_STATUSES:
        errors.append("status: неизвестный статус")
        status = "blocked"
    if data.get("profile") not in VALID_PROFILES:
        errors.append("profile: неизвестный профиль")
    mode = validate_mode(data.get("mode"), errors)
    validate_art_001(data.get("art_001"), status, errors)

    spec_version: str | None = None
    manifest_version: str | None = None
    manifest_ids: set[str] = set()
    case_ids: set[str] = set()
    codebook_version: str | None = None
    code_versions: dict[str, set[str]] = {}
    calibration: dict[str, Any] = {}
    coding_version: str | None = None
    annotation_ids: set[str] = set()
    findings_version: str | None = None
    finding_ids: set[str] = set()
    negative_finding_ids: set[str] = set()

    if status not in EARLY_STATUSES or data.get("art_075") is not None:
        spec_version = validate_art_075(data.get("art_075"), mode, errors)
        manifest_version, manifest_ids, case_ids, _ = validate_art_076(data.get("art_076"), errors, warnings)

    if status in CODEBOOK_STATUSES or data.get("art_077") is not None:
        codebook_version, code_versions = validate_art_077(data.get("art_077"), spec_version, errors)

    if status in {"calibrating", "candidate_coding", "coding", "synthesizing", "pending_human_review", "complete", "partial"} or data.get("calibration") is not None:
        calibration = validate_calibration(
            data.get("calibration"),
            mode.get("organization"),
            manifest_ids,
            codebook_version,
            errors,
            warnings,
        )

    if status in CODING_STATUSES or data.get("art_078") is not None:
        coding_version, annotation_ids, _ = validate_art_078(
            data.get("art_078"),
            manifest_version,
            codebook_version,
            manifest_ids,
            code_versions,
            calibration,
            status,
            errors,
            warnings,
        )

    if status in FINDING_STATUSES or data.get("art_079") is not None:
        findings_version, finding_ids, negative_finding_ids = validate_art_079(
            data.get("art_079"),
            code_versions,
            annotation_ids,
            case_ids,
            mode,
            status,
            errors,
            warnings,
        )

    if status in PACKAGE_STATUSES or data.get("art_080") is not None:
        validate_art_080(
            data.get("art_080"),
            {
                "art_075": spec_version,
                "art_076": manifest_version,
                "art_077": codebook_version,
                "art_078": coding_version,
                "art_079": findings_version,
            },
            finding_ids,
            negative_finding_ids,
            status,
            errors,
            warnings,
        )

    validate_gates(data.get("human_gates"), status, errors, warnings)
    validate_routing(data.get("routing"), errors, warnings)
    if not isinstance(data.get("limitations"), list):
        errors.append("limitations: ожидается список")
    elif status == "partial" and not data.get("limitations"):
        errors.append("limitations: partial требует явных ограничений")

    if status == "not_applicable" and not data.get("routing"):
        errors.append("routing: not_applicable требует адресного альтернативного маршрута")
    if status == "blocked" and not data.get("limitations"):
        warnings.append("limitations: blocked должен объяснять блокировку и действие для продолжения")

    scan_forbidden(data, "root", errors)
    return errors, warnings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМА-078")
    parser.add_argument("path", type=Path, help="Путь к JSON-файлу")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        data = json.loads(args.path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: файл не найден: {args.path}")
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: некорректный JSON: {exc}")
        return 2

    errors, warnings = validate_package(data)
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"FAIL: ошибок {len(errors)}, предупреждений {len(warnings)}")
        return 1
    print(f"OK: пакет АТОМА-078 прошёл проверку; предупреждений {len(warnings)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
