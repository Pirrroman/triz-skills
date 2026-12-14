#!/usr/bin/env python3
"""Validate a machine-readable ATOM-041 brainstorming package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


STATUSES = {
    "qualifying",
    "preparation_complete_session_pending",
    "session_completed_processing_pending",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
MODES = {"classic_group", "individual_then_group", "remote_human"}
HUMAN_IDEA_ORIGINS = {"human_participant", "mixed_confirmed"}
ALL_ORIGINS = HUMAN_IDEA_ORIGINS | {"machine_stimulus", "unknown"}
FORBIDDEN_RANKING_KEYS = {
    "score",
    "rank",
    "priority",
    "winner",
    "selected",
    "quality_rating",
    "shortlist",
}
UNIVERSAL_NORM_KEYS = {"idea_quota", "participant_target", "universal_duration"}
SCHEMA_VERSIONS = {"0.1", "0.2"}
CURRENT_ARTIFACT_SCHEMAS = {
    "АРТ-135": "0.1",
    "АРТ-136": "0.1",
    "АРТ-137": "1.6",
    "АРТ-138": "0.1",
}
PB001_CONTEXT = {
    "playbook_id": "PB-001",
    "playbook_version": "1.0",
    "core_version": "1.14",
    "node_id": "PB1-N037",
    "predecessor_node_id": "PB1-N036",
    "node_atom_version": "0.2",
}


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and len(value) > 0


def validate(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ["Корень пакета должен быть объектом JSON."], warnings

    schema_version = data.get("schema_version")
    if schema_version not in SCHEMA_VERSIONS:
        errors.append("schema_version должен быть '0.2' или совместимым прежним '0.1'.")
    elif schema_version == "0.1":
        warnings.append("Пакет использует прежнюю схему 0.1; при следующем изменении переведите его на 0.2.")

    if data.get("atom_id") != "041":
        errors.append("atom_id должен быть '041'.")

    if schema_version == "0.2":
        if data.get("atom_version") != "0.2":
            errors.append("Для схемы пакета 0.2 atom_version должен быть '0.2'.")
        artifact_schemas = data.get("artifact_schema_versions")
        if not isinstance(artifact_schemas, dict):
            errors.append("artifact_schema_versions должен фиксировать версии АРТ-135–138.")
        else:
            for artifact_id, expected in CURRENT_ARTIFACT_SCHEMAS.items():
                if artifact_schemas.get(artifact_id) != expected:
                    errors.append(
                        f"artifact_schema_versions[{artifact_id!r}] должен быть {expected!r}."
                    )

    forbidden_root = sorted(FORBIDDEN_RANKING_KEYS.intersection(data.keys()))
    if forbidden_root:
        errors.append(f"Пакет содержит запрещённые поля ранжирования: {forbidden_root}.")

    playbook_context = data.get("playbook_context")
    if playbook_context is not None:
        if not isinstance(playbook_context, dict):
            errors.append("playbook_context должен быть объектом или null.")
        else:
            for key in ("playbook_id", "playbook_version", "core_version", "node_id", "node_atom_version"):
                if not nonempty_string(playbook_context.get(key)):
                    errors.append(f"playbook_context.{key} должен быть непустой строкой.")
            if playbook_context.get("playbook_id") == "PB-001":
                for key, expected in PB001_CONTEXT.items():
                    if playbook_context.get(key) != expected:
                        errors.append(f"Для PB-001 playbook_context.{key} должен быть {expected!r}.")

    status = data.get("status")
    if status not in STATUSES:
        errors.append(f"Неизвестный status: {status!r}.")

    specification = data.get("specification")
    if not isinstance(specification, dict):
        errors.append("specification должен быть объектом АРТ-135.")
        specification = {}
    elif specification.get("artifact_id") != "АРТ-135":
        errors.append("specification.artifact_id должен быть 'АРТ-135'.")

    if status in {
        "preparation_complete_session_pending",
        "session_completed_processing_pending",
        "draft_pending_human_validation",
        "complete",
    }:
        for key in (
            "version",
            "generation_goal",
            "dependent_decision",
            "completion_criterion",
            "postprocessing_plan",
        ):
            if not nonempty_string(specification.get(key)):
                errors.append(f"specification.{key} должен быть непустой строкой.")
        if not nonempty_list(specification.get("focus_questions")):
            errors.append("specification.focus_questions должен содержать вопрос.")
        mode = specification.get("mode")
        if mode not in MODES:
            errors.append(f"Недопустимый specification.mode: {mode!r}.")
        elif mode != "individual_then_group" and not nonempty_string(specification.get("mode_rationale")):
            errors.append(
                "Для classic_group или remote_human specification.mode_rationale должен объяснять контекстное основание."
            )
        if not isinstance(specification.get("fact_pack"), dict):
            errors.append("specification.fact_pack должен разделять факты, гипотезы, неизвестности и стимулы.")
        else:
            fact_pack = specification["fact_pack"]
            for key in ("facts", "hypotheses", "unknowns", "stimuli"):
                if not isinstance(fact_pack.get(key), list):
                    errors.append(f"specification.fact_pack.{key} должен быть массивом.")
            for index, stimulus in enumerate(fact_pack.get("stimuli", []) or []):
                prefix = f"specification.fact_pack.stimuli[{index}]"
                if not isinstance(stimulus, dict):
                    errors.append(f"{prefix} должен быть объектом с происхождением.")
                    continue
                if stimulus.get("origin_type") != "machine_stimulus":
                    errors.append(f"{prefix}.origin_type должен быть 'machine_stimulus'.")
                if not nonempty_string(stimulus.get("text")):
                    errors.append(f"{prefix}.text должен быть непустой строкой.")
                if not nonempty_string(stimulus.get("planned_use")):
                    errors.append(f"{prefix}.planned_use должен объяснять предъявление или хранение стимула.")
        if not isinstance(specification.get("recording"), dict):
            errors.append("specification.recording должен описывать фиксацию и доступ.")
        if not nonempty_list(specification.get("rules")):
            errors.append("specification.rules должен содержать правила сессии.")
        if not nonempty_list(specification.get("phases")):
            errors.append("specification.phases должен содержать фазы сессии.")

    if status == "preparation_complete_session_pending":
        if data.get("primary_protocol") not in (None, {}):
            warnings.append("До сессии primary_protocol обычно должен отсутствовать.")
        if data.get("ideas") not in (None, []):
            errors.append("До человеческой сессии ideas должен быть пустым.")
        if data.get("handoff") not in (None, {}):
            warnings.append("До сессии итоговый АРТ-138 обычно отсутствует.")

    primary = data.get("primary_protocol")
    ideas = data.get("ideas", [])
    handoff = data.get("handoff")

    if ideas is None:
        ideas = []
    if not isinstance(ideas, list):
        errors.append("ideas должен быть массивом записей АРТ-137.")
        ideas = []

    if status in {
        "session_completed_processing_pending",
        "draft_pending_human_validation",
        "complete",
    }:
        if not isinstance(primary, dict):
            errors.append("После сессии primary_protocol должен быть объектом АРТ-136.")
            primary = {}
        elif primary.get("artifact_id") != "АРТ-136":
            errors.append("primary_protocol.artifact_id должен быть 'АРТ-136'.")

    if isinstance(primary, dict) and primary:
        origin = primary.get("actual_human_session_occurred")
        if origin is not True:
            errors.append("primary_protocol должен явно подтверждать фактическую человеческую сессию.")
        if not nonempty_string(primary.get("human_facilitator_id")):
            errors.append("primary_protocol.human_facilitator_id обязателен.")
        if not nonempty_list(primary.get("participant_ids")):
            errors.append("primary_protocol.participant_ids должен содержать реальных участников.")
        if not nonempty_list(primary.get("source_files")):
            errors.append("primary_protocol.source_files должен ссылаться на фактические материалы.")
        if not nonempty_list(primary.get("fragments")):
            errors.append("primary_protocol.fragments должен содержать первичные записи.")
        if primary.get("recording_permission_confirmed") is not True:
            errors.append("Не подтверждено разрешение на фиксацию/обработку материалов.")

    fragment_ids: set[str] = set()
    if isinstance(primary, dict):
        for index, fragment in enumerate(primary.get("fragments", []) or []):
            prefix = f"primary_protocol.fragments[{index}]"
            if not isinstance(fragment, dict):
                errors.append(f"{prefix} должен быть объектом.")
                continue
            fragment_id = fragment.get("id")
            if not nonempty_string(fragment_id):
                errors.append(f"{prefix}.id обязателен.")
            elif fragment_id in fragment_ids:
                errors.append(f"Дублирующийся первичный fragment id: {fragment_id}.")
            else:
                fragment_ids.add(fragment_id)
            if not nonempty_string(fragment.get("original_text")):
                errors.append(f"{prefix}.original_text должен сохранять исходную запись.")
            origin_type = fragment.get("origin_type")
            if origin_type not in ALL_ORIGINS:
                warnings.append(f"{prefix}.origin_type не классифицирован.")

    idea_ids: set[str] = set()
    for index, idea in enumerate(ideas):
        prefix = f"ideas[{index}]"
        if not isinstance(idea, dict):
            errors.append(f"{prefix} должен быть объектом.")
            continue
        if idea.get("artifact_id") != "АРТ-137":
            errors.append(f"{prefix}.artifact_id должен быть 'АРТ-137'.")
        idea_id = idea.get("idea_id")
        if not nonempty_string(idea_id):
            errors.append(f"{prefix}.idea_id обязателен.")
        elif idea_id in idea_ids:
            errors.append(f"Дублирующийся idea_id: {idea_id}.")
        else:
            idea_ids.add(idea_id)
        if not nonempty_string(idea.get("original_text")):
            errors.append(f"{prefix}.original_text обязателен.")
        if not nonempty_string(idea.get("normalized_text")):
            errors.append(f"{prefix}.normalized_text обязателен.")
        refs = idea.get("primary_fragment_ids")
        if not nonempty_list(refs):
            errors.append(f"{prefix}.primary_fragment_ids должен содержать трассировку.")
        else:
            missing = [ref for ref in refs if ref not in fragment_ids]
            if missing:
                errors.append(f"{prefix} ссылается на отсутствующие первичные фрагменты: {missing}.")
        origin_type = idea.get("origin_type")
        if origin_type not in HUMAN_IDEA_ORIGINS:
            errors.append(f"{prefix}.origin_type={origin_type!r} нельзя включать в человеческий АРТ-137.")
        forbidden = sorted(FORBIDDEN_RANKING_KEYS.intersection(idea.keys()))
        if forbidden:
            errors.append(f"{prefix} содержит запрещённые поля ранжирования: {forbidden}.")

    if status == "complete":
        facilitator = specification.get("human_facilitator", {})
        if not isinstance(facilitator, dict) or facilitator.get("confirmed") is not True:
            errors.append("Для complete человеческий ведущий должен быть подтверждён в АРТ-135.")
        if specification.get("participants_confirmed") is not True:
            errors.append("Для complete участники должны быть подтверждены в АРТ-135.")
        if specification.get("human_approved") is not True:
            errors.append("Для complete АРТ-135 должен быть утверждён человеком.")
        if not ideas:
            errors.append("Для complete реестр АРТ-137 не может быть пустым.")
        if not isinstance(handoff, dict):
            errors.append("Для complete handoff должен быть объектом АРТ-138.")
            handoff = {}
        elif handoff.get("artifact_id") != "АРТ-138":
            errors.append("handoff.artifact_id должен быть 'АРТ-138'.")
        if isinstance(handoff, dict):
            if not nonempty_list(handoff.get("ready_for")):
                errors.append("handoff.ready_for должен указывать следующий маршрут 042–058.")
            if not nonempty_list(handoff.get("not_evaluated")):
                errors.append("handoff.not_evaluated должен явно фиксировать отсутствие оценки.")
            forbidden = sorted(FORBIDDEN_RANKING_KEYS.intersection(handoff.keys()))
            if forbidden:
                errors.append(f"handoff содержит запрещённые поля ранжирования: {forbidden}.")

    for scope_name, scope in (("specification", specification), ("handoff", handoff)):
        if isinstance(scope, dict):
            norm_keys = sorted(UNIVERSAL_NORM_KEYS.intersection(scope.keys()))
            if norm_keys:
                warnings.append(f"{scope_name} содержит универсальные нормы без локального основания: {norm_keys}.")

    if not isinstance(data.get("human_decisions", []), list):
        errors.append("human_decisions должен быть массивом.")
    if not isinstance(data.get("routing", []), list):
        errors.append("routing должен быть массивом.")
    if not isinstance(data.get("telemetry", {}), dict):
        errors.append("telemetry должен быть объектом.")

    return errors, warnings


def valid_specification() -> dict[str, Any]:
    return {
        "artifact_id": "АРТ-135",
        "version": "0.1",
        "source_refs": ["АРТ-131:v1"],
        "generation_goal": "Расширить пространство способов достижения результата.",
        "dependent_decision": "Выбрать направления дальнейшего развития после 041.",
        "focus_questions": ["Как обеспечить требуемый результат без фиксации на текущем способе?"],
        "idea_space_boundaries": ["Сценарий пользователя"],
        "mandatory_constraints": [],
        "preferences": [],
        "mode": "individual_then_group",
        "mode_rationale": "Предпочтительная базовая архитектура для обычной дивергентной задачи.",
        "reverse_prompt": None,
        "human_facilitator": {"id": "FAC-1", "confirmed": True},
        "participant_profiles": ["пользователь", "предметный эксперт"],
        "participants_confirmed": True,
        "fact_pack": {"facts": [], "hypotheses": [], "unknowns": [], "stimuli": []},
        "rules": ["Отложить оценку до завершения генерации."],
        "phases": ["Индивидуальная фиксация", "Групповое развитие"],
        "recording": {"method": "доска", "access_rule": "по ролям", "permission_confirmed": True},
        "completion_criterion": "Сессия завершена по решению человеческого ведущего.",
        "postprocessing_plan": "Сохранить первичный слой и создать АРТ-137.",
        "human_approved": True,
    }


def self_test() -> int:
    preparation = {
        "schema_version": "0.2",
        "atom_id": "041",
        "atom_version": "0.2",
        "artifact_schema_versions": dict(CURRENT_ARTIFACT_SCHEMAS),
        "status": "preparation_complete_session_pending",
        "playbook_context": None,
        "specification": valid_specification(),
        "primary_protocol": None,
        "ideas": [],
        "handoff": None,
        "human_decisions": [],
        "routing": [],
        "telemetry": {},
    }
    errors, _ = validate(preparation)
    if errors:
        print("SELF-TEST FAIL: valid preparation rejected", errors)
        return 1

    legacy = dict(preparation)
    legacy["schema_version"] = "0.1"
    legacy.pop("atom_version")
    legacy.pop("artifact_schema_versions")
    errors, warnings = validate(legacy)
    if errors or not any("прежнюю схему" in warning for warning in warnings):
        print("SELF-TEST FAIL: legacy package compatibility broken", errors, warnings)
        return 1

    complete = {
        **preparation,
        "status": "complete",
        "primary_protocol": {
            "artifact_id": "АРТ-136",
            "actual_human_session_occurred": True,
            "human_facilitator_id": "FAC-1",
            "participant_ids": ["P-1", "P-2"],
            "source_files": ["board-export.json"],
            "recording_permission_confirmed": True,
            "fragments": [
                {
                    "id": "F-1",
                    "original_text": "Показывать причину задержки рядом с документом.",
                    "origin_type": "human_participant",
                }
            ],
        },
        "ideas": [
            {
                "artifact_id": "АРТ-137",
                "idea_id": "I-1",
                "primary_fragment_ids": ["F-1"],
                "original_text": "Показывать причину задержки рядом с документом.",
                "normalized_text": "Отображать причину задержки в карточке документа.",
                "origin_type": "human_participant",
            }
        ],
        "handoff": {
            "artifact_id": "АРТ-138",
            "ready_for": ["058"],
            "not_evaluated": ["осуществимость", "ценность", "риски"],
        },
    }
    errors, _ = validate(complete)
    if errors:
        print("SELF-TEST FAIL: valid complete package rejected", errors)
        return 1

    ranked = json.loads(json.dumps(complete, ensure_ascii=False))
    ranked["ideas"][0]["score"] = 10
    errors, _ = validate(ranked)
    if not any("ранжирования" in error for error in errors):
        print("SELF-TEST FAIL: ranked idea accepted")
        return 1

    fake_complete = dict(preparation)
    fake_complete["status"] = "complete"
    errors, _ = validate(fake_complete)
    if not errors:
        print("SELF-TEST FAIL: fake complete package accepted")
        return 1

    unsupported_mode = json.loads(json.dumps(preparation, ensure_ascii=False))
    unsupported_mode["specification"]["mode"] = "classic_group"
    unsupported_mode["specification"]["mode_rationale"] = ""
    errors, _ = validate(unsupported_mode)
    if not any("mode_rationale" in error for error in errors):
        print("SELF-TEST FAIL: non-baseline mode without rationale accepted")
        return 1

    pb001 = json.loads(json.dumps(preparation, ensure_ascii=False))
    pb001["playbook_context"] = dict(PB001_CONTEXT)
    errors, _ = validate(pb001)
    if errors:
        print("SELF-TEST FAIL: valid PB-001 context rejected", errors)
        return 1

    print("SELF-TEST OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, help="Path to JSON package")
    parser.add_argument("--self-test", action="store_true", help="Run internal tests")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if args.path is None:
        parser.error("path is required unless --self-test is used")

    try:
        data = json.loads(args.path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)], "warnings": []}, ensure_ascii=False, indent=2))
        return 1

    errors, warnings = validate(data)
    print(json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
