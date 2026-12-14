#!/usr/bin/env python3
"""Проверка машинного пакета АТОМА-019 без внешних зависимостей."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


VALID_STATUSES = {
    "qualifying",
    "designing_field",
    "pending_access_approval",
    "drafting_protocol",
    "pending_human_pilot",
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
VALID_PROFILES = {"standalone", "pb003_innovation_potential"}
VALID_PARTICIPATION = {"participant", "non_participant", "intermediate"}
VALID_STRUCTURING = {"open", "structured"}
VALID_OPENNESS = {"overt", "covert"}
VALID_PERMISSION = {"granted", "declined", "withdrawn", "restricted", "not_applicable", "unknown"}
POST_FIELD_STATUSES = {
    "processing_materials",
    "checking_quality",
    "evaluating_coverage",
    "pending_human_release",
    "complete",
    "partial",
}
RELEASE_STATUSES = {"complete", "partial"}
BASE_GATES = {"method_and_scope", "access_ethics_safety", "protocol_and_pilot"}
FORBIDDEN_ANALYTIC_KEYS = {
    "cross_session_themes",
    "codebook",
    "ethnographic_theory",
    "population_conclusions",
    "causal_conclusions",
    "saturation_claim",
    "respondent_typology",
    "autonomous_machine_observation_as_field_session",
}
FORBIDDEN_IDENTITY_KEYS = {
    "full_name",
    "legal_name",
    "email",
    "phone",
    "address",
    "contact_key",
    "identity_key",
    "passport",
}
ALLOWED_ROUTE_ATOMS = {
    "011", "016", "020", "027", "034", "040", "041", "042", "043", "044",
    "045", "049", "050", "051", "054", "055", "056", "058", "062", "078",
    "080", "084", "088",
}


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def normalized_atom(value: Any) -> str:
    text = str(value or "").strip()
    return text.zfill(3) if text.isdigit() else text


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
                errors.append(f"{path}.{key}: глубокий/причинный/популяционный анализ запрещён внутри АТОМА-019")
            if lowered in FORBIDDEN_IDENTITY_KEYS:
                errors.append(f"{path}.{key}: прямые контакты/ключ личности запрещены в переносимом пакете")
            scan_forbidden(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            scan_forbidden(child, f"{path}[{index}]", errors)


def validate_art_001(value: Any, errors: list[str]) -> None:
    required = {
        "id", "version", "target_atom", "research_questions", "intended_use",
        "expected_output", "sufficiency_criteria",
    }
    require_keys(value, required, "art_001", errors)
    if not isinstance(value, dict):
        return
    if normalized_atom(value.get("target_atom")) != "019":
        errors.append("art_001.target_atom: должен указывать на 019")
    if not nonempty_list(value.get("research_questions")):
        errors.append("art_001.research_questions: нужен хотя бы один исследовательский вопрос")
    for key in ("id", "version", "intended_use", "expected_output", "sufficiency_criteria"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_001.{key}: требуется непустая строка")


def validate_environment(value: Any, openness: str, errors: list[str], warnings: list[str]) -> None:
    required = {
        "human_observer", "access_basis", "access_controller", "privacy_rules",
        "safety_rules", "stop_conditions", "recording_permissions",
    }
    require_keys(value, required, "environment_access", errors)
    if not isinstance(value, dict):
        return
    for key in ("human_observer", "access_basis", "access_controller"):
        if not nonempty_string(value.get(key)):
            errors.append(f"environment_access.{key}: требуется непустая строка")
    for key in ("privacy_rules", "safety_rules", "stop_conditions"):
        if not value.get(key):
            errors.append(f"environment_access.{key}: требуется явное правило")
    permissions = value.get("recording_permissions")
    if not isinstance(permissions, dict):
        errors.append("environment_access.recording_permissions: ожидается объект")
    else:
        for channel in ("notes", "photo", "audio", "video", "external_processing", "reuse"):
            if permissions.get(channel) not in VALID_PERMISSION:
                errors.append(f"environment_access.recording_permissions.{channel}: неизвестный статус")
    if openness == "covert":
        authorization = value.get("covert_authorization")
        if not isinstance(authorization, dict) or authorization.get("status") != "approved_by_authorized_human":
            errors.append("environment_access.covert_authorization: для covert требуется отдельный человеческий этический/правовой допуск")
        elif not nonempty_string(authorization.get("basis")):
            warnings.append("environment_access.covert_authorization.basis: основание допуска не описано")


def validate_art_056(
    value: Any,
    modes: tuple[str, str, str],
    errors: list[str],
    warnings: list[str],
) -> None:
    required = {
        "artifact_id", "version", "field_boundary", "observation_unit", "focus",
        "participation_role", "structuring", "openness", "sampling_rule", "coverage_plan",
        "access_and_consent", "recording_rules", "reactivity_risks", "safety", "pilot_plan",
        "review_points", "stop_rule", "realized_coverage", "coverage_gaps",
    }
    require_keys(value, required, "art_056", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-056":
        errors.append("art_056.artifact_id: ожидается АРТ-056")
    participation, structuring, openness = modes
    for key, expected in (
        ("participation_role", participation),
        ("structuring", structuring),
        ("openness", openness),
    ):
        if value.get(key) != expected:
            errors.append(f"art_056.{key}: не согласовано с верхним уровнем")
    for key in ("field_boundary", "observation_unit", "stop_rule"):
        if not nonempty_string(value.get(key)):
            errors.append(f"art_056.{key}: требуется непустая строка")
    for key in ("focus", "coverage_plan", "review_points"):
        if not nonempty_list(value.get(key)):
            errors.append(f"art_056.{key}: требуется непустой список")
    if not value.get("reactivity_risks"):
        warnings.append("art_056.reactivity_risks: риски реактивности не описаны")
    if structuring == "structured":
        sampling = value.get("sampling_rule")
        if not isinstance(sampling, dict) or not nonempty_string(sampling.get("registration_method")):
            errors.append("art_056.sampling_rule.registration_method: требуется для structured")
        if not isinstance(sampling, dict) or not nonempty_string(sampling.get("denominator")):
            errors.append("art_056.sampling_rule.denominator: требуется для structured")


def protocol_versions(value: Any) -> set[str]:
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


def validate_art_057(
    value: Any,
    modes: tuple[str, str, str],
    errors: list[str],
) -> set[str]:
    required = {
        "artifact_id", "version", "field_boundary", "observation_unit", "participation_role",
        "structuring", "openness", "sampling_rule", "session_metadata_template",
        "recording_channels", "note_channels", "entry_exit_rules", "stop_signals",
        "note_expansion_procedure", "pilot",
    }
    require_keys(value, required, "art_057", errors)
    if not isinstance(value, dict):
        return set()
    if value.get("artifact_id") != "АРТ-057":
        errors.append("art_057.artifact_id: ожидается АРТ-057")
    participation, structuring, openness = modes
    for key, expected in (
        ("participation_role", participation),
        ("structuring", structuring),
        ("openness", openness),
    ):
        if value.get(key) != expected:
            errors.append(f"art_057.{key}: не согласовано с верхним уровнем")
    required_channels = {
        "observed", "context", "interpretation", "reflexive_note",
        "uncertain_or_not_observed", "deviation_or_incident",
    }
    note_channels = value.get("note_channels")
    if not isinstance(note_channels, list) or not required_channels.issubset(set(note_channels)):
        errors.append("art_057.note_channels: отсутствуют обязательные раздельные каналы")
    pilot = value.get("pilot")
    if not isinstance(pilot, dict) or pilot.get("status") not in {
        "completed_by_human", "approved_after_human_dry_run",
    }:
        errors.append("art_057.pilot.status: требуется человеческий пилот/сухой прогон")
    if structuring == "structured":
        for key in ("category_dictionary", "coding_unit", "missing_rule", "denominator"):
            if not value.get(key):
                errors.append(f"art_057.{key}: требуется для structured")
    return protocol_versions(value)


def validate_permissions(
    permissions: Any,
    materials: Any,
    path: str,
    errors: list[str],
) -> None:
    if not isinstance(permissions, dict):
        errors.append(f"{path}: ожидается объект")
        return
    for channel in ("notes", "photo", "audio", "video", "external_processing", "reuse"):
        if permissions.get(channel) not in VALID_PERMISSION:
            errors.append(f"{path}.{channel}: неизвестный статус")
    if not isinstance(materials, list):
        errors.append(f"{path.rsplit('.', 1)[0]}.source_material_type: ожидается список")
        return
    for channel in materials:
        normalized = "notes" if channel in {"jot_notes", "expanded_notes"} else channel
        if normalized in {"notes", "photo", "audio", "video"} and permissions.get(normalized) not in {"granted", "restricted"}:
            errors.append(f"{path}: материал {channel} требует отдельного разрешения")


def validate_session(
    session: Any,
    index: int,
    modes: tuple[str, str, str],
    versions: set[str],
    errors: list[str],
    warnings: list[str],
) -> str | None:
    path = f"art_058.sessions[{index}]"
    required = {
        "session_id", "occurred", "human_observer", "protocol_version", "session_date",
        "start_time", "duration_minutes", "field", "participation_mode", "structuring",
        "openness", "access_status", "recording_permissions", "source_material_type",
        "source_ref", "source_checksum", "jot_notes_ref", "jot_notes_recorded_at",
        "expanded_notes_ref", "expanded_by_human", "observations", "context",
        "interpretations", "reflexive_notes", "reactivity_indicators",
        "uncertain_or_not_observed", "deviations_and_incidents", "anonymized_copy_ref",
        "deidentification_log_ref", "quality_control", "navigation_memo", "limitations",
    }
    require_keys(session, required, path, errors)
    if not isinstance(session, dict):
        return None
    session_id = session.get("session_id")
    if not nonempty_string(session_id):
        errors.append(f"{path}.session_id: требуется непустая строка")
        session_id = None
    if session.get("occurred") is not True:
        errors.append(f"{path}.occurred: засчитывать можно только фактически состоявшуюся человеческую сессию")
    if not nonempty_string(session.get("human_observer")):
        errors.append(f"{path}.human_observer: требуется человеческий наблюдатель")
    if session.get("protocol_version") not in versions:
        errors.append(f"{path}.protocol_version: версия отсутствует в АРТ-057")
    participation, structuring, openness = modes
    for key, expected in (
        ("participation_mode", participation),
        ("structuring", structuring),
        ("openness", openness),
    ):
        if session.get(key) != expected:
            errors.append(f"{path}.{key}: не согласовано с верхним уровнем")
    if session.get("access_status") != "approved":
        errors.append(f"{path}.access_status: для засчитанной сессии требуется approved")
    validate_permissions(
        session.get("recording_permissions"),
        session.get("source_material_type"),
        f"{path}.recording_permissions",
        errors,
    )
    if not nonempty_string(session.get("source_ref")):
        errors.append(f"{path}.source_ref: требуется ссылка на первичный разрешённый материал")
    if not nonempty_string(session.get("source_checksum")):
        warnings.append(f"{path}.source_checksum: желательно сохранить контрольную сумму")
    if session.get("expanded_by_human") is not True or not nonempty_string(session.get("expanded_notes_ref")):
        errors.append(f"{path}: требуется человеческое расширение кратких полевых заметок")
    for key in (
        "observations", "context", "interpretations", "reflexive_notes",
        "reactivity_indicators", "uncertain_or_not_observed", "deviations_and_incidents",
    ):
        if not isinstance(session.get(key), list):
            errors.append(f"{path}.{key}: ожидается список")
    if not session.get("observations") and not session.get("uncertain_or_not_observed"):
        warnings.append(f"{path}: нет ни наблюдений, ни явно зафиксированного отсутствия/неопределённости")
    if not nonempty_string(session.get("anonymized_copy_ref")):
        warnings.append(f"{path}.anonymized_copy_ref: отсутствует обезличенная аналитическая копия")
    return session_id


def validate_art_058(
    value: Any,
    modes: tuple[str, str, str],
    versions: set[str],
    errors: list[str],
    warnings: list[str],
) -> list[str]:
    require_keys(value, {"artifact_id", "version", "sessions"}, "art_058", errors)
    if not isinstance(value, dict):
        return []
    if value.get("artifact_id") != "АРТ-058":
        errors.append("art_058.artifact_id: ожидается АРТ-058")
    sessions = value.get("sessions")
    if not isinstance(sessions, list):
        errors.append("art_058.sessions: ожидается список")
        return []
    seen: set[str] = set()
    ids: list[str] = []
    for index, session in enumerate(sessions):
        session_id = validate_session(session, index, modes, versions, errors, warnings)
        if session_id:
            if session_id in seen:
                errors.append(f"art_058.sessions[{index}].session_id: дублирующийся ИД")
            else:
                seen.add(session_id)
                ids.append(session_id)
    return ids


def validate_art_059(value: Any, status: str, errors: list[str], warnings: list[str]) -> None:
    required = {
        "artifact_id", "version", "field_spec_version", "protocol_versions", "corpus_version",
        "session_summary", "access_and_use_limitations", "quality_summary", "realized_coverage",
        "coverage_gaps", "human_decision", "decision_basis", "deep_analysis_not_performed",
        "next_routes",
    }
    require_keys(value, required, "art_059", errors)
    if not isinstance(value, dict):
        return
    if value.get("artifact_id") != "АРТ-059":
        errors.append("art_059.artifact_id: ожидается АРТ-059")
    if value.get("human_decision") not in {"continue", "handoff", "partial_handoff", "stop"}:
        errors.append("art_059.human_decision: неизвестное решение")
    if value.get("deep_analysis_not_performed") is not True:
        errors.append("art_059.deep_analysis_not_performed: должно быть true")
    if status == "complete" and value.get("human_decision") != "handoff":
        errors.append("art_059.human_decision: для complete требуется handoff")
    if status == "partial" and value.get("human_decision") not in {"partial_handoff", "stop"}:
        errors.append("art_059.human_decision: для partial требуется partial_handoff или stop")
    if not value.get("coverage_gaps"):
        warnings.append("art_059.coverage_gaps: убедитесь, что пустой список означает отсутствие известных пробелов, а не пропуск проверки")


def gate_records(value: Any, errors: list[str]) -> tuple[set[str], set[str]]:
    if not isinstance(value, list):
        errors.append("human_gates: ожидается список")
        return set(), set()
    approved: set[str] = set()
    session_ids: set[str] = set()
    for index, gate in enumerate(value):
        path = f"human_gates[{index}]"
        require_keys(gate, {"gate", "status", "decided_by", "decided_at", "notes"}, path, errors)
        if not isinstance(gate, dict):
            continue
        if gate.get("status") == "approved":
            approved.add(str(gate.get("gate", "")))
        if gate.get("gate") == "session_execution" and gate.get("status") == "approved":
            if nonempty_string(gate.get("session_id")):
                session_ids.add(gate["session_id"])
            else:
                errors.append(f"{path}.session_id: требуется для session_execution")
    return approved, session_ids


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
        if atom not in ALLOWED_ROUTE_ATOMS:
            warnings.append(f"{path}.target_atom: {atom or 'пусто'} отсутствует в известном интерфейсе; требуется решение 016")
        if not nonempty_list(route.get("artifacts")):
            errors.append(f"{path}.artifacts: нужен хотя бы один передаваемый артефакт")
        if not nonempty_string(route.get("reason")):
            errors.append(f"{path}.reason: требуется причина маршрута")


def validate_package(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["корень: ожидается JSON-объект"], warnings

    required = {
        "atom_id", "card_version", "status", "profile", "participation_mode",
        "structuring", "openness", "art_001", "environment_access", "art_056", "art_057",
        "art_058", "art_059", "human_gates", "limitations", "routing",
    }
    require_keys(data, required, "package", errors)
    if normalized_atom(data.get("atom_id")) != "019":
        errors.append("atom_id: ожидается 019")
    if str(data.get("card_version")) != "0.2":
        errors.append("card_version: каноническая версия карточки — 0.2")

    status = data.get("status")
    profile = data.get("profile")
    participation = data.get("participation_mode")
    structuring = data.get("structuring")
    openness = data.get("openness")
    if status not in VALID_STATUSES:
        errors.append("status: неизвестный статус")
    if profile not in VALID_PROFILES:
        errors.append("profile: неизвестный профиль")
    if participation not in VALID_PARTICIPATION:
        errors.append("participation_mode: неизвестный режим")
    if structuring not in VALID_STRUCTURING:
        errors.append("structuring: неизвестный режим")
    if openness not in VALID_OPENNESS:
        errors.append("openness: неизвестный режим")
    modes = (participation, structuring, openness)

    validate_art_001(data.get("art_001"), errors)
    validate_environment(data.get("environment_access"), openness, errors, warnings)
    validate_art_056(data.get("art_056"), modes, errors, warnings)
    versions = validate_art_057(data.get("art_057"), modes, errors)

    session_ids: list[str] = []
    if status in POST_FIELD_STATUSES:
        if data.get("art_058") is None:
            errors.append("art_058: обязателен после фактического поля")
        else:
            session_ids = validate_art_058(data.get("art_058"), modes, versions, errors, warnings)
    elif data.get("art_058") is not None:
        session_ids = validate_art_058(data.get("art_058"), modes, versions, errors, warnings)
        warnings.append("art_058: присутствует до post-field статуса; проверьте корректность состояния")

    if status in RELEASE_STATUSES:
        if data.get("art_059") is None:
            errors.append("art_059: обязателен для complete/partial")
        else:
            validate_art_059(data.get("art_059"), status, errors, warnings)
    elif data.get("art_059") is not None:
        validate_art_059(data.get("art_059"), status, errors, warnings)

    approved_gates, gated_sessions = gate_records(data.get("human_gates"), errors)
    if status in {
        "ready_for_human_fieldwork", "awaiting_human_materials", *POST_FIELD_STATUSES,
    }:
        missing = BASE_GATES - approved_gates
        if missing:
            errors.append(f"human_gates: не утверждены {', '.join(sorted(missing))}")
    for session_id in session_ids:
        if session_id not in gated_sessions:
            errors.append(f"human_gates: нет approved session_execution для {session_id}")
    if status in RELEASE_STATUSES and "release_and_route" not in approved_gates:
        errors.append("human_gates: для complete/partial требуется approved release_and_route")

    if not isinstance(data.get("limitations"), list):
        errors.append("limitations: ожидается список")
    validate_routing(data.get("routing"), errors, warnings)
    scan_forbidden(data, "package", errors)
    return errors, warnings


def load_json(path: str) -> Any:
    if path == "-":
        return json.load(sys.stdin)
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМА-019")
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
