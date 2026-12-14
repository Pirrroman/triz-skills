#!/usr/bin/env python3
"""Validate a JSON package implementing ART-050/051 for ATOM-040."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


EXECUTION_STATUSES = {
    "qualifying",
    "drafting",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
MAP_MODES = {"rich_picture", "structured_integration_map"}
EXECUTION_MODES = {"analyst_assisted", "collaborative"}
KNOWLEDGE_STATUSES = {
    "observed_fact_or_data",
    "participant_claim",
    "imported_specialized_result",
    "analytical_hypothesis",
    "unknown",
}
BOUNDARY_STATUSES = {"inside", "outside", "interface"}
SOURCE_TYPES = {
    "project_artifact",
    "external_document",
    "public_source",
    "interview",
    "workshop",
    "dataset",
    "other",
}
STALENESS_STATUSES = {"current", "stale", "unknown"}
RELATION_CLASSES = {
    "general_interaction",
    "observed_flow",
    "participant_asserted_relation",
    "causal_hypothesis",
    "imported_causal_relation",
    "imported_network_relation",
    "imported_dynamic_relation",
    "imported_scenario_relation",
    "semantic_relation",
}
VALIDATION_STATUSES = {
    "not_requested",
    "pending",
    "partially_validated",
    "validated",
    "needs_revision",
}
IMPORTED_RELATION_ATOMS = {
    "imported_causal_relation": "034",
    "imported_network_relation": "038",
    "imported_dynamic_relation": "033",
    "imported_scenario_relation": "036",
}
GENERIC_RELATION_LABELS = {
    "влияет",
    "связано",
    "связан",
    "связана",
    "related",
    "influences",
}
PLAYBOOK_NODES = {
    "PB-001": "PB1-N035",
    "PB-002": "PB2-N024",
}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_nonempty(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def require_dict(parent: dict[str, Any], key: str, path: str, report: Report) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        report.error(f"{path}.{key}", "ожидался объект")
        return {}
    return value


def require_list(parent: dict[str, Any], key: str, path: str, report: Report) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        report.error(f"{path}.{key}", "ожидался массив")
        return []
    return value


def require_fields(obj: dict[str, Any], fields: list[str], path: str, report: Report) -> None:
    for field in fields:
        if not is_nonempty(obj.get(field)):
            report.error(f"{path}.{field}", "обязательное поле отсутствует или пусто")


def validate_enum(value: Any, allowed: set[str], path: str, report: Report) -> None:
    if value not in allowed:
        report.error(path, f"недопустимое значение {value!r}; допустимо: {sorted(allowed)}")


def validate_refs(
    refs: Any,
    known_ids: set[str],
    path: str,
    report: Report,
    *,
    require_nonempty: bool = False,
) -> None:
    if not isinstance(refs, list):
        report.error(path, "ожидался массив")
        return
    if require_nonempty and not refs:
        report.error(path, "нужна хотя бы одна ссылка")
    for ref in refs:
        if str(ref) not in known_ids:
            report.error(path, f"ссылка на неизвестный ИД {ref!r}")


def validate_package(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$", "корневое значение должно быть объектом")
        return report

    if data.get("schema_version") != "0.1":
        report.error("$.schema_version", "ожидалась версия схемы '0.1'")
    if data.get("method_card_version") != "0.2":
        report.error("$.method_card_version", "ожидалась версия карточки АТОМА-040 '0.2'")
    if str(data.get("atom")) != "040":
        report.error("$.atom", "пакет должен относиться к атому '040'")

    execution = require_dict(data, "execution", "$", report)
    validate_enum(execution.get("status"), EXECUTION_STATUSES, "$.execution.status", report)
    validate_enum(execution.get("map_mode"), MAP_MODES, "$.execution.map_mode", report)
    validate_enum(execution.get("execution_mode"), EXECUTION_MODES, "$.execution.execution_mode", report)

    route_context = require_dict(data, "route_context", "$", report)
    playbook_id = route_context.get("playbook_id")
    if is_nonempty(playbook_id):
        if playbook_id not in PLAYBOOK_NODES:
            report.error(
                "$.route_context.playbook_id",
                f"поддерживаются только утверждённые контексты {sorted(PLAYBOOK_NODES)}",
            )
        else:
            expected_node = PLAYBOOK_NODES[str(playbook_id)]
            if route_context.get("node_id") != expected_node:
                report.error(
                    "$.route_context.node_id",
                    f"для {playbook_id} ожидался узел {expected_node}",
                )
        require_fields(
            route_context,
            ["art_134_ref", "inclusion_condition", "downstream_join"],
            "$.route_context",
            report,
        )
        if route_context.get("selected_by_atom_016") is not True:
            report.error(
                "$.route_context.selected_by_atom_016",
                "playbook-контекст требует адаптации маршрута атомом 016",
            )
        if "080" not in str(route_context.get("downstream_join", "")):
            report.error(
                "$.route_context.downstream_join",
                "для узла 040 в PB-001/PB-002 ожидается целевой join атома 080",
            )

    source_registry = require_list(data, "source_registry", "$", report)
    source_ids: set[str] = set()
    external_source_without_art_004 = False
    for index, source in enumerate(source_registry):
        path = f"$.source_registry[{index}]"
        if not isinstance(source, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(
            source,
            ["id", "source_type", "source_ref", "knowledge_status", "context_or_period", "limitations"],
            path,
            report,
        )
        source_id = str(source.get("id", ""))
        if source_id in source_ids:
            report.error(f"{path}.id", "дублирующийся ИД источника")
        elif source_id:
            source_ids.add(source_id)
        validate_enum(source.get("source_type"), SOURCE_TYPES, f"{path}.source_type", report)
        validate_enum(source.get("knowledge_status"), KNOWLEDGE_STATUSES, f"{path}.knowledge_status", report)
        if source.get("source_type") in {"external_document", "public_source"} and not is_nonempty(
            source.get("art_004_ref")
        ):
            external_source_without_art_004 = True
            if execution.get("status") == "complete":
                report.error(
                    f"{path}.art_004_ref",
                    "внешний/документальный факт требует ссылки на обновлённый АРТ-004",
                )

    system_map = require_dict(data, "system_map", "$", report)
    handoff = require_dict(data, "handoff_package", "$", report)
    validation = require_dict(data, "human_validation", "$", report)
    validate_enum(validation.get("status"), VALIDATION_STATUSES, "$.human_validation.status", report)

    if execution.get("status") == "complete" and validation.get("status") != "validated":
        report.error(
            "$.execution.status",
            "статус complete допустим только после human_validation.status=validated",
        )

    require_fields(
        system_map,
        [
            "map_id",
            "version",
            "created_at",
            "updated_at",
            "focus_question",
            "supported_decision",
            "audience",
            "owner",
            "map_mode",
            "execution_mode",
            "context",
        ],
        "$.system_map",
        report,
    )
    if system_map.get("map_mode") != execution.get("map_mode"):
        report.error("$.system_map.map_mode", "значение должно совпадать с $.execution.map_mode")
    if system_map.get("execution_mode") != execution.get("execution_mode"):
        report.error(
            "$.system_map.execution_mode",
            "значение должно совпадать с $.execution.execution_mode",
        )

    context = require_dict(system_map, "context", "$.system_map", report)
    require_fields(
        context,
        ["content_scope", "time_scope", "organizational_or_geographic_scope"],
        "$.system_map.context",
        report,
    )

    boundary = require_dict(system_map, "boundary", "$.system_map", report)
    require_fields(
        boundary,
        ["inclusion_rule", "scope_rationale", "boundary_implications"],
        "$.system_map.boundary",
        report,
    )
    for key in ["inside", "outside", "interfaces", "alternative_boundaries"]:
        require_list(boundary, key, "$.system_map.boundary", report)
    if not boundary.get("alternative_boundaries") and not is_nonempty(boundary.get("alternative_boundary_note")):
        report.warn(
            "$.system_map.boundary",
            "нет альтернативной границы и объяснения её неприменимости",
        )

    perspectives = require_list(system_map, "perspectives", "$.system_map", report)
    if not perspectives:
        report.error("$.system_map.perspectives", "нужна хотя бы одна перспектива")
    perspective_ids: set[str] = set()
    for index, perspective in enumerate(perspectives):
        path = f"$.system_map.perspectives[{index}]"
        if not isinstance(perspective, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(
            perspective,
            [
                "id",
                "name",
                "holder_or_group",
                "context",
                "participation_or_confirmation",
                "source_refs",
                "representation_limits",
            ],
            path,
            report,
        )
        require_list(perspective, "disagreements", path, report)
        if is_nonempty(perspective.get("id")):
            perspective_ids.add(str(perspective["id"]))
        validate_refs(perspective.get("source_refs"), source_ids, f"{path}.source_refs", report, require_nonempty=True)

    imported_layers = require_list(system_map, "imported_layers", "$.system_map", report)
    imported_by_id: dict[str, dict[str, Any]] = {}
    imported_atoms: set[str] = set()
    for index, layer in enumerate(imported_layers):
        path = f"$.system_map.imported_layers[{index}]"
        if not isinstance(layer, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(
            layer,
            [
                "id",
                "origin_atom",
                "artifact_id",
                "artifact_version",
                "scope",
                "semantics_preserved",
                "imported_at",
                "staleness_status",
            ],
            path,
            report,
        )
        require_list(layer, "view_refs", path, report)
        layer_id = str(layer.get("id", ""))
        if layer_id:
            imported_by_id[layer_id] = layer
        if is_nonempty(layer.get("origin_atom")):
            imported_atoms.add(str(layer["origin_atom"]).zfill(3))
        if layer.get("semantics_preserved") is not True:
            report.error(f"{path}.semantics_preserved", "должно быть true")
        validate_enum(layer.get("staleness_status"), STALENESS_STATUSES, f"{path}.staleness_status", report)

    elements = require_list(system_map, "elements", "$.system_map", report)
    if not elements and execution.get("map_mode") == "structured_integration_map":
        report.error("$.system_map.elements", "нужен хотя бы один элемент")
    element_ids: set[str] = set()
    stakeholder_assessment_found = False
    for index, element in enumerate(elements):
        path = f"$.system_map.elements[{index}]"
        if not isinstance(element, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(
            element,
            [
                "id",
                "name",
                "type_or_role",
                "layer",
                "boundary_status",
                "perspective_refs",
                "knowledge_status",
                "source_refs",
                "confidence_or_limitation",
            ],
            path,
            report,
        )
        element_id = str(element.get("id", ""))
        if element_id in element_ids:
            report.error(f"{path}.id", "дублирующийся ИД элемента")
        elif element_id:
            element_ids.add(element_id)
        validate_enum(element.get("boundary_status"), BOUNDARY_STATUSES, f"{path}.boundary_status", report)
        validate_enum(element.get("knowledge_status"), KNOWLEDGE_STATUSES, f"{path}.knowledge_status", report)
        validate_refs(
            element.get("perspective_refs"),
            perspective_ids,
            f"{path}.perspective_refs",
            report,
            require_nonempty=True,
        )
        validate_refs(
            element.get("source_refs"),
            source_ids,
            f"{path}.source_refs",
            report,
            require_nonempty=True,
        )
        if any(key in element for key in ["interest", "influence", "position", "power"]):
            stakeholder_assessment_found = True

    if stakeholder_assessment_found and "009" not in imported_atoms:
        report.error(
            "$.system_map.elements",
            "оценки интереса/влияния/позиции/власти требуют импортированного слоя атома 009",
        )

    relations = require_list(system_map, "relations", "$.system_map", report)
    if not relations:
        if execution.get("status") == "complete" and execution.get("map_mode") == "structured_integration_map":
            report.error("$.system_map.relations", "завершённая системная карта не может быть без отношений")
        elif execution.get("map_mode") == "structured_integration_map":
            report.warn("$.system_map.relations", "отношения пока не зафиксированы")
    relation_ids: set[str] = set()
    for index, relation in enumerate(relations):
        path = f"$.system_map.relations[{index}]"
        if not isinstance(relation, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(
            relation,
            [
                "id",
                "source_element_id",
                "target_element_id",
                "relation_class",
                "label",
                "direction",
                "perspective_refs",
                "knowledge_status",
                "source_refs",
                "temporal_note",
                "validation_status",
                "limitations",
            ],
            path,
            report,
        )
        relation_id = str(relation.get("id", ""))
        if relation_id in relation_ids:
            report.error(f"{path}.id", "дублирующийся ИД отношения")
        elif relation_id:
            relation_ids.add(relation_id)
        for endpoint in ["source_element_id", "target_element_id"]:
            if str(relation.get(endpoint, "")) not in element_ids:
                report.error(f"{path}.{endpoint}", "ссылка на неизвестный элемент")
        relation_class = relation.get("relation_class")
        validate_enum(relation_class, RELATION_CLASSES, f"{path}.relation_class", report)
        validate_enum(relation.get("knowledge_status"), KNOWLEDGE_STATUSES, f"{path}.knowledge_status", report)
        validate_refs(
            relation.get("perspective_refs"),
            perspective_ids,
            f"{path}.perspective_refs",
            report,
            require_nonempty=True,
        )
        validate_refs(
            relation.get("source_refs"),
            source_ids,
            f"{path}.source_refs",
            report,
            require_nonempty=True,
        )
        if str(relation.get("label", "")).strip().lower() in GENERIC_RELATION_LABELS:
            report.warn(f"{path}.label", "слишком общий тип связи; назвать предметное взаимодействие")
        if relation_class == "observed_flow":
            require_fields(relation, ["flow_object", "period_or_window", "unit_or_proxy"], path, report)
        if relation_class == "causal_hypothesis":
            if relation.get("knowledge_status") != "analytical_hypothesis":
                report.error(f"{path}.knowledge_status", "causal_hypothesis требует analytical_hypothesis")
            if str(relation.get("next_atom", "")).zfill(3) != "034":
                report.error(f"{path}.next_atom", "causal_hypothesis должна маршрутизироваться в атом 034")
        if relation_class in IMPORTED_RELATION_ATOMS:
            expected_atom = IMPORTED_RELATION_ATOMS[relation_class]
            layer_id = str(relation.get("imported_layer_ref", ""))
            layer = imported_by_id.get(layer_id)
            if not layer:
                report.error(f"{path}.imported_layer_ref", "требуется ссылка на импортированный слой")
            elif str(layer.get("origin_atom", "")).zfill(3) != expected_atom:
                report.error(
                    f"{path}.imported_layer_ref",
                    f"ожидался слой атома {expected_atom}",
                )

    for key in [
        "external_influences",
        "disagreements",
        "unknowns",
        "views",
        "rich_pictures",
        "intervention_hypotheses",
        "change_log",
    ]:
        require_list(system_map, key, "$.system_map", report)
    if not is_nonempty(system_map.get("legend")):
        report.error("$.system_map.legend", "обязательная легенда отсутствует или пуста")

    views = system_map.get("views", []) if isinstance(system_map.get("views"), list) else []
    view_ids: set[str] = set()
    for index, view in enumerate(views):
        path = f"$.system_map.views[{index}]"
        if not isinstance(view, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(view, ["id", "name", "purpose", "view_type", "legend", "format_or_ref"], path, report)
        require_list(view, "element_refs", path, report)
        require_list(view, "relation_refs", path, report)
        view_id = str(view.get("id", ""))
        if view_id in view_ids:
            report.error(f"{path}.id", "дублирующийся ИД представления")
        elif view_id:
            view_ids.add(view_id)
        validate_refs(view.get("element_refs"), element_ids, f"{path}.element_refs", report)
        validate_refs(view.get("relation_refs"), relation_ids, f"{path}.relation_refs", report)
        if execution.get("map_mode") == "structured_integration_map" and view.get("informal") is True:
            report.warn(path, "неформальный вид не заменяет структурированное представление ядра")

    for index, layer in enumerate(imported_layers):
        if not isinstance(layer, dict):
            continue
        validate_refs(
            layer.get("view_refs"),
            view_ids,
            f"$.system_map.imported_layers[{index}].view_refs",
            report,
        )

    rich_pictures = (
        system_map.get("rich_pictures", []) if isinstance(system_map.get("rich_pictures"), list) else []
    )
    rich_picture_ids: set[str] = set()
    for index, picture in enumerate(rich_pictures):
        path = f"$.system_map.rich_pictures[{index}]"
        if not isinstance(picture, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(
            picture,
            [
                "id",
                "original_ref",
                "author_or_group",
                "created_at",
                "context",
                "legend",
                "interpretation_notes",
                "interpreter",
                "confirmation_status",
                "version_kind",
            ],
            path,
            report,
        )
        require_list(picture, "extracted_statement_refs", path, report)
        picture_id = str(picture.get("id", ""))
        if picture_id in rich_picture_ids:
            report.error(f"{path}.id", "дублирующийся ИД богатой картины")
        elif picture_id:
            rich_picture_ids.add(picture_id)
    if execution.get("map_mode") == "rich_picture" and not rich_pictures:
        report.error("$.system_map.rich_pictures", "режим rich_picture требует хотя бы одну богатую картину")

    if execution.get("status") == "complete" and not system_map.get("views"):
        if execution.get("map_mode") == "structured_integration_map":
            report.error("$.system_map.views", "завершённая структурированная карта требует представление ядра")
    if execution.get("status") == "complete" and not system_map.get("change_log"):
        report.error("$.system_map.change_log", "завершённая карта должна иметь журнал версии")

    for index, hypothesis in enumerate(system_map.get("intervention_hypotheses", [])):
        path = f"$.system_map.intervention_hypotheses[{index}]"
        if not isinstance(hypothesis, dict):
            report.error(path, "ожидался объект")
            continue
        require_fields(
            hypothesis,
            [
                "id",
                "if_change",
                "possible_effect",
                "assumed_mechanism",
                "observed_basis",
                "knowledge_status",
                "validation_status",
            ],
            path,
            report,
        )
        require_list(hypothesis, "assumptions", path, report)
        require_list(hypothesis, "possible_side_effect_chains", path, report)
        require_list(hypothesis, "next_atoms", path, report)
        if hypothesis.get("knowledge_status") != "analytical_hypothesis":
            report.error(f"{path}.knowledge_status", "гипотеза вмешательства должна иметь analytical_hypothesis")
        if not isinstance(hypothesis.get("next_atoms"), list) or not hypothesis.get("next_atoms"):
            report.error(f"{path}.next_atoms", "нужен хотя бы один следующий атом проверки")

    require_fields(
        handoff,
        [
            "purpose",
            "supported_decision",
            "map_mode",
            "execution_mode",
            "boundary_summary",
            "boundary_critique",
            "perspective_summary",
            "representation_limits",
            "system_map_ref",
            "system_overview",
            "legend",
        ],
        "$.handoff_package",
        report,
    )
    for key in [
        "view_refs",
        "rich_picture_refs",
        "key_claim_provenance",
        "agreements",
        "conflicts",
        "unknowns",
        "imported_result_refs",
        "intervention_hypotheses",
        "follow_up_questions",
        "limitations",
        "validation_log",
        "recommended_routes",
    ]:
        require_list(handoff, key, "$.handoff_package", report)
    validate_refs(handoff.get("view_refs"), view_ids, "$.handoff_package.view_refs", report)
    validate_refs(
        handoff.get("rich_picture_refs"),
        rich_picture_ids,
        "$.handoff_package.rich_picture_refs",
        report,
    )
    if execution.get("status") == "complete" and execution.get("map_mode") == "structured_integration_map":
        if not handoff.get("view_refs"):
            report.error("$.handoff_package.view_refs", "нужна ссылка хотя бы на одно представление ядра")
    if execution.get("map_mode") == "rich_picture" and not handoff.get("rich_picture_refs"):
        report.error("$.handoff_package.rich_picture_refs", "режим rich_picture требует ссылку на богатую картину")
    if handoff.get("map_mode") != execution.get("map_mode"):
        report.error("$.handoff_package.map_mode", "значение должно совпадать с $.execution.map_mode")
    if handoff.get("execution_mode") != execution.get("execution_mode"):
        report.error("$.handoff_package.execution_mode", "значение должно совпадать с $.execution.execution_mode")

    if execution.get("execution_mode") == "collaborative":
        participants = validation.get("validated_by")
        if not isinstance(participants, list) or not participants:
            report.warn(
                "$.human_validation.validated_by",
                "для совместного режима не зафиксированы участники валидации",
            )
    for key in ["validated_by", "decisions", "open_disputes"]:
        require_list(validation, key, "$.human_validation", report)
    if validation.get("status") == "validated":
        validators = validation.get("validated_by")
        if not isinstance(validators, list) or not validators:
            report.error(
                "$.human_validation.validated_by",
                "статус validated требует хотя бы одного валидатора",
            )

    if execution.get("status") == "complete" and not data.get("source_registry"):
        report.error("$.source_registry", "завершённый пакет должен содержать происхождение входов")
    if execution.get("status") != "complete" and external_source_without_art_004:
        report.warn(
            "$.source_registry",
            "для внешних/документальных фактов до завершения потребуется ссылка на обновлённый АРТ-004",
        )

    return report


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Использование: validate_system_map_package.py PACKAGE.json", file=sys.stderr)
        return 2

    path = Path(argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ОШИБКА: файл не найден: {path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ОШИБКА JSON: {exc}", file=sys.stderr)
        return 2

    report = validate_package(data)
    for message in report.errors:
        print(f"ОШИБКА: {message}")
    for message in report.warnings:
        print(f"ПРЕДУПРЕЖДЕНИЕ: {message}")

    if report.errors:
        print(f"НЕ ПРОЙДЕНО: ошибок {len(report.errors)}, предупреждений {len(report.warnings)}")
        return 1

    print(f"ПРОЙДЕНО: ошибок 0, предупреждений {len(report.warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
