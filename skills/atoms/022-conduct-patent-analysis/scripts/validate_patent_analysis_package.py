#!/usr/bin/env python3
"""Validate a machine-readable ATOM-022 patent-analysis package.

This validator checks structure, mode-specific contracts, cross-references,
human gates, and the explicit legal boundary. It does not assess patent-search
completeness or make legal judgments.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUS = {
    "blocked_inputs",
    "blocked_access",
    "scope_change_required",
    "not_applicable",
    "partial",
    "pending_human_approval",
    "pending_specialist_review",
    "complete",
}
ALLOWED_MODES = {"patent_landscape", "prior_art", "preliminary_fto", "combined"}
ALLOWED_PROFILES = {
    "standalone",
    "pb002_quarterly_trends",
    "pb003_innovation_potential",
    "from_atom_021",
    "rebuild",
}
ALLOWED_APPLICABILITY = {"applicable", "not_applicable"}
ALLOWED_MAPPING = {"explicit", "partial", "absent", "ambiguous"}
ALLOWED_CONCLUSION_TYPES = {"patent_fact", "analytical_interpretation", "legal_question"}
REQUIRED_ARTIFACTS = {"ART-004", "ART-005", "ART-008", "ART-009", "ART-010"}
QUALITY_FLAGS = {
    "search_reproducible",
    "terminology_and_classification_combined",
    "family_definition_recorded",
    "documents_traceable",
    "dates_distinguished",
    "status_officially_checked_when_material",
    "facts_interpretations_legal_questions_separated",
    "limitations_visible",
    "sensitivity_checked",
}
STOP_FLAGS = {
    "search_fields_covered",
    "classification_search_used",
    "relational_expansion_used",
    "diminishing_returns_observed",
    "residual_gaps_documented",
    "no_findings_not_treated_as_absence",
}
TERMINAL_WITH_RESULTS = {"partial", "pending_human_approval", "pending_specialist_review", "complete"}
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T.*)?$")


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_mapping(container: dict[str, Any], key: str, path: str, errors: list[str]) -> dict[str, Any]:
    value = container.get(key)
    if not isinstance(value, dict):
        errors.append(f"{path}.{key}: требуется объект")
        return {}
    return value


def require_list(container: dict[str, Any], key: str, path: str, errors: list[str]) -> list[Any]:
    value = container.get(key)
    if not isinstance(value, list):
        errors.append(f"{path}.{key}: требуется массив")
        return []
    return value


def require_text(container: dict[str, Any], key: str, path: str, errors: list[str]) -> str:
    value = container.get(key)
    if not is_nonempty_string(value):
        errors.append(f"{path}.{key}: требуется непустая строка")
        return ""
    return str(value)


def validate_date(value: Any, path: str, errors: list[str]) -> None:
    if not is_nonempty_string(value) or not ISO_DATE.match(str(value)):
        errors.append(f"{path}: ожидается дата YYYY-MM-DD или ISO datetime")


def validate_artifact_slot(
    artifacts: dict[str, Any], artifact_id: str, errors: list[str]
) -> dict[str, Any]:
    slot = artifacts.get(artifact_id)
    if not isinstance(slot, dict):
        errors.append(f"artifacts.{artifact_id}: отсутствует обязательный слот")
        return {}
    applicability = slot.get("applicability")
    if applicability not in ALLOWED_APPLICABILITY:
        errors.append(
            f"artifacts.{artifact_id}.applicability: допустимо {sorted(ALLOWED_APPLICABILITY)}"
        )
    if applicability == "not_applicable":
        if not is_nonempty_string(slot.get("reason")):
            errors.append(f"artifacts.{artifact_id}.reason: требуется при not_applicable")
        records = slot.get("records", [])
        if records not in ([], None):
            errors.append(f"artifacts.{artifact_id}.records: при not_applicable должен быть пустым")
    return slot


def validate_search_records(records: Any, errors: list[str], warnings: list[str]) -> set[str]:
    if not isinstance(records, list):
        errors.append("artifacts.ART-005.records: требуется массив")
        return set()
    ids: set[str] = set()
    required = {"search_id", "iteration", "run_at", "database", "database_role", "exact_query"}
    for index, record in enumerate(records):
        path = f"artifacts.ART-005.records[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{path}: требуется объект")
            continue
        for key in required:
            if key not in record or record[key] in (None, ""):
                errors.append(f"{path}.{key}: обязательное поле")
        search_id = record.get("search_id")
        if is_nonempty_string(search_id):
            if search_id in ids:
                errors.append(f"{path}.search_id: дубликат {search_id}")
            ids.add(search_id)
        run_at = record.get("run_at")
        if run_at is not None and (not is_nonempty_string(run_at) or not ISO_DATE.match(str(run_at))):
            warnings.append(f"{path}.run_at: желательно ISO YYYY-MM-DD/ISO datetime")
        if record.get("database_role") == "official_status" and not record.get("jurisdiction_filters"):
            warnings.append(f"{path}: official_status без jurisdiction_filters")
    return ids


def validate_family_records(
    records: Any,
    mode: str,
    scope: dict[str, Any],
    search_ids: set[str],
    errors: list[str],
    warnings: list[str],
) -> tuple[set[str], set[str], int]:
    if not isinstance(records, list):
        errors.append("artifacts.ART-008.records: требуется массив")
        return set(), set(), 0
    family_ids: set[str] = set()
    document_ids: set[str] = set()
    official_status_count = 0
    allowed_jurisdictions = set(scope.get("jurisdictions") or [])
    for index, family in enumerate(records):
        path = f"artifacts.ART-008.records[{index}]"
        if not isinstance(family, dict):
            errors.append(f"{path}: требуется объект")
            continue
        for key in ("family_id", "family_definition", "representative_publication", "title"):
            if not is_nonempty_string(family.get(key)):
                errors.append(f"{path}.{key}: обязательная непустая строка")
        family_id = family.get("family_id")
        if is_nonempty_string(family_id):
            if family_id in family_ids:
                errors.append(f"{path}.family_id: дубликат {family_id}")
            family_ids.add(str(family_id))
        for search_id in family.get("source_search_ids") or []:
            if search_id not in search_ids:
                warnings.append(f"{path}.source_search_ids: неизвестный search_id {search_id}")
        documents = family.get("documents")
        if not isinstance(documents, list) or not documents:
            errors.append(f"{path}.documents: требуется непустой массив")
            continue
        for doc_index, document in enumerate(documents):
            doc_path = f"{path}.documents[{doc_index}]"
            if not isinstance(document, dict):
                errors.append(f"{doc_path}: требуется объект")
                continue
            for key in ("document_id", "publication_number", "jurisdiction", "document_type", "official_url"):
                if not is_nonempty_string(document.get(key)):
                    errors.append(f"{doc_path}.{key}: обязательная непустая строка")
            document_id = document.get("document_id")
            if is_nonempty_string(document_id):
                if document_id in document_ids:
                    errors.append(f"{doc_path}.document_id: дубликат {document_id}")
                document_ids.add(str(document_id))
            if mode in {"preliminary_fto", "combined"}:
                jurisdiction = document.get("jurisdiction")
                if allowed_jurisdictions and jurisdiction not in allowed_jurisdictions:
                    continue
                if document.get("status_source_type") == "official" and is_nonempty_string(
                    document.get("status_as_of")
                ):
                    official_status_count += 1
                if document.get("pending_claims") is True and document.get("claims_basis") in (None, "not_reviewed"):
                    warnings.append(f"{doc_path}: pending claims без зафиксированной базы формулы")
    return family_ids, document_ids, official_status_count


def validate_mapping_records(
    records: Any,
    expected_modes: set[str],
    family_ids: set[str],
    document_ids: set[str],
    errors: list[str],
    warnings: list[str],
) -> None:
    if not isinstance(records, list):
        errors.append("artifacts.ART-009.records: требуется массив")
        return
    ids: set[str] = set()
    for index, record in enumerate(records):
        path = f"artifacts.ART-009.records[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{path}: требуется объект")
            continue
        for key in (
            "mapping_id",
            "feature_id",
            "feature_text",
            "family_id",
            "document_id",
            "mode",
            "claim_or_disclosure_location",
            "mapping_status",
            "source_ref",
        ):
            if not is_nonempty_string(record.get(key)):
                errors.append(f"{path}.{key}: обязательная непустая строка")
        mapping_id = record.get("mapping_id")
        if is_nonempty_string(mapping_id):
            if mapping_id in ids:
                errors.append(f"{path}.mapping_id: дубликат {mapping_id}")
            ids.add(str(mapping_id))
        if record.get("mapping_status") not in ALLOWED_MAPPING:
            errors.append(f"{path}.mapping_status: допустимо {sorted(ALLOWED_MAPPING)}")
        if record.get("mode") not in expected_modes:
            errors.append(f"{path}.mode: не соответствует заявленным режимам {sorted(expected_modes)}")
        if record.get("family_id") not in family_ids:
            errors.append(f"{path}.family_id: нет ссылки на АРТ-008")
        if record.get("document_id") not in document_ids:
            errors.append(f"{path}.document_id: нет ссылки на документ АРТ-008")
        if record.get("mapping_status") == "ambiguous" and record.get("requires_specialist_review") is not True:
            warnings.append(f"{path}: ambiguous без requires_specialist_review=true")


def validate_art010(content: Any, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(content, dict):
        errors.append("artifacts.ART-010.content: требуется объект")
        return
    required = {
        "passport",
        "search_strategy",
        "corpus_characteristics",
        "artifact_refs",
        "mode_findings",
        "conclusions",
        "sensitivity",
        "limitations",
        "unknowns",
        "open_questions",
        "human_gates",
        "handoff",
        "legal_boundary",
    }
    for key in required:
        if key not in content:
            errors.append(f"artifacts.ART-010.content.{key}: обязательный раздел")
    conclusions = content.get("conclusions")
    if isinstance(conclusions, list):
        for index, conclusion in enumerate(conclusions):
            path = f"artifacts.ART-010.content.conclusions[{index}]"
            if not isinstance(conclusion, dict):
                errors.append(f"{path}: требуется объект")
                continue
            if conclusion.get("type") not in ALLOWED_CONCLUSION_TYPES:
                errors.append(f"{path}.type: допустимо {sorted(ALLOWED_CONCLUSION_TYPES)}")
            text = str(conclusion.get("text") or "").lower()
            forbidden = (
                "патентоспособность подтверждена",
                "свобода действий подтверждена",
                "не нарушает чужих прав",
                "freedom to operate confirmed",
            )
            if any(phrase in text for phrase in forbidden):
                errors.append(f"{path}.text: обнаружена формулировка юридического заключения")
    else:
        errors.append("artifacts.ART-010.content.conclusions: требуется массив")
    embedded_legal = content.get("legal_boundary")
    if isinstance(embedded_legal, dict):
        if embedded_legal.get("legal_conclusion_produced") is not False:
            errors.append(
                "artifacts.ART-010.content.legal_boundary.legal_conclusion_produced: должно быть false"
            )
        if not is_nonempty_string(embedded_legal.get("disclaimer")):
            errors.append("artifacts.ART-010.content.legal_boundary.disclaimer: требуется явная граница")
    if content.get("limitations") == []:
        warnings.append("artifacts.ART-010.content.limitations: пусто; для открытого поиска это необычно")


def validate_package(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["Корень JSON должен быть объектом"], warnings

    if data.get("schema_version") != "0.1":
        errors.append("schema_version: ожидается 0.1")
    if data.get("atom_id") != "022":
        errors.append("atom_id: ожидается 022")
    if data.get("atom_card_version") != "0.3":
        errors.append("atom_card_version: ожидается 0.3")
    require_text(data, "package_id", "root", errors)
    require_text(data, "package_version", "root", errors)

    status = data.get("status")
    if status not in ALLOWED_STATUS:
        errors.append(f"status: допустимо {sorted(ALLOWED_STATUS)}")
    mode = data.get("mode")
    if mode not in ALLOWED_MODES:
        errors.append(f"mode: допустимо {sorted(ALLOWED_MODES)}")
    profile = data.get("execution_profile")
    if profile not in ALLOWED_PROFILES:
        errors.append(f"execution_profile: допустимо {sorted(ALLOWED_PROFILES)}")

    submodes = data.get("submodes", [])
    expected_modes: set[str] = {str(mode)} if mode in ALLOWED_MODES and mode != "combined" else set()
    if mode == "combined":
        if not isinstance(submodes, list) or len(submodes) < 2:
            errors.append("submodes: для combined требуется минимум два режима")
        else:
            expected_modes = {str(item) for item in submodes}
            invalid = expected_modes - (ALLOWED_MODES - {"combined"})
            if invalid:
                errors.append(f"submodes: недопустимые значения {sorted(invalid)}")

    research_task = require_mapping(data, "research_task", "root", errors)
    scope = require_mapping(data, "scope", "root", errors)
    if status not in {"not_applicable", "blocked_inputs"}:
        for key in ("artifact_id", "artifact_version", "target_atom", "technical_object", "purpose", "dependent_decision", "owner"):
            require_text(research_task, key, "research_task", errors)
        if research_task.get("target_atom") not in (None, "022"):
            errors.append("research_task.target_atom: ожидается 022")

    if mode == "patent_landscape" and status not in {"not_applicable", "blocked_inputs"}:
        require_text(scope, "technical_boundaries", "scope", errors)
        period = require_mapping(scope, "period", "scope", errors)
        if period:
            validate_date(period.get("from"), "scope.period.from", errors)
            validate_date(period.get("to"), "scope.period.to", errors)
        require_text(scope, "analysis_unit", "scope", errors)
        require_text(scope, "family_definition", "scope", errors)
    if mode == "prior_art" and status not in {"not_applicable", "blocked_inputs"}:
        features = require_list(scope, "essential_features", "scope", errors)
        if not features:
            errors.append("scope.essential_features: требуется минимум один признак")
        validate_date(scope.get("critical_date"), "scope.critical_date", errors)
    if mode == "preliminary_fto" and status not in {"not_applicable", "blocked_inputs"}:
        require_text(scope, "concrete_product_or_process", "scope", errors)
        jurisdictions = require_list(scope, "jurisdictions", "scope", errors)
        if not jurisdictions:
            errors.append("scope.jurisdictions: требуется минимум одна юрисдикция")
        if not is_nonempty_string(scope.get("status_as_of")) and not is_nonempty_string(scope.get("time_horizon")):
            errors.append("scope: для preliminary_fto требуется status_as_of или time_horizon")
        if scope.get("status_as_of") is not None:
            validate_date(scope.get("status_as_of"), "scope.status_as_of", errors)
    if mode == "combined" and status not in {"not_applicable", "blocked_inputs"}:
        submode_scopes = require_mapping(scope, "submode_scopes", "scope", errors)
        for submode in sorted(expected_modes):
            sub_scope = submode_scopes.get(submode)
            path = f"scope.submode_scopes.{submode}"
            if not isinstance(sub_scope, dict):
                errors.append(f"{path}: требуется объект режимной области")
                continue
            if submode == "patent_landscape":
                require_text(sub_scope, "technical_boundaries", path, errors)
                period = require_mapping(sub_scope, "period", path, errors)
                if period:
                    validate_date(period.get("from"), f"{path}.period.from", errors)
                    validate_date(period.get("to"), f"{path}.period.to", errors)
                require_text(sub_scope, "analysis_unit", path, errors)
                require_text(sub_scope, "family_definition", path, errors)
            elif submode == "prior_art":
                features = require_list(sub_scope, "essential_features", path, errors)
                if not features:
                    errors.append(f"{path}.essential_features: требуется минимум один признак")
                validate_date(sub_scope.get("critical_date"), f"{path}.critical_date", errors)
            elif submode == "preliminary_fto":
                require_text(sub_scope, "concrete_product_or_process", path, errors)
                jurisdictions = require_list(sub_scope, "jurisdictions", path, errors)
                if not jurisdictions:
                    errors.append(f"{path}.jurisdictions: требуется минимум одна юрисдикция")
                if not is_nonempty_string(sub_scope.get("status_as_of")) and not is_nonempty_string(
                    sub_scope.get("time_horizon")
                ):
                    errors.append(f"{path}: требуется status_as_of или time_horizon")

    artifacts = require_mapping(data, "artifacts", "root", errors)
    missing = REQUIRED_ARTIFACTS - set(artifacts)
    if missing:
        errors.append(f"artifacts: отсутствуют слоты {sorted(missing)}")
    slots = {artifact_id: validate_artifact_slot(artifacts, artifact_id, errors) for artifact_id in REQUIRED_ARTIFACTS}

    search_ids: set[str] = set()
    family_ids: set[str] = set()
    document_ids: set[str] = set()
    official_status_count = 0
    if slots["ART-005"].get("applicability") == "applicable":
        search_ids = validate_search_records(slots["ART-005"].get("records"), errors, warnings)
    if slots["ART-008"].get("applicability") == "applicable":
        family_scope = scope
        if mode == "combined" and "preliminary_fto" in expected_modes:
            fto_scope = (scope.get("submode_scopes") or {}).get("preliminary_fto")
            if isinstance(fto_scope, dict):
                family_scope = {**scope, "jurisdictions": fto_scope.get("jurisdictions", [])}
        family_ids, document_ids, official_status_count = validate_family_records(
            slots["ART-008"].get("records"), str(mode), family_scope, search_ids, errors, warnings
        )

    needs_mapping = bool(expected_modes & {"prior_art", "preliminary_fto"})
    mapping_slot = slots["ART-009"]
    if needs_mapping and status in TERMINAL_WITH_RESULTS and mapping_slot.get("applicability") != "applicable":
        errors.append("ART-009: должна быть applicable для prior_art/preliminary_fto")
    if mapping_slot.get("applicability") == "applicable":
        validate_mapping_records(
            mapping_slot.get("records"), expected_modes, family_ids, document_ids, errors, warnings
        )

    if slots["ART-010"].get("applicability") == "applicable":
        validate_art010(slots["ART-010"].get("content"), errors, warnings)

    if status == "complete":
        for artifact_id in ("ART-005", "ART-008", "ART-010"):
            if slots[artifact_id].get("applicability") != "applicable":
                errors.append(f"{artifact_id}: должна быть applicable при complete")
        if not search_ids:
            errors.append("ART-005: при complete требуется минимум одна запись поиска")
        if not family_ids:
            errors.append("ART-008: при complete требуется минимум одно семейство")
        if needs_mapping and not mapping_slot.get("records"):
            errors.append("ART-009: при complete prior_art/FTO требуется минимум одно сопоставление")
        if "preliminary_fto" in expected_modes and official_status_count == 0:
            errors.append("preliminary_fto: нет ни одного документа со статусом из официального источника")

        quality = require_mapping(data, "quality", "root", errors)
        for flag in sorted(QUALITY_FLAGS):
            if quality.get(flag) is not True:
                errors.append(f"quality.{flag}: при complete ожидается true")
        stop_rule = require_mapping(data, "stop_rule", "root", errors)
        for flag in sorted(STOP_FLAGS):
            if stop_rule.get(flag) is not True:
                errors.append(f"stop_rule.{flag}: при complete ожидается true")
        if stop_rule.get("coverage_claim") != "sufficient_for_current_decision_not_exhaustive":
            errors.append("stop_rule.coverage_claim: ожидается sufficient_for_current_decision_not_exhaustive")

        gates = require_list(data, "human_gates", "root", errors)
        approved = {
            gate.get("gate")
            for gate in gates
            if isinstance(gate, dict) and gate.get("status") == "approved"
        }
        required_gates = {"mode_scope_approval", "package_approval"}
        if needs_mapping:
            required_gates.add("feature_set_approval")
        if "preliminary_fto" in expected_modes:
            required_gates.add("legal_boundary_acknowledgement")
        for gate in sorted(required_gates - approved):
            errors.append(f"human_gates: отсутствует approved {gate}")

    legal_boundary = require_mapping(data, "legal_boundary", "root", errors)
    if legal_boundary.get("legal_conclusion_produced") is not False:
        errors.append("legal_boundary.legal_conclusion_produced: должно быть false")
    if not is_nonempty_string(legal_boundary.get("disclaimer")):
        errors.append("legal_boundary.disclaimer: требуется явная юридическая граница")

    limitations = data.get("limitations")
    if not isinstance(limitations, list):
        errors.append("limitations: требуется массив")
    elif status == "complete" and not limitations:
        warnings.append("limitations: пусто; для открытого патентного поиска это необычно")

    if slots["ART-004"].get("applicability") == "not_applicable" and not is_nonempty_string(
        slots["ART-004"].get("reason")
    ):
        errors.append("ART-004: при not_applicable требуется причина")
    if slots["ART-009"].get("applicability") == "not_applicable" and not is_nonempty_string(
        slots["ART-009"].get("reason")
    ):
        errors.append("ART-009: при not_applicable требуется причина")

    return errors, warnings


def valid_fixture() -> dict[str, Any]:
    quality = {flag: True for flag in QUALITY_FLAGS}
    stop_rule = {flag: True for flag in STOP_FLAGS}
    stop_rule["coverage_claim"] = "sufficient_for_current_decision_not_exhaustive"
    legal = {
        "legal_conclusion_produced": False,
        "disclaimer": "Технический анализ не является юридическим заключением.",
        "questions_for_specialist": [],
    }
    art010 = {
        "passport": {"mode": "patent_landscape"},
        "search_strategy": {},
        "corpus_characteristics": {},
        "artifact_refs": ["ART-004", "ART-005", "ART-008", "ART-009"],
        "mode_findings": {"patent_landscape": {}},
        "conclusions": [{"type": "patent_fact", "text": "Найдено одно семейство в тестовом корпусе."}],
        "sensitivity": {},
        "limitations": ["Тестовый корпус"],
        "unknowns": [],
        "open_questions": [],
        "human_gates": [],
        "handoff": {},
        "legal_boundary": legal,
    }
    return {
        "schema_version": "0.1",
        "atom_id": "022",
        "atom_card_version": "0.3",
        "package_id": "PAT-022-self-test",
        "package_version": "1.0",
        "status": "complete",
        "mode": "patent_landscape",
        "submodes": [],
        "execution_profile": "standalone",
        "research_task": {
            "artifact_id": "ART-001-self-test",
            "artifact_version": "1.0",
            "target_atom": "022",
            "technical_object": "Тестовая технология",
            "purpose": "Проверить структуру поля",
            "dependent_decision": "Решить, нужен ли следующий анализ",
            "owner": "Владелец решения",
        },
        "scope": {
            "technical_boundaries": "Тестовая граница",
            "period": {"from": "2020-01-01", "to": "2026-08-26"},
            "analysis_unit": "family",
            "family_definition": "simple_family",
            "jurisdictions": [],
        },
        "human_gates": [
            {"gate": "mode_scope_approval", "status": "approved", "approver": "Owner"},
            {"gate": "package_approval", "status": "approved", "approver": "Owner"},
        ],
        "artifacts": {
            "ART-004": {
                "applicability": "not_applicable",
                "reason": "Непатентные источники не использованы",
                "records": [],
            },
            "ART-005": {
                "applicability": "applicable",
                "records": [
                    {
                        "search_id": "S-1",
                        "iteration": 1,
                        "run_at": "2026-08-26",
                        "database": "Test DB",
                        "database_role": "discovery",
                        "exact_query": "test AND query",
                    }
                ],
            },
            "ART-008": {
                "applicability": "applicable",
                "records": [
                    {
                        "family_id": "F-1",
                        "family_definition": "simple_family",
                        "representative_publication": "WO0000001",
                        "title": "Test patent",
                        "source_search_ids": ["S-1"],
                        "documents": [
                            {
                                "document_id": "D-1",
                                "publication_number": "WO0000001",
                                "jurisdiction": "WO",
                                "document_type": "publication",
                                "official_url": "https://example.invalid/WO0000001",
                            }
                        ],
                    }
                ],
            },
            "ART-009": {
                "applicability": "not_applicable",
                "reason": "Чистый landscape",
                "records": [],
            },
            "ART-010": {"applicability": "applicable", "content": art010},
        },
        "quality": quality,
        "stop_rule": stop_rule,
        "limitations": ["Тестовый пакет"],
        "legal_boundary": legal,
        "handoff": {"status": "ready"},
    }


def run_self_test() -> int:
    good = valid_fixture()
    errors, _ = validate_package(good)
    if errors:
        print("SELF-TEST FAILED: valid fixture rejected", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    bad = copy.deepcopy(good)
    bad["atom_id"] = "021"
    bad["legal_boundary"]["legal_conclusion_produced"] = True
    del bad["artifacts"]["ART-008"]
    bad_errors, _ = validate_package(bad)
    if len(bad_errors) < 3:
        print("SELF-TEST FAILED: invalid fixture was not rejected strongly enough", file=sys.stderr)
        return 1
    print("SELF-TEST OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", type=Path, help="Path to patent-analysis JSON")
    parser.add_argument("--json", action="store_true", help="Print validation result as JSON")
    parser.add_argument("--self-test", action="store_true", help="Run built-in validator tests")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if args.package is None:
        parser.error("package is required unless --self-test is used")

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
        return 2

    errors, warnings = validate_package(data)
    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        for warning in warnings:
            print(f"WARNING: {warning}")
        for error in errors:
            print(f"ERROR: {error}")
        if not errors:
            print(f"OK: package is structurally valid ({len(warnings)} warning(s))")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
