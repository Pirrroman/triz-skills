#!/usr/bin/env python3
"""Validate a machine-readable ATOM-016 methodological route package."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


MODES = {"preliminary_setup", "research", "rebuild"}
STRATEGIES = {"playbook", "individual"}
ROUTE_STATUSES = {
    "blocked_inputs",
    "architecture_gap",
    "human_decision_required",
    "partial",
    "pending_human_approval",
    "complete",
}
PROCESSING_TYPES = {
    "research",
    "analysis",
    "generation",
    "validation",
    "human_decision",
    "access",
    "already_closed",
    "other",
}
NEED_STATUSES = {
    "uncovered",
    "conditionally_covered",
    "covered",
    "unqualified_candidate",
    "blocked",
    "human_decision",
    "not_require_atom",
    "closed",
}
CANDIDATE_STATUSES = {
    "qualified_ready",
    "qualified_missing_input",
    "qualified_access_unconfirmed",
    "unqualified_candidate",
    "not_required",
}
NODE_QUALIFICATION = {"qualified", "unqualified_candidate"}
NODE_ROLES = {"need", "prerequisite", "integration"}
NODE_STATUSES = {
    "ready",
    "conditionally_ready",
    "blocked",
    "unqualified_candidate",
    "completed",
    "replaced",
    "removed",
}
EDGE_TYPES = {
    "output_input",
    "evidence_dependency",
    "prerequisite",
    "human_gate",
    "integration",
    "rebuild_trigger",
}
EXECUTION_EDGE_TYPES = {
    "output_input",
    "evidence_dependency",
    "prerequisite",
    "integration",
}
INPUT_BINDING_STATUSES = {"available", "planned", "missing", "blocked", "produced_by_016"}
LENS_STATUSES = {"included", "conditional", "skipped", "covered_by_equivalent"}
RELEASE_STATUSES = {
    "forbidden_pending_setup",
    "withheld_pending_readiness",
    "not_required",
    "released",
}
APPROVAL_STATUSES = {"pending", "approved", "rejected"}
BLOCKER_STATUSES = {"open", "resolved", "accepted_risk"}
SETUP_ATOMS = {f"{value:03d}" for value in range(8, 16)}
NON_ATOM_NEED_TYPES = {"human_decision", "access", "already_closed"}
UNKNOWN_VALUES = {"unknown", "неизвестно", "n/a", "na", "?"}
U1_REF_PATTERN = re.compile(
    r"^u1://(?P<catalog>[^@/\s]+)@(?P<catalog_version>[^/\s]+)/Атомы/atom:(?P<atom>\d{3})#card:(?P<card>[^#\s]+)$"
)


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def as_dict(value: Any, path: str, report: Report) -> dict[str, Any]:
    if not isinstance(value, dict):
        report.error(path, "ожидался объект")
        return {}
    return value


def as_list(value: Any, path: str, report: Report) -> list[Any]:
    if not isinstance(value, list):
        report.error(path, "ожидался массив")
        return []
    return value


def require_nonempty(obj: dict[str, Any], keys: Iterable[str], path: str, report: Report) -> None:
    for key in keys:
        if not is_nonempty_string(obj.get(key)):
            report.error(f"{path}.{key}", "обязательная непустая строка")


def require_list(obj: dict[str, Any], key: str, path: str, report: Report) -> list[Any]:
    return as_list(obj.get(key), f"{path}.{key}", report)


def normalize_atom_id(value: Any) -> str:
    if isinstance(value, int):
        return f"{value:03d}"
    text = str(value).strip() if value is not None else ""
    return text.zfill(3) if text.isdigit() and len(text) <= 3 else text


def is_unknown(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() in UNKNOWN_VALUES


def validate_u1_record_ref(value: Any, path: str, atom_id: str, card_version: Any, report: Report) -> None:
    if not is_nonempty_string(value):
        report.error(path, "квалифицированной записи нужна каноническая ссылка U1")
        return
    match = U1_REF_PATTERN.fullmatch(str(value).strip())
    if not match:
        report.error(path, "ожидался формат u1://<catalog>@<version>/Атомы/atom:<NNN>#card:<version>")
        return
    if match.group("atom") != atom_id:
        report.error(path, f"ссылка указывает атом {match.group('atom')}, ожидался {atom_id}")
    if is_nonempty_string(card_version) and match.group("card") != str(card_version).strip():
        report.error(path, f"версия в ссылке {match.group('card')} не совпадает с {card_version}")


def validate_source_reference(
    source: Any,
    path: str,
    route_status: str,
    report: Report,
) -> None:
    if source is None:
        if route_status == "blocked_inputs":
            report.warn(path, "обязательный вход отсутствует и корректно отражён блокировкой")
        else:
            report.error(path, "обязательный вход отсутствует")
        return
    obj = as_dict(source, path, report)
    if obj:
        require_nonempty(obj, ("id", "version"), path, report)


def validate_catalog_reference(
    source: Any,
    path: str,
    route_status: str,
    report: Report,
) -> None:
    if source is None:
        validate_source_reference(source, path, route_status, report)
        return
    obj = as_dict(source, path, report)
    if not obj:
        return
    require_nonempty(obj, ("id", "version", "access_status"), path, report)
    access_status = obj.get("access_status")
    if access_status not in {"readable", "unreadable"}:
        report.error(f"{path}.access_status", "ожидалось readable или unreadable")
    if access_status == "readable":
        require_nonempty(obj, ("locator",), path, report)
    elif route_status != "blocked_inputs":
        report.error(path, "нечитаемый каталог требует route_status blocked_inputs")


def validate_candidate(candidate: Any, path: str, report: Report) -> None:
    obj = as_dict(candidate, path, report)
    if not obj:
        return
    atom_id = normalize_atom_id(obj.get("atom_id"))
    if not re.fullmatch(r"\d{3}", atom_id):
        report.error(f"{path}.atom_id", "ожидался трёхзначный ИД атома")
    status = obj.get("qualification_status")
    if status not in CANDIDATE_STATUSES:
        report.error(
            f"{path}.qualification_status",
            f"ожидалось одно из {sorted(CANDIDATE_STATUSES)}",
        )
    require_nonempty(obj, ("selection_reason",), path, report)
    if status and status.startswith("qualified"):
        if not is_nonempty_string(obj.get("card_version")) or is_unknown(obj.get("card_version")):
            report.error(f"{path}.card_version", "квалифицированному кандидату нужна известная версия карточки")
        validate_u1_record_ref(obj.get("u1_record_ref"), f"{path}.u1_record_ref", atom_id, obj.get("card_version"), report)


def validate_needs(art_132: dict[str, Any], report: Report) -> tuple[dict[str, dict[str, Any]], set[str]]:
    if art_132.get("artifact_id") != "АРТ-132":
        report.error("art_132.artifact_id", "ожидался АРТ-132")
    require_nonempty(art_132, ("version",), "art_132", report)
    needs = require_list(art_132, "needs", "art_132", report)
    need_map: dict[str, dict[str, Any]] = {}
    diagnostic_need_ids: set[str] = set()

    for index, raw_need in enumerate(needs):
        path = f"art_132.needs[{index}]"
        need = as_dict(raw_need, path, report)
        if not need:
            continue
        require_nonempty(
            need,
            (
                "need_id",
                "required_result",
                "object_boundary",
                "decision_dependency",
                "result_class",
                "known_state",
                "sufficiency_criterion",
                "processing_type",
                "status",
            ),
            path,
            report,
        )
        need_id = str(need.get("need_id", "")).strip()
        if need_id:
            if need_id in need_map:
                report.error(f"{path}.need_id", f"дублирующийся ИД {need_id}")
            need_map[need_id] = need
        if not isinstance(need.get("blocking"), bool):
            report.error(f"{path}.blocking", "ожидалось логическое значение")
        processing_type = need.get("processing_type")
        if processing_type not in PROCESSING_TYPES:
            report.error(
                f"{path}.processing_type",
                f"ожидалось одно из {sorted(PROCESSING_TYPES)}",
            )
        status = need.get("status")
        if status not in NEED_STATUSES:
            report.error(f"{path}.status", f"ожидалось одно из {sorted(NEED_STATUSES)}")
        source_refs = require_list(need, "source_refs", path, report)
        if not source_refs:
            report.warn(f"{path}.source_refs", "не указано происхождение потребности")
        candidates = require_list(need, "candidate_atoms", path, report)
        for candidate_index, candidate in enumerate(candidates):
            validate_candidate(candidate, f"{path}.candidate_atoms[{candidate_index}]", report)
        require_list(need, "missing_prerequisites", path, report)
        require_list(need, "related_need_ids", path, report)
        if is_nonempty_string(need.get("criterion_id")):
            diagnostic_need_ids.add(need_id)
            if not is_nonempty_string(need.get("evidence_strength")):
                report.error(f"{path}.evidence_strength", "для criterion_id нужна сила доказательств")
            if not is_nonempty_string(need.get("decision_relevance")):
                report.error(f"{path}.decision_relevance", "для criterion_id нужна значимость для решения")

    return need_map, diagnostic_need_ids


def validate_node(node: Any, path: str, need_ids: set[str], report: Report) -> dict[str, Any]:
    obj = as_dict(node, path, report)
    if not obj:
        return {}
    require_nonempty(
        obj,
        ("node_id", "atom_id", "atom_version", "qualification_status", "route_role", "reason", "node_status"),
        path,
        report,
    )
    atom_id = normalize_atom_id(obj.get("atom_id"))
    if not re.fullmatch(r"\d{3}", atom_id):
        report.error(f"{path}.atom_id", "ожидался трёхзначный ИД атома")
    qualification = obj.get("qualification_status")
    if qualification not in NODE_QUALIFICATION:
        report.error(f"{path}.qualification_status", f"ожидалось одно из {sorted(NODE_QUALIFICATION)}")
    role = obj.get("route_role")
    if role not in NODE_ROLES:
        report.error(f"{path}.route_role", f"ожидалось одно из {sorted(NODE_ROLES)}")
    status = obj.get("node_status")
    if status not in NODE_STATUSES:
        report.error(f"{path}.node_status", f"ожидалось одно из {sorted(NODE_STATUSES)}")
    if qualification == "qualified":
        if is_unknown(obj.get("atom_version")):
            report.error(f"{path}.atom_version", "квалифицированному узлу нужна известная версия атома")
        validate_u1_record_ref(obj.get("u1_record_ref"), f"{path}.u1_record_ref", atom_id, obj.get("atom_version"), report)
    if qualification == "unqualified_candidate" and status not in {"blocked", "unqualified_candidate", "removed"}:
        report.error(path, "неквалифицированный атом должен быть blocked, unqualified_candidate или removed")

    node_need_ids = require_list(obj, "need_ids", path, report)
    for need_id in node_need_ids:
        if need_id not in need_ids:
            report.error(f"{path}.need_ids", f"неизвестная потребность {need_id}")
    require_list(obj, "required_inputs", path, report)
    bindings = require_list(obj, "input_bindings", path, report)
    missing_binding = False
    has_generated_art_001_binding = False
    for binding_index, raw_binding in enumerate(bindings):
        binding_path = f"{path}.input_bindings[{binding_index}]"
        binding = as_dict(raw_binding, binding_path, report)
        if not binding:
            continue
        require_nonempty(binding, ("requirement", "status"), binding_path, report)
        binding_status = binding.get("status")
        if binding_status not in INPUT_BINDING_STATUSES:
            report.error(
                f"{binding_path}.status",
                f"ожидалось одно из {sorted(INPUT_BINDING_STATUSES)}",
            )
        if binding_status in {"planned", "missing", "blocked"}:
            missing_binding = True
        if binding_status == "produced_by_016":
            requirement = str(binding.get("requirement", ""))
            artifact_id = str(binding.get("artifact_id", ""))
            if "АРТ-001" not in requirement and artifact_id != "АРТ-001":
                report.error(binding_path, "produced_by_016 разрешён только для входа АРТ-001")
            has_generated_art_001_binding = True
    if missing_binding and status in {"ready", "completed"}:
        report.error(path, "узел с планируемым/отсутствующим/заблокированным входом не может быть готовым")
    require_list(obj, "expected_outputs", path, report)
    require_list(obj, "tool_access_classes", path, report)
    require_list(obj, "human_gate_ids", path, report)
    require_list(obj, "rebuild_trigger_ids", path, report)
    art_001_ids = require_list(obj, "art_001_ids", path, report)
    if not isinstance(obj.get("requires_art_001"), bool):
        report.error(f"{path}.requires_art_001", "ожидалось логическое значение")
    if obj.get("requires_art_001") is True and not has_generated_art_001_binding:
        report.error(f"{path}.input_bindings", "для требующего задания узла нужен binding АРТ-001 со статусом produced_by_016")
    if obj.get("requires_art_001") is False and has_generated_art_001_binding:
        report.error(f"{path}.input_bindings", "produced_by_016 несовместим с requires_art_001=false")
    if obj.get("requires_art_001") is False and art_001_ids:
        report.warn(f"{path}.art_001_ids", "узел не требует АРТ-001, но ссылки на задания присутствуют")
    return obj


def valid_endpoint(endpoint: Any, node_ids: set[str]) -> bool:
    if endpoint in node_ids:
        return True
    return isinstance(endpoint, str) and endpoint.startswith(("EXT:", "HUMAN:", "OUT:", "TRIGGER:"))


def find_cycle(nodes: set[str], adjacency: dict[str, list[str]]) -> list[str] | None:
    state = {node: 0 for node in nodes}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for target in adjacency.get(node, []):
            if target not in state:
                continue
            if state[target] == 0:
                cycle = visit(target)
                if cycle:
                    return cycle
            elif state[target] == 1:
                start = stack.index(target)
                return stack[start:] + [target]
        stack.pop()
        state[node] = 2
        return None

    for node in nodes:
        if state[node] == 0:
            cycle = visit(node)
            if cycle:
                return cycle
    return None


def validate_graph(
    art_133: dict[str, Any],
    need_map: dict[str, dict[str, Any]],
    mode: str,
    report: Report,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, set[str]]]:
    if art_133.get("artifact_id") != "АРТ-133":
        report.error("art_133.artifact_id", "ожидался АРТ-133")
    require_nonempty(art_133, ("version",), "art_133", report)
    raw_nodes = require_list(art_133, "nodes", "art_133", report)
    nodes: dict[str, dict[str, Any]] = {}
    for index, raw_node in enumerate(raw_nodes):
        path = f"art_133.nodes[{index}]"
        node = validate_node(raw_node, path, set(need_map), report)
        node_id = str(node.get("node_id", "")).strip()
        if node_id:
            if node_id in nodes:
                report.error(f"{path}.node_id", f"дублирующийся ИД {node_id}")
            nodes[node_id] = node
        atom_id = normalize_atom_id(node.get("atom_id"))
        if mode == "preliminary_setup" and atom_id and atom_id not in SETUP_ATOMS:
            report.error(f"{path}.atom_id", "в PRE исполнимый граф ограничен линзами 008–015")

    raw_edges = require_list(art_133, "edges", "art_133", report)
    edges: list[dict[str, Any]] = []
    edge_ids: set[str] = set()
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in nodes}
    incoming: dict[str, set[str]] = {node_id: set() for node_id in nodes}
    outgoing: dict[str, set[str]] = {node_id: set() for node_id in nodes}

    for index, raw_edge in enumerate(raw_edges):
        path = f"art_133.edges[{index}]"
        edge = as_dict(raw_edge, path, report)
        if not edge:
            continue
        require_nonempty(edge, ("edge_id", "from", "to", "edge_type", "artifact_or_condition"), path, report)
        edge_id = str(edge.get("edge_id", "")).strip()
        if edge_id:
            if edge_id in edge_ids:
                report.error(f"{path}.edge_id", f"дублирующийся ИД {edge_id}")
            edge_ids.add(edge_id)
        edge_type = edge.get("edge_type")
        if edge_type not in EDGE_TYPES:
            report.error(f"{path}.edge_type", f"ожидалось одно из {sorted(EDGE_TYPES)}")
        source = edge.get("from")
        target = edge.get("to")
        if not valid_endpoint(source, set(nodes)):
            report.error(f"{path}.from", f"неизвестная вершина {source}")
        if not valid_endpoint(target, set(nodes)):
            report.error(f"{path}.to", f"неизвестная вершина {target}")
        if source in nodes and target in nodes:
            outgoing[source].add(target)
            incoming[target].add(source)
            if edge_type in EXECUTION_EDGE_TYPES:
                adjacency[source].append(target)
        edges.append(edge)

    cycle = find_cycle(set(nodes), adjacency)
    if cycle:
        report.error("art_133.edges", f"исполняемый граф содержит цикл: {' -> '.join(cycle)}")

    for node_id, node in nodes.items():
        role = node.get("route_role")
        node_need_ids = node.get("need_ids") if isinstance(node.get("need_ids"), list) else []
        if role == "need" and not node_need_ids:
            report.error(f"art_133.nodes[{node_id}]", "узел роли need не связан с АРТ-132")
        if role == "prerequisite" and not outgoing[node_id]:
            report.error(f"art_133.nodes[{node_id}]", "узел-предусловие не питает другой узел")
        if role == "integration" and len(incoming[node_id]) < 2:
            report.warn(f"art_133.nodes[{node_id}]", "точка интеграции имеет менее двух входящих ветвей")

    parallel_groups: dict[str, set[str]] = {}
    for node_id, node in nodes.items():
        group = node.get("parallel_group")
        if is_nonempty_string(group):
            parallel_groups.setdefault(group, set()).add(node_id)
    for group, group_nodes in parallel_groups.items():
        for edge in edges:
            if edge.get("edge_type") not in EXECUTION_EDGE_TYPES:
                continue
            if edge.get("from") in group_nodes and edge.get("to") in group_nodes:
                report.error(
                    f"art_133.parallel_group[{group}]",
                    "узлы объявлены параллельными, но связаны блокирующей зависимостью",
                )

    return nodes, edges, {"incoming": set().union(*incoming.values()) if incoming else set(), "outgoing": set().union(*outgoing.values()) if outgoing else set()}


def validate_tasks(
    raw_tasks: Any,
    nodes: dict[str, dict[str, Any]],
    need_ids: set[str],
    mode: str,
    report: Report,
) -> dict[str, dict[str, Any]]:
    tasks_list = as_list(raw_tasks, "art_001", report)
    tasks: dict[str, dict[str, Any]] = {}
    if mode == "preliminary_setup" and tasks_list:
        report.error("art_001", "в PRE запрещён выпуск downstream АРТ-001")

    for index, raw_task in enumerate(tasks_list):
        path = f"art_001[{index}]"
        task = as_dict(raw_task, path, report)
        if not task:
            continue
        require_nonempty(
            task,
            (
                "task_id",
                "version",
                "target_atom_id",
                "question_or_required_result",
                "decision_dependency",
                "object_boundary",
                "known_state",
                "expected_output",
                "sufficiency_criterion",
            ),
            path,
            report,
        )
        task_id = str(task.get("task_id", "")).strip()
        if task_id:
            if task_id in tasks:
                report.error(f"{path}.task_id", f"дублирующийся ИД {task_id}")
            tasks[task_id] = task
        task_node_ids = require_list(task, "node_ids", path, report)
        task_need_ids = require_list(task, "need_ids", path, report)
        require_list(task, "provided_inputs", path, report)
        require_list(task, "constraints_and_access", path, report)
        for node_id in task_node_ids:
            if node_id not in nodes:
                report.error(f"{path}.node_ids", f"неизвестный узел {node_id}")
                continue
            node = nodes[node_id]
            if node.get("node_status") != "ready":
                report.error(f"{path}.node_ids", f"АРТ-001 выпущен неготовому узлу {node_id}")
            if not node.get("requires_art_001"):
                report.warn(f"{path}.node_ids", f"узел {node_id} не помечен как требующий АРТ-001")
            if normalize_atom_id(node.get("atom_id")) != normalize_atom_id(task.get("target_atom_id")):
                report.error(f"{path}.target_atom_id", f"не совпадает с атомом узла {node_id}")
        for need_id in task_need_ids:
            if need_id not in need_ids:
                report.error(f"{path}.need_ids", f"неизвестная потребность {need_id}")
        if len(task_node_ids) > 1 and not is_nonempty_string(task.get("reuse_justification")):
            report.error(f"{path}.reuse_justification", "переиспользование задания требует обоснования тождественности")
        if "internal_method" in task:
            report.error(f"{path}.internal_method", "АРТ-001 не должен включать внутреннюю методику атома")

    for node_id, node in nodes.items():
        art_ids = node.get("art_001_ids") if isinstance(node.get("art_001_ids"), list) else []
        if mode in {"research", "rebuild"} and node.get("node_status") == "ready" and node.get("requires_art_001"):
            if not art_ids:
                report.error(f"art_133.nodes[{node_id}].art_001_ids", "готовому требующему узлу нужен АРТ-001")
            for task_id in art_ids:
                if task_id not in tasks:
                    report.error(f"art_133.nodes[{node_id}].art_001_ids", f"неизвестное задание {task_id}")
                elif node_id not in tasks[task_id].get("node_ids", []):
                    report.error(f"art_133.nodes[{node_id}].art_001_ids", f"задание {task_id} не ссылается обратно на узел")
    return tasks


def validate_lenses(art_134: dict[str, Any], report: Report) -> dict[str, dict[str, Any]]:
    raw_lenses = require_list(art_134, "setup_lenses", "art_134", report)
    lenses: dict[str, dict[str, Any]] = {}
    for index, raw_lens in enumerate(raw_lenses):
        path = f"art_134.setup_lenses[{index}]"
        lens = as_dict(raw_lens, path, report)
        if not lens:
            continue
        require_nonempty(lens, ("atom_id", "status", "reason"), path, report)
        atom_id = normalize_atom_id(lens.get("atom_id"))
        if atom_id not in SETUP_ATOMS:
            report.error(f"{path}.atom_id", "ожидалась линза 008–015")
        if atom_id in lenses:
            report.error(f"{path}.atom_id", f"дублирующаяся линза {atom_id}")
        lenses[atom_id] = lens
        if lens.get("status") not in LENS_STATUSES:
            report.error(f"{path}.status", f"ожидалось одно из {sorted(LENS_STATUSES)}")
        if lens.get("status") == "covered_by_equivalent" and not is_nonempty_string(lens.get("equivalent_ref")):
            report.error(f"{path}.equivalent_ref", "нужна ссылка на эквивалентный вход")
    missing = sorted(SETUP_ATOMS - set(lenses))
    if missing:
        report.error("art_134.setup_lenses", f"нет статусов линз: {', '.join(missing)}")
    return lenses


def validate_playbook(
    playbook: Any,
    strategy: str,
    mode: str,
    lenses: dict[str, dict[str, Any]],
    source_state: dict[str, Any],
    report: Report,
) -> None:
    if strategy == "individual":
        if playbook not in (None, {}):
            report.error("playbook", "при стратегии individual активный playbook должен отсутствовать")
        return
    obj = as_dict(playbook, "playbook", report)
    if not obj:
        return
    require_nonempty(obj, ("id", "version", "comparability"), "playbook", report)
    adaptations = require_list(obj, "adaptations", "playbook", report)
    playbook_id = obj.get("id")
    if not isinstance(playbook_id, str) or not re.fullmatch(r"PB-\d{3}", playbook_id):
        report.error("playbook.id", "ожидался утверждённый ИД вида PB-001")
    if playbook_id == "PB-002" and mode == "preliminary_setup":
        configuration = as_dict(obj.get("configuration"), "playbook.configuration", report)
        if configuration:
            monitoring_mode = configuration.get("monitoring_mode")
            if monitoring_mode not in {"BASELINE", "QUARTERLY_DELTA"}:
                report.error("playbook.configuration.monitoring_mode", "ожидался BASELINE или QUARTERLY_DELTA")
            require_nonempty(configuration, ("scope", "geography", "horizon"), "playbook.configuration", report)
    if playbook_id == "PB-003":
        for atom_id in ("012", "014"):
            status = lenses.get(atom_id, {}).get("status")
            if status not in {"included", "covered_by_equivalent"}:
                report.error(f"art_134.setup_lenses[{atom_id}]", "PB-003 требует 012 и 014 либо доказанный эквивалент")
        if source_state.get("art_300") and not adaptations:
            report.warn("playbook.adaptations", "для gap-directed пересборки стоит зафиксировать отбор ветвей по АРТ-300")


def validate_art_134(
    art_134: dict[str, Any],
    mode: str,
    route_status: str,
    tasks: dict[str, dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    report: Report,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    if art_134.get("artifact_id") != "АРТ-134":
        report.error("art_134.artifact_id", "ожидался АРТ-134")
    require_nonempty(
        art_134,
        ("version", "completion_criterion", "non_execution_notice"),
        "art_134",
        report,
    )
    lenses = validate_lenses(art_134, report)
    release = art_134.get("art_001_release")
    if release not in RELEASE_STATUSES:
        report.error("art_134.art_001_release", f"ожидалось одно из {sorted(RELEASE_STATUSES)}")
    if mode == "preliminary_setup" and release != "forbidden_pending_setup":
        report.error("art_134.art_001_release", "в PRE должен быть forbidden_pending_setup")
    if mode in {"research", "rebuild"}:
        required_ready = any(node.get("node_status") == "ready" and node.get("requires_art_001") for node in nodes.values())
        required_waiting = any(
            node.get("node_status") in {"conditionally_ready", "blocked"} and node.get("requires_art_001")
            for node in nodes.values()
        )
        if required_ready and release != "released":
            report.error("art_134.art_001_release", "для готовых требующих узлов задания должны быть released")
        elif tasks and release != "released":
            report.error("art_134.art_001_release", "при наличии заданий статус должен быть released")
        elif required_waiting and release != "withheld_pending_readiness":
            report.error(
                "art_134.art_001_release",
                "для заблокированных/условно готовых требующих узлов нужен withheld_pending_readiness",
            )
        elif not required_ready and not required_waiting and not tasks and release != "not_required":
            report.error("art_134.art_001_release", "без активных требующих узлов нужен not_required")

    raw_gates = require_list(art_134, "human_gates", "art_134", report)
    gates: dict[str, dict[str, Any]] = {}
    for index, raw_gate in enumerate(raw_gates):
        path = f"art_134.human_gates[{index}]"
        gate = as_dict(raw_gate, path, report)
        if not gate:
            continue
        require_nonempty(gate, ("gate_id", "decision", "owner", "status"), path, report)
        gate_id = str(gate.get("gate_id", "")).strip()
        if gate_id in gates:
            report.error(f"{path}.gate_id", f"дублирующийся ИД {gate_id}")
        gates[gate_id] = gate
        if gate.get("status") not in APPROVAL_STATUSES:
            report.error(f"{path}.status", f"ожидалось одно из {sorted(APPROVAL_STATUSES)}")
    for node_id, node in nodes.items():
        for gate_id in node.get("human_gate_ids", []):
            if gate_id not in gates:
                report.error(f"art_133.nodes[{node_id}].human_gate_ids", f"неизвестный human gate {gate_id}")
            elif node.get("node_status") in {"ready", "completed"} and gates[gate_id].get("status") != "approved":
                report.error(
                    f"art_133.nodes[{node_id}].human_gate_ids",
                    f"готовый узел связан с неутверждённым human gate {gate_id}",
                )

    raw_blockers = require_list(art_134, "blockers", "art_134", report)
    blockers: list[dict[str, Any]] = []
    for index, raw_blocker in enumerate(raw_blockers):
        path = f"art_134.blockers[{index}]"
        blocker = as_dict(raw_blocker, path, report)
        if not blocker:
            continue
        require_nonempty(blocker, ("blocker_id", "type", "description", "status"), path, report)
        if blocker.get("status") not in BLOCKER_STATUSES:
            report.error(f"{path}.status", f"ожидалось одно из {sorted(BLOCKER_STATUSES)}")
        require_list(blocker, "affected_need_ids", path, report)
        blockers.append(blocker)
    require_list(art_134, "residual_gaps", "art_134", report)
    triggers = require_list(art_134, "rebuild_triggers", "art_134", report)
    for index, raw_trigger in enumerate(triggers):
        path = f"art_134.rebuild_triggers[{index}]"
        trigger = as_dict(raw_trigger, path, report)
        if trigger:
            require_nonempty(trigger, ("trigger_id", "condition", "affected_scope"), path, report)

    approval = as_dict(art_134.get("human_approval"), "art_134.human_approval", report)
    if approval:
        approval_status = approval.get("status")
        if approval_status not in APPROVAL_STATUSES:
            report.error("art_134.human_approval.status", f"ожидалось одно из {sorted(APPROVAL_STATUSES)}")
        if route_status == "complete":
            if approval_status != "approved":
                report.error("art_134.human_approval.status", "complete требует approved")
            require_nonempty(approval, ("approver", "scope"), "art_134.human_approval", report)
            pending_gates = [gate_id for gate_id, gate in gates.items() if gate.get("status") != "approved"]
            if pending_gates:
                report.error("art_134.human_gates", f"complete содержит неутверждённые gates: {', '.join(pending_gates)}")
            open_blockers = [blocker.get("blocker_id", "?") for blocker in blockers if blocker.get("status") == "open"]
            if open_blockers:
                report.error("art_134.blockers", f"complete содержит открытые блокировки: {', '.join(open_blockers)}")
    return lenses, blockers


def validate_package(package: Any) -> Report:
    report = Report()
    root = as_dict(package, "$", report)
    if not root:
        return report
    require_nonempty(
        root,
        ("atom_id", "atom_version", "standard_version", "route_id", "route_version", "mode", "strategy", "route_status", "objective"),
        "$",
        report,
    )
    if normalize_atom_id(root.get("atom_id")) != "016":
        report.error("atom_id", "ожидался 016")
    if str(root.get("atom_version")) != "1.5":
        report.error("atom_version", "ожидалась содержательная версия 1.5")
    if str(root.get("standard_version")) != "1.14":
        report.error("standard_version", "ожидалась версия стандарта 1.14")
    mode = root.get("mode")
    strategy = root.get("strategy")
    route_status = root.get("route_status")
    if mode not in MODES:
        report.error("mode", f"ожидалось одно из {sorted(MODES)}")
    if strategy not in STRATEGIES:
        report.error("strategy", f"ожидалось одно из {sorted(STRATEGIES)}")
    if route_status not in ROUTE_STATUSES:
        report.error("route_status", f"ожидалось одно из {sorted(ROUTE_STATUSES)}")

    source_state = as_dict(root.get("source_state"), "source_state", report)
    if source_state:
        validate_source_reference(source_state.get("art_234"), "source_state.art_234", str(route_status), report)
        validate_source_reference(source_state.get("art_252"), "source_state.art_252", str(route_status), report)
        validate_catalog_reference(source_state.get("catalog_u1"), "source_state.catalog_u1", str(route_status), report)
        require_list(source_state, "setup_packages", "source_state", report)
        require_list(source_state, "qualified_results", "source_state", report)
        if mode == "rebuild":
            previous = as_dict(source_state.get("previous_route"), "source_state.previous_route", report)
            if previous:
                require_nonempty(previous, ("id", "version", "change_reason", "affected_scope"), "source_state.previous_route", report)

    art_132 = as_dict(root.get("art_132"), "art_132", report)
    need_map, diagnostic_need_ids = validate_needs(art_132, report) if art_132 else ({}, set())
    art_133 = as_dict(root.get("art_133"), "art_133", report)
    nodes, _edges, _connectivity = validate_graph(art_133, need_map, str(mode), report) if art_133 else ({}, [], {})
    tasks = validate_tasks(root.get("art_001"), nodes, set(need_map), str(mode), report)
    art_134 = as_dict(root.get("art_134"), "art_134", report)
    if art_134:
        lenses, blockers = validate_art_134(art_134, str(mode), str(route_status), tasks, nodes, report)
    else:
        lenses, blockers = {}, []
    validate_playbook(root.get("playbook"), str(strategy), str(mode), lenses, source_state, report)

    node_need_ids = {
        need_id
        for node in nodes.values()
        for need_id in node.get("need_ids", [])
        if isinstance(need_id, str)
    }
    for need_id, need in need_map.items():
        status = need.get("status")
        processing_type = need.get("processing_type")
        if status in {"covered", "conditionally_covered"} and processing_type not in NON_ATOM_NEED_TYPES:
            if need_id not in node_need_ids:
                report.error(f"art_132.needs[{need_id}].status", "потребность объявлена покрытой без связанного узла")
        if route_status == "complete" and need.get("blocking") is True:
            if status in {"uncovered", "blocked", "unqualified_candidate"}:
                report.error(f"art_132.needs[{need_id}].status", "complete содержит незакрытую блокирующую потребность")

    nodes_by_need: dict[str, list[str]] = {}
    for node_id, node in nodes.items():
        for need_id in node.get("need_ids", []):
            nodes_by_need.setdefault(need_id, []).append(node_id)
    integration_edges = {
        (edge.get("from"), edge.get("to"))
        for edge in (art_133.get("edges", []) if isinstance(art_133.get("edges"), list) else [])
        if isinstance(edge, dict) and edge.get("edge_type") == "integration"
    }
    for need_id, node_ids in nodes_by_need.items():
        if len(node_ids) > 1:
            need = need_map.get(need_id, {})
            if not is_nonempty_string(need.get("integration_purpose")) and not integration_edges:
                report.warn(
                    f"art_132.needs[{need_id}]",
                    "несколько методов относятся к одной потребности, но не указаны цель сочетания и интеграция",
                )

    if source_state.get("art_300") is not None and not diagnostic_need_ids:
        report.warn("source_state.art_300", "АРТ-300 подключён, но ни одна потребность не связана с criterion_id")
    if route_status == "complete" and blockers:
        accepted = [b for b in blockers if b.get("status") == "accepted_risk"]
        if accepted:
            approval = art_134.get("human_approval", {}) if isinstance(art_134, dict) else {}
            if not is_nonempty_string(approval.get("notes")):
                report.warn("art_134.human_approval.notes", "принятый риск стоит отразить в человеческом утверждении")
    return report


def build_valid_preliminary_fixture() -> dict[str, Any]:
    lenses = [
        {
            "atom_id": atom_id,
            "status": "included" if atom_id == "012" else "skipped",
            "reason": "Нужно явно зафиксировать границы" if atom_id == "012" else "Потребность закрыта текущей постановкой",
        }
        for atom_id in sorted(SETUP_ATOMS)
    ]
    return {
        "atom_id": "016",
        "atom_version": "1.5",
        "standard_version": "1.14",
        "route_id": "ROUTE-SELFTEST",
        "route_version": "1.0",
        "mode": "preliminary_setup",
        "strategy": "individual",
        "route_status": "complete",
        "objective": "Выбрать минимально достаточную постановочную ветвь",
        "source_state": {
            "art_234": {"id": "АРТ-234:SELF", "version": "1.0"},
            "art_252": {"id": "АРТ-252:SELF", "version": "1.0"},
            "catalog_u1": {
                "id": "CATALOG-U1",
                "version": "1.14",
                "access_status": "readable",
                "locator": "self-test#Атомы!row:12",
            },
            "setup_packages": [],
            "qualified_results": [],
            "previous_route": None,
            "art_300": None,
        },
        "playbook": None,
        "art_132": {
            "artifact_id": "АРТ-132",
            "version": "1.0",
            "needs": [
                {
                    "need_id": "NEED-012",
                    "source_refs": ["АРТ-234:SELF"],
                    "required_result": "Зафиксировать ограничения и границы",
                    "object_boundary": "Текущая заявка",
                    "decision_dependency": "Разрешить последующую маршрутизацию",
                    "result_class": "Утверждённая граница",
                    "known_state": "Границы не заданы",
                    "sufficiency_criterion": "Обязательные условия отделены от допущений",
                    "blocking": True,
                    "processing_type": "analysis",
                    "candidate_atoms": [
                        {
                            "atom_id": "012",
                            "card_version": "0.2",
                            "qualification_status": "qualified_ready",
                            "u1_record_ref": "u1://CATALOG-U1@1.14/Атомы/atom:012#card:0.2",
                            "u1_locator": "self-test#Атомы!row:12",
                            "selection_reason": "Выходной контракт создаёт нужную границу",
                        }
                    ],
                    "missing_prerequisites": [],
                    "related_need_ids": [],
                    "owner": "Владелец задачи",
                    "status": "covered",
                }
            ],
        },
        "art_133": {
            "artifact_id": "АРТ-133",
            "version": "1.0",
            "nodes": [
                {
                    "node_id": "NODE-012",
                    "need_ids": ["NEED-012"],
                    "atom_id": "012",
                    "atom_version": "0.2",
                    "qualification_status": "qualified",
                    "u1_record_ref": "u1://CATALOG-U1@1.14/Атомы/atom:012#card:0.2",
                    "u1_locator": "self-test#Атомы!row:12",
                    "route_role": "need",
                    "reason": "Закрывает блокирующую потребность",
                    "required_inputs": [],
                    "input_bindings": [],
                    "expected_outputs": ["АРТ-119"],
                    "requires_art_001": False,
                    "art_001_ids": [],
                    "tool_access_classes": [],
                    "human_gate_ids": [],
                    "rebuild_trigger_ids": ["TRIGGER-RESEARCH"],
                    "node_status": "ready",
                    "stage": "setup",
                    "parallel_group": None,
                }
            ],
            "edges": [],
        },
        "art_001": [],
        "art_134": {
            "artifact_id": "АРТ-134",
            "version": "1.0",
            "setup_lenses": lenses,
            "human_gates": [],
            "blockers": [],
            "residual_gaps": [],
            "rebuild_triggers": [
                {
                    "trigger_id": "TRIGGER-RESEARCH",
                    "condition": "Выполнен АТОМ-012",
                    "affected_scope": "Оставшийся downstream-маршрут",
                }
            ],
            "art_001_release": "forbidden_pending_setup",
            "completion_criterion": "Статусы всех линз зафиксированы",
            "non_execution_notice": "Пакет не является календарным планом и не разрешает автозапуск",
            "human_approval": {
                "status": "approved",
                "approver": "Владелец задачи",
                "scope": "Постановочная ветвь",
                "notes": "",
            },
        },
    }


def build_valid_research_fixture() -> dict[str, Any]:
    package = copy.deepcopy(build_valid_preliminary_fixture())
    package["route_id"] = "ROUTE-RESEARCH-SELFTEST"
    package["mode"] = "research"
    package["objective"] = "Получить квалифицированный ответ на исследовательский вопрос"
    need = package["art_132"]["needs"][0]
    need.update(
        {
            "need_id": "NEED-017",
            "required_result": "Получить воспроизводимый кабинетный обзор",
            "result_class": "Квалифицированный доказательный пакет",
            "candidate_atoms": [
                {
                    "atom_id": "017",
                    "card_version": "0.4",
                    "qualification_status": "qualified_ready",
                    "u1_record_ref": "u1://CATALOG-U1@1.14/Атомы/atom:017#card:0.4",
                    "u1_locator": "self-test#Атомы!row:17",
                    "selection_reason": "Контракт создаёт требуемый доказательный пакет",
                }
            ],
        }
    )
    node = package["art_133"]["nodes"][0]
    node.update(
        {
            "node_id": "NODE-017",
            "need_ids": ["NEED-017"],
            "atom_id": "017",
            "atom_version": "0.4",
            "u1_record_ref": "u1://CATALOG-U1@1.14/Атомы/atom:017#card:0.4",
            "u1_locator": "self-test#Атомы!row:17",
            "expected_outputs": ["АРТ-002"],
            "input_bindings": [
                {
                    "requirement": "АРТ-001 ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ",
                    "artifact_id": "АРТ-001",
                    "status": "produced_by_016",
                }
            ],
            "requires_art_001": True,
            "art_001_ids": ["TASK-017"],
        }
    )
    package["art_001"] = [
        {
            "task_id": "TASK-017",
            "version": "1.0",
            "target_atom_id": "017",
            "node_ids": ["NODE-017"],
            "need_ids": ["NEED-017"],
            "question_or_required_result": "Сформировать воспроизводимый обзор по заданному вопросу",
            "decision_dependency": "Решить, требуется ли углубление",
            "object_boundary": "Заданный объект, период и география",
            "known_state": "Доступна утверждённая постановка, доказательный обзор отсутствует",
            "provided_inputs": ["АРТ-113:SELF"],
            "constraints_and_access": ["Использовать разрешённые источники"],
            "expected_output": "АРТ-002",
            "sufficiency_criterion": "Ответ прослеживается к источникам и закрывает NEED-017",
        }
    ]
    package["art_134"]["art_001_release"] = "released"
    package["art_134"]["human_approval"]["scope"] = "Исследовательский маршрут"
    return package


def build_valid_withheld_fixture() -> dict[str, Any]:
    package = copy.deepcopy(build_valid_research_fixture())
    package["route_id"] = "ROUTE-WITHHELD-SELFTEST"
    package["route_status"] = "human_decision_required"
    node = package["art_133"]["nodes"][0]
    node["node_status"] = "blocked"
    node["art_001_ids"] = []
    node["human_gate_ids"] = ["GATE-ACCESS"]
    package["art_001"] = []
    package["art_134"]["art_001_release"] = "withheld_pending_readiness"
    package["art_134"]["human_gates"] = [
        {
            "gate_id": "GATE-ACCESS",
            "decision": "Подтвердить право доступа",
            "owner": "Владелец данных",
            "status": "pending",
        }
    ]
    package["art_134"]["human_approval"] = {
        "status": "pending",
        "approver": "Владелец задачи",
        "scope": "Исследовательский маршрут",
        "notes": "",
    }
    return package


def run_self_test() -> int:
    valid = build_valid_preliminary_fixture()
    valid_report = validate_package(valid)
    if valid_report.errors:
        print("SELF-TEST FAIL: валидный пакет отклонён", file=sys.stderr)
        for error in valid_report.errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1

    valid_research = build_valid_research_fixture()
    research_report = validate_package(valid_research)
    if research_report.errors:
        print("SELF-TEST FAIL: валидный RESEARCH-пакет отклонён", file=sys.stderr)
        for error in research_report.errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1

    valid_withheld = build_valid_withheld_fixture()
    withheld_report = validate_package(valid_withheld)
    if withheld_report.errors:
        print("SELF-TEST FAIL: валидный удержанный RESEARCH-пакет отклонён", file=sys.stderr)
        for error in withheld_report.errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1

    invalid_pre = copy.deepcopy(valid)
    invalid_pre["art_001"] = [
        {
            "task_id": "TASK-BAD",
            "version": "1.0",
            "target_atom_id": "012",
            "node_ids": ["NODE-012"],
            "need_ids": ["NEED-012"],
            "question_or_required_result": "Нарушить PRE gate",
            "decision_dependency": "Тест",
            "object_boundary": "Тест",
            "known_state": "Тест",
            "provided_inputs": [],
            "constraints_and_access": [],
            "expected_output": "Тест",
            "sufficiency_criterion": "Тест",
        }
    ]
    invalid_unqualified = copy.deepcopy(valid_research)
    invalid_unqualified["art_133"]["nodes"][0]["qualification_status"] = "unqualified_candidate"

    invalid_unknown_version = copy.deepcopy(valid_research)
    invalid_unknown_version["art_132"]["needs"][0]["candidate_atoms"][0]["card_version"] = "unknown"
    invalid_unknown_version["art_133"]["nodes"][0]["atom_version"] = "unknown"

    invalid_unreadable_catalog = copy.deepcopy(valid_research)
    invalid_unreadable_catalog["source_state"]["catalog_u1"]["access_status"] = "unreadable"
    invalid_unreadable_catalog["source_state"]["catalog_u1"].pop("locator", None)

    invalid_u1_ref = copy.deepcopy(valid_research)
    invalid_u1_ref["art_133"]["nodes"][0]["u1_record_ref"] = "self-test#Атомы!row:17"

    invalid_planned_input = copy.deepcopy(valid_research)
    invalid_planned_input["art_133"]["nodes"][0]["input_bindings"] = [
        {"requirement": "Доступ к данным", "status": "planned"}
    ]

    invalid_pending_gate = copy.deepcopy(valid_research)
    invalid_pending_gate["art_133"]["nodes"][0]["human_gate_ids"] = ["GATE-ACCESS"]
    invalid_pending_gate["art_134"]["human_gates"] = [
        {
            "gate_id": "GATE-ACCESS",
            "decision": "Подтвердить право доступа",
            "owner": "Владелец данных",
            "status": "pending",
        }
    ]

    invalid_withheld_release = copy.deepcopy(valid_research)
    invalid_withheld_release["art_133"]["nodes"][0]["node_status"] = "blocked"
    invalid_withheld_release["art_133"]["nodes"][0]["art_001_ids"] = []
    invalid_withheld_release["art_001"] = []
    invalid_withheld_release["art_134"]["art_001_release"] = "not_required"

    invalid_cycle = copy.deepcopy(valid_research)
    second_node = copy.deepcopy(invalid_cycle["art_133"]["nodes"][0])
    second_node.update(
        {
            "node_id": "NODE-021",
            "atom_id": "021",
            "atom_version": "0.3",
            "route_role": "prerequisite",
            "need_ids": [],
            "requires_art_001": False,
            "art_001_ids": [],
        }
    )
    invalid_cycle["art_133"]["nodes"].append(second_node)
    invalid_cycle["art_133"]["edges"] = [
        {
            "edge_id": "EDGE-1",
            "from": "NODE-017",
            "to": "NODE-021",
            "edge_type": "prerequisite",
            "artifact_or_condition": "Тестовая зависимость",
        },
        {
            "edge_id": "EDGE-2",
            "from": "NODE-021",
            "to": "NODE-017",
            "edge_type": "prerequisite",
            "artifact_or_condition": "Обратная тестовая зависимость",
        },
    ]

    invalid_rebuild = copy.deepcopy(valid_research)
    invalid_rebuild["mode"] = "rebuild"
    invalid_rebuild["source_state"]["previous_route"] = None

    invalid_pb3 = copy.deepcopy(valid)
    invalid_pb3["strategy"] = "playbook"
    invalid_pb3["playbook"] = {
        "id": "PB-003",
        "version": "1.0",
        "comparability": "Тестовая сопоставимость",
        "adaptations": [],
    }

    invalid_cases = {
        "PRE с преждевременным АРТ-001": invalid_pre,
        "неквалифицированный готовый узел": invalid_unqualified,
        "квалификация с неизвестной версией": invalid_unknown_version,
        "нечитаемый каталог без блокировки": invalid_unreadable_catalog,
        "неканоническая ссылка U1": invalid_u1_ref,
        "готовый узел с планируемым входом": invalid_planned_input,
        "готовый узел с неутверждённым gate": invalid_pending_gate,
        "not_required при удержанном задании": invalid_withheld_release,
        "цикл обязательных зависимостей": invalid_cycle,
        "REBUILD без предыдущей версии": invalid_rebuild,
        "PB-003 без обязательных 012/014": invalid_pb3,
    }
    for name, invalid in invalid_cases.items():
        invalid_report = validate_package(invalid)
        if not invalid_report.errors:
            print(f"SELF-TEST FAIL: принят невалидный сценарий «{name}»", file=sys.stderr)
            return 1
    print("SELF-TEST PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, help="JSON-пакет АТОМА-016")
    parser.add_argument("--strict", action="store_true", help="считать предупреждения ошибками")
    parser.add_argument("--self-test", action="store_true", help="проверить валидатор на встроенных сценариях")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if args.path is None:
        parser.error("укажите путь к JSON или --self-test")
    try:
        with args.path.open("r", encoding="utf-8") as handle:
            package = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 2

    report = validate_package(package)
    for warning in report.warnings:
        print(f"WARNING {warning}")
    for error in report.errors:
        print(f"ERROR {error}")
    if report.errors or (args.strict and report.warnings):
        print(f"FAIL: errors={len(report.errors)} warnings={len(report.warnings)}")
        return 1
    print(f"PASS: errors=0 warnings={len(report.warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
