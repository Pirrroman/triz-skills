#!/usr/bin/env python3
"""Проверка машинного пакета АТОМа-018 без внешних зависимостей."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


VALID_STATUSES = {
    "qualifying",
    "designing_sample",
    "pending_sample_approval",
    "drafting_protocol",
    "pending_protocol_pilot",
    "ready_for_human_fieldwork",
    "awaiting_human_materials",
    "processing_materials",
    "checking_quality",
    "evaluating_coverage",
    "pending_human_release",
    "complete",
    "partial",
    "blocked",
    "not_applicable",
}
VALID_PROFILES = {"standalone", "pb001_disrupt", "pb003_innovation_potential"}
VALID_MODES = {"expert", "user_experience"}
VALID_STRUCTURING = {"semi_structured", "open", "asynchronous_text"}
VALID_CONSENT = {"granted", "declined", "withdrawn", "restricted", "not_requested", "unknown"}
POST_FIELD_STATUSES = {
    "processing_materials",
    "checking_quality",
    "evaluating_coverage",
    "pending_human_release",
    "complete",
    "partial",
}
RELEASE_STATUSES = {"complete", "partial"}
REQUIRED_GATES = {
    "method_and_scope",
    "sample_and_recruitment",
    "protocol_and_pilot",
    "release_and_route",
}
FORBIDDEN_ANALYTIC_KEYS = {
    "cross_interview_themes",
    "codebook",
    "population_conclusions",
    "causal_conclusions",
    "saturation_claim",
    "respondent_typology",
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


def scan_forbidden(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            if lowered in FORBIDDEN_ANALYTIC_KEYS:
                errors.append(f"{path}.{key}: глубокий/популяционный анализ запрещён внутри АТОМа-018")
            if lowered in FORBIDDEN_CONTACT_KEYS:
                errors.append(f"{path}.{key}: прямые контакты/ключ личности запрещены в переносимом пакете")
            scan_forbidden(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            scan_forbidden(child, f"{path}[{index}]", errors)


def validate_art_001(value: Any, errors: list[str]) -> None:
    required = {
        "id",
        "version",
        "target_atom",
        "research_questions",
        "intended_use",
        "expected_output",
        "sufficiency_criteria",
    }
    require_keys(value, required, "art_001", errors)
    if not isinstance(value, dict):
        return
    if str(value.get("target_atom", "")).lstrip("0") != "18":
        errors.append("art_001.target_atom: должен указывать на 018")
    if not nonempty_list(value.get("research_questions")):
        errors.append("art_001.research_questions: нужен хотя бы один исследовательский вопрос")
    for key in ("id", "version", "intended_use", "expected_output", "sufficiency_criteria"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_001.{key}: требуется непустая строка")


def validate_art_052(value: Any, errors: list[str], warnings: list[str]) -> None:
    required = {
        "artifact_id",
        "version",
        "selection_unit",
        "sampling_strategy",
        "inclusion_criteria",
        "exclusion_criteria",
        "variation_dimensions",
        "sample_cells",
        "recruitment_sources",
        "undercoverage_risks",
        "information_power_factors",
        "review_points",
        "coverage",
    }
    require_keys(value, required, "art_052", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-052":
        errors.append("art_052.artifact_id: ожидается АРТ-052")
    for key in ("inclusion_criteria", "variation_dimensions", "sample_cells", "information_power_factors"):
        if not nonempty_list(value.get(key)):
            errors.append(f"art_052.{key}: требуется непустой список")
    if not value.get("undercoverage_risks"):
        warnings.append("art_052.undercoverage_risks: риски недопокрытия не описаны")
    if value.get("statistically_representative") is True:
        errors.append("art_052.statistically_representative: качественную целевую выборку нельзя объявлять репрезентативной")


def validate_art_053(value: Any, errors: list[str]) -> set[str]:
    required = {
        "artifact_id",
        "version",
        "research_question_map",
        "main_questions",
        "optional_probes",
        "consent_plan",
        "recording_plan",
        "field_notes_template",
        "reflexive_notes_template",
        "pilot",
    }
    require_keys(value, required, "art_053", errors)
    if not isinstance(value, dict):
        return set()
    if value.get("artifact_id") != "АРТ-053":
        errors.append("art_053.artifact_id: ожидается АРТ-053")
    if not nonempty_list(value.get("main_questions")):
        errors.append("art_053.main_questions: нужен хотя бы один основной вопрос")
    pilot = value.get("pilot")
    if not isinstance(pilot, dict) or pilot.get("status") not in {"completed_by_human", "approved_after_human_dry_run"}:
        errors.append("art_053.pilot.status: требуется человеческий пилот/сухой прогон")
    versions = {str(value.get("version", ""))}
    history = value.get("version_history", [])
    if isinstance(history, list):
        for entry in history:
            if isinstance(entry, dict) and nonempty_string(entry.get("version")):
                versions.add(entry["version"])
    return {item for item in versions if item}


def validate_interview(
    interview: Any,
    index: int,
    protocol_versions: set[str],
    errors: list[str],
    warnings: list[str],
) -> None:
    path = f"art_054.interviews[{index}]"
    required = {
        "interview_id",
        "respondent_pseudonym",
        "sample_profile",
        "occurred",
        "human_interviewer",
        "protocol_version",
        "session_date",
        "channel",
        "language",
        "participation_consent",
        "recording_consent",
        "quote_consent",
        "external_processing_consent",
        "reuse_consent",
        "allowed_uses",
        "source_material_type",
        "transcription_policy",
        "transcript_qc",
        "field_notes_ref",
        "reflexive_notes_ref",
        "deviations",
        "navigation_memo",
        "limitations",
    }
    require_keys(interview, required, path, errors)
    if not isinstance(interview, dict):
        return
    if interview.get("occurred") is not True:
        errors.append(f"{path}.occurred: засчитывать можно только фактически состоявшуюся сессию")
    if not nonempty_string(interview.get("human_interviewer")):
        errors.append(f"{path}.human_interviewer: требуется человеческий интервьюер")
    if interview.get("protocol_version") not in protocol_versions:
        errors.append(f"{path}.protocol_version: версия отсутствует в АРТ-053")
    if interview.get("participation_consent") != "granted":
        errors.append(f"{path}.participation_consent: для состоявшегося интервью требуется granted")
    for key in ("recording_consent", "quote_consent", "external_processing_consent", "reuse_consent"):
        if interview.get(key) not in VALID_CONSENT:
            errors.append(f"{path}.{key}: неизвестный статус согласия")
    source_type = str(interview.get("source_material_type", ""))
    if any(token in source_type for token in ("audio", "video")) and interview.get("recording_consent") not in {"granted", "restricted"}:
        errors.append(f"{path}: аудио/видео материал требует отдельного разрешения на запись")
    if interview.get("recording_consent") == "restricted" and not interview.get("limitations"):
        warnings.append(f"{path}: ограничения разрешения на запись должны быть явно описаны")
    if interview.get("external_processing_ref") and interview.get("external_processing_consent") not in {"granted", "restricted"}:
        errors.append(f"{path}: внешняя обработка требует отдельного разрешения")
    if interview.get("source_ref") and not nonempty_string(interview.get("source_checksum")):
        warnings.append(f"{path}.source_checksum: для первичного материала желательно сохранить контрольную сумму")
    if interview.get("transcript_ref"):
        qc = interview.get("transcript_qc")
        if not isinstance(qc, dict) or qc.get("status") not in {"passed", "passed_with_flags"}:
            errors.append(f"{path}.transcript_qc.status: транскрипт должен пройти контроль")
        if not isinstance(qc, dict) or qc.get("uncertain_segments_visible") is not True:
            errors.append(f"{path}.transcript_qc.uncertain_segments_visible: сомнительные места должны оставаться видимыми")
    if not nonempty_string(interview.get("anonymized_copy_ref")):
        warnings.append(f"{path}.anonymized_copy_ref: отсутствует ссылка на обезличенную аналитическую копию")


def validate_art_054(value: Any, protocol_versions: set[str], errors: list[str], warnings: list[str]) -> int:
    required = {"artifact_id", "version", "interviews"}
    require_keys(value, required, "art_054", errors)
    if not isinstance(value, dict):
        return 0
    if value.get("artifact_id") != "АРТ-054":
        errors.append("art_054.artifact_id: ожидается АРТ-054")
    interviews = value.get("interviews")
    if not isinstance(interviews, list):
        errors.append("art_054.interviews: ожидается список")
        return 0
    seen_ids: set[str] = set()
    for index, interview in enumerate(interviews):
        validate_interview(interview, index, protocol_versions, errors, warnings)
        if isinstance(interview, dict):
            interview_id = interview.get("interview_id")
            if nonempty_string(interview_id):
                if interview_id in seen_ids:
                    errors.append(f"art_054.interviews[{index}].interview_id: дублирующийся ИД")
                seen_ids.add(interview_id)
    return len(interviews)


def validate_art_055(value: Any, status: str, errors: list[str]) -> None:
    required = {
        "artifact_id",
        "version",
        "sample_spec_version",
        "protocol_versions",
        "corpus_version",
        "session_summary",
        "consent_limitations",
        "quality_summary",
        "coverage_gaps",
        "information_power_review",
        "human_decision",
        "deep_analysis_not_performed",
        "next_routes",
    }
    require_keys(value, required, "art_055", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-055":
        errors.append("art_055.artifact_id: ожидается АРТ-055")
    if value.get("deep_analysis_not_performed") is not True:
        errors.append("art_055.deep_analysis_not_performed: должно быть true для соблюдения границы 018")
    decision = value.get("human_decision")
    allowed = {"continue", "handoff", "partial_handoff", "stop"}
    if decision not in allowed:
        errors.append("art_055.human_decision: неизвестное человеческое решение")
    if status == "complete" and decision not in {"handoff", "stop"}:
        errors.append("art_055.human_decision: complete требует handoff или stop")
    if status == "partial" and decision not in {"partial_handoff", "stop"}:
        errors.append("art_055.human_decision: partial требует partial_handoff или stop")


def validate_gates(value: Any, status: str, interview_count: int, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(value, list):
        errors.append("human_gates: ожидается список")
        return
    approved: set[str] = set()
    session_gate_count = 0
    for index, gate in enumerate(value):
        path = f"human_gates[{index}]"
        require_keys(gate, {"gate", "status", "decided_by", "decided_at", "notes"}, path, errors)
        if not isinstance(gate, dict):
            continue
        if gate.get("status") == "approved":
            approved.add(str(gate.get("gate")))
        if gate.get("gate") == "session_and_consent" and gate.get("status") == "approved":
            session_gate_count += 1
        if gate.get("status") == "approved" and not nonempty_string(gate.get("decided_by")):
            errors.append(f"{path}.decided_by: утверждение требует человека/роль")
    if status in RELEASE_STATUSES:
        missing = REQUIRED_GATES - approved
        if missing:
            errors.append("human_gates: для выпуска не утверждены точки: " + ", ".join(sorted(missing)))
        if session_gate_count < interview_count:
            errors.append("human_gates: на каждую фактическую сессию нужна утверждённая session_and_consent")
    elif status in {"ready_for_human_fieldwork", "awaiting_human_materials"}:
        needed = {"method_and_scope", "sample_and_recruitment", "protocol_and_pilot"}
        missing = needed - approved
        if missing:
            warnings.append("human_gates: перед полем ожидаются утверждения: " + ", ".join(sorted(missing)))


def validate_package(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["корень: ожидается JSON-объект"], warnings

    top_required = {
        "atom_id",
        "card_version",
        "status",
        "profile",
        "interview_mode",
        "structuring",
        "art_001",
        "art_052",
        "art_053",
        "art_054",
        "art_055",
        "human_gates",
        "limitations",
        "routing",
    }
    require_keys(data, top_required, "root", errors)
    scan_forbidden(data, "root", errors)

    if data.get("atom_id") != "018":
        errors.append("atom_id: ожидается строка '018'")
    if data.get("card_version") != "0.3":
        errors.append("card_version: ожидается строка '0.3'")
    status = data.get("status")
    if status not in VALID_STATUSES:
        errors.append("status: неизвестное состояние")
        status = "blocked"
    if data.get("profile") not in VALID_PROFILES:
        errors.append("profile: неизвестный профиль")
    if data.get("interview_mode") not in VALID_MODES:
        errors.append("interview_mode: ожидается expert или user_experience")
    if data.get("structuring") not in VALID_STRUCTURING:
        errors.append("structuring: неизвестная степень структурирования")
    if not isinstance(data.get("limitations"), list):
        errors.append("limitations: ожидается список")
    if not isinstance(data.get("routing"), list):
        errors.append("routing: ожидается список")

    validate_art_001(data.get("art_001"), errors)

    art_052 = data.get("art_052")
    art_053 = data.get("art_053")
    protocol_versions: set[str] = set()
    if status not in {"qualifying", "not_applicable", "blocked"} or art_052 is not None:
        validate_art_052(art_052, errors, warnings)
    if status not in {"qualifying", "designing_sample", "pending_sample_approval", "not_applicable", "blocked"} or art_053 is not None:
        protocol_versions = validate_art_053(art_053, errors)

    interview_count = 0
    if status in POST_FIELD_STATUSES:
        interview_count = validate_art_054(data.get("art_054"), protocol_versions, errors, warnings)
        if status in RELEASE_STATUSES and interview_count == 0:
            errors.append("art_054.interviews: complete/partial требует фактический материал хотя бы одной сессии")
    elif data.get("art_054") is not None:
        interview_count = validate_art_054(data.get("art_054"), protocol_versions, errors, warnings)

    if status in RELEASE_STATUSES:
        validate_art_055(data.get("art_055"), status, errors)
    elif data.get("art_055") is not None:
        validate_art_055(data.get("art_055"), status, errors)

    validate_gates(data.get("human_gates"), status, interview_count, errors, warnings)

    if data.get("profile") == "pb003_innovation_potential":
        sample_cells = art_052.get("sample_cells", []) if isinstance(art_052, dict) else []
        flattened = json.dumps(sample_cells, ensure_ascii=False).lower()
        if "external" not in flattened and "внеш" not in flattened:
            warnings.append("PB-003: в ячейках выборки не видны независимые внешние эксперты")
        if "employee" not in flattened and "сотруд" not in flattened:
            warnings.append("PB-003: в ячейках выборки не видны сотрудники как отдельная группа")

    return errors, warnings


def valid_self_test_package() -> dict[str, Any]:
    return {
        "atom_id": "018",
        "card_version": "0.3",
        "status": "complete",
        "profile": "standalone",
        "interview_mode": "user_experience",
        "structuring": "semi_structured",
        "art_001": {
            "id": "TASK-1",
            "version": "1.0",
            "target_atom": "018",
            "research_questions": ["Как пользователь действовал в последнем эпизоде?"],
            "intended_use": "уточнить продуктовую гипотезу",
            "expected_output": "подготовленный корпус",
            "sufficiency_criteria": "покрыты контрастные профили",
        },
        "art_052": {
            "artifact_id": "АРТ-052",
            "version": "1.0",
            "selection_unit": "пользователь в конкретной роли",
            "sampling_strategy": "maximum_variation",
            "inclusion_criteria": ["был релевантный эпизод"],
            "exclusion_criteria": [],
            "variation_dimensions": ["роль"],
            "sample_cells": ["бухгалтер"],
            "recruitment_sources": ["разрешённая клиентская панель"],
            "undercoverage_risks": ["нет редких ролей"],
            "information_power_factors": ["узкий вопрос"],
            "review_points": ["после первого контрастного набора"],
            "coverage": {"бухгалтер": 1},
        },
        "art_053": {
            "artifact_id": "АРТ-053",
            "version": "1.0",
            "research_question_map": {"RQ1": ["Q1"]},
            "main_questions": ["Расскажите о последнем случае"],
            "optional_probes": ["Что произошло дальше?"],
            "consent_plan": "раздельные разрешения",
            "recording_plan": "только при granted",
            "field_notes_template": "контекст и отклонения",
            "reflexive_notes_template": "влияние интервьюера",
            "pilot": {"status": "completed_by_human"},
        },
        "art_054": {
            "artifact_id": "АРТ-054",
            "version": "1.0",
            "interviews": [
                {
                    "interview_id": "INT-001",
                    "respondent_pseudonym": "R-001",
                    "sample_profile": "бухгалтер",
                    "occurred": True,
                    "human_interviewer": "исследователь",
                    "protocol_version": "1.0",
                    "session_date": "2026-08-26",
                    "channel": "video",
                    "language": "ru",
                    "participation_consent": "granted",
                    "recording_consent": "granted",
                    "quote_consent": "restricted",
                    "external_processing_consent": "declined",
                    "reuse_consent": "restricted",
                    "allowed_uses": ["internal_research"],
                    "source_material_type": "audio",
                    "source_ref": "controlled://audio/1",
                    "source_checksum": "sha256:test",
                    "transcription_policy": "verbatim",
                    "transcript_ref": "controlled://transcript/1",
                    "transcript_qc": {
                        "status": "passed_with_flags",
                        "uncertain_segments_visible": True,
                    },
                    "anonymized_copy_ref": "controlled://anon/1",
                    "field_notes_ref": "controlled://field/1",
                    "reflexive_notes_ref": "controlled://reflexive/1",
                    "deviations": [],
                    "navigation_memo": {},
                    "limitations": [],
                }
            ],
        },
        "art_055": {
            "artifact_id": "АРТ-055",
            "version": "1.0",
            "sample_spec_version": "1.0",
            "protocol_versions": ["1.0"],
            "corpus_version": "1.0",
            "session_summary": {"completed": 1},
            "consent_limitations": ["без прямых цитат"],
            "quality_summary": "пройден контроль",
            "coverage_gaps": [],
            "information_power_review": "достаточно для передачи",
            "human_decision": "handoff",
            "deep_analysis_not_performed": True,
            "next_routes": [{"atom_id": "078", "reason": "нужен анализ тем"}],
        },
        "human_gates": [
            {"gate": gate, "status": "approved", "decided_by": "владелец", "decided_at": "2026-08-26", "notes": "ok"}
            for gate in sorted(REQUIRED_GATES | {"session_and_consent"})
        ],
        "limitations": [],
        "routing": [{"atom_id": "078", "reason": "глубокий анализ"}],
    }


def run_self_test() -> int:
    valid = valid_self_test_package()
    errors, _ = validate_package(valid)
    if errors:
        print("SELF-TEST FAIL: допустимый пакет отклонён")
        for item in errors:
            print("ERROR:", item)
        return 1

    ready = valid_self_test_package()
    ready["status"] = "ready_for_human_fieldwork"
    ready["art_054"] = None
    ready["art_055"] = None
    ready["human_gates"] = [
        gate
        for gate in ready["human_gates"]
        if gate["gate"] in {"method_and_scope", "sample_and_recruitment", "protocol_and_pilot"}
    ]
    errors, _ = validate_package(ready)
    if errors:
        print("SELF-TEST FAIL: корректная остановка перед человеческим полем отклонена")
        for item in errors:
            print("ERROR:", item)
        return 1

    invalid = valid_self_test_package()
    invalid["art_054"]["interviews"][0]["human_interviewer"] = ""
    invalid["art_054"]["interviews"][0]["participation_consent"] = "unknown"
    invalid["art_055"]["cross_interview_themes"] = ["скрытая тема"]
    errors, _ = validate_package(invalid)
    if len(errors) < 3:
        print("SELF-TEST FAIL: недопустимый пакет не был надёжно отклонён")
        return 1
    print("SELF-TEST OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМа-018")
    parser.add_argument("package", nargs="?", type=Path, help="Путь к JSON-пакету")
    parser.add_argument("--self-test", action="store_true", help="Запустить встроенные проверки")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if args.package is None:
        parser.error("укажите путь к JSON-пакету или --self-test")

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: файл не найден: {args.package}")
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: не удалось прочитать JSON: {exc}")
        return 2

    errors, warnings = validate_package(data)
    for warning in warnings:
        print("WARNING:", warning)
    for error in errors:
        print("ERROR:", error)
    if errors:
        print(f"INVALID: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"VALID: 0 errors, {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
