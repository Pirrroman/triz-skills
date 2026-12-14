#!/usr/bin/env python3
"""Validate a machine-readable ATOM-053 analogy package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


ATOM_STATUSES = {
    "qualifying",
    "abstracting",
    "retrieving",
    "mapping",
    "adapting",
    "draft_pending_human_gate",
    "complete_candidate",
    "complete_accepted",
    "blocked",
}
EXECUTION_MODES = {"ai_led", "co_creative", "human_led_with_ai_support"}
REPRESENTATION_STATUSES = {"inherited", "ai_candidate", "human_approved"}
DISTANCES = {"near", "adjacent", "far", "biological"}
EVIDENCE_STATUSES = {"verified", "partially_verified", "unverified", "contradicted"}
CORRESPONDENCE_BASES = {"functional", "causal", "structural", "flow_transformation", "other"}
CONFIDENCE_STATUSES = {"supported", "partial", "hypothesis", "contradicted"}
BRANCH_STATUSES = {"candidate", "structurally_promising", "needs_confirmation", "rejected", "transferred"}
TRANSFER_STATUSES = {
    "abstract_principle",
    "candidate_mechanism",
    "accepted_mechanism",
    "needs_technical_validation",
    "rejected",
}
IDEA_STATUSES = {"candidate", "needs_validation", "accepted", "rejected"}
GATE_RESULTS = {"not_required", "pending", "approved", "accepted", "rejected", "conditional"}
NON_CLAIMS = {
    "feasibility_not_proven",
    "safety_not_proven",
    "novelty_not_proven",
    "economic_value_not_proven",
    "optimality_not_proven",
}
ADAPTATION_KEYS = {
    "scale",
    "geometry",
    "material",
    "environment",
    "time",
    "resources_or_energy",
    "control",
    "interfaces",
    "regulatory_constraints",
}
PLACEHOLDER_RE = re.compile(r"(?:\bTODO\b|\bTBD\b|<[^>]+>|заполнить\s+позже|эквивалент\s+текущего\s+запроса)", re.I)


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def walk_strings(value: Any, path: str = "$") -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk_strings(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk_strings(item, f"{path}.{key}")


class Validator:
    def __init__(self, data: Any, strict: bool = False) -> None:
        self.data = data
        self.strict = strict
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warning(self, path: str, message: str) -> None:
        target = self.errors if self.strict else self.warnings
        target.append(f"{path}: {message}")

    def require_object(self, parent: Any, key: str, path: str) -> dict[str, Any]:
        value = parent.get(key) if isinstance(parent, dict) else None
        if not isinstance(value, dict):
            self.error(f"{path}.{key}", "ожидался объект")
            return {}
        return value

    def require_list(self, parent: Any, key: str, path: str, *, nonempty: bool = False) -> list[Any]:
        value = parent.get(key) if isinstance(parent, dict) else None
        if not isinstance(value, list):
            self.error(f"{path}.{key}", "ожидался список")
            return []
        if nonempty and not value:
            self.error(f"{path}.{key}", "список не должен быть пустым")
        return value

    def require_string(self, parent: Any, key: str, path: str) -> str:
        value = parent.get(key) if isinstance(parent, dict) else None
        if not nonempty_string(value):
            self.error(f"{path}.{key}", "ожидалась непустая строка")
            return ""
        return value.strip()

    def validate(self) -> dict[str, Any]:
        if not isinstance(self.data, dict):
            self.error("$", "верхний уровень должен быть объектом")
            return self.result()

        self._validate_placeholders()
        status = self._validate_header()
        complete = status.startswith("complete_")
        self._validate_inputs(complete)
        target = self._validate_target(complete)
        self._validate_search(complete)
        gates = self._validate_gates()
        artifacts = self.require_object(self.data, "artifacts", "$")
        analog_ids, analog_by_id = self._validate_art167(artifacts, complete)
        transfer_ids = self._validate_art168(artifacts, analog_ids, analog_by_id, gates, complete)
        self._validate_art137(artifacts, analog_ids, transfer_ids, gates, complete)
        self._validate_art169(artifacts, complete, bool(analog_ids))
        self._validate_routes(analog_by_id)
        self._validate_acceptance(status, gates, artifacts)
        self._validate_target_refs(target, analog_by_id)
        return self.result()

    def _validate_placeholders(self) -> None:
        for path, text in walk_strings(self.data):
            if PLACEHOLDER_RE.search(text):
                self.error(path, "обнаружена незаполненная заглушка")

    def _validate_header(self) -> str:
        atom_id = self.data.get("atom_id")
        atom_version = self.data.get("atom_version")
        status = self.data.get("status")
        mode = self.data.get("execution_mode")
        if str(atom_id) != "053":
            self.error("$.atom_id", "ожидалось '053'")
        if str(atom_version) != "0.3":
            self.error("$.atom_version", "ожидалась версия '0.3'")
        if status not in ATOM_STATUSES:
            self.error("$.status", f"недопустимый статус: {status!r}")
            status = ""
        if mode not in EXECUTION_MODES:
            self.error("$.execution_mode", f"недопустимый режим: {mode!r}")
        return status

    def _validate_inputs(self, complete: bool) -> None:
        inputs = self.require_object(self.data, "input_contract", "$")
        primary = self.require_list(inputs, "primary_refs", "$.input_contract", nonempty=True)
        if primary and not any(re.match(r"АРТ-(?:001|133|134)(?:@|$)", str(ref)) for ref in primary):
            self.error("$.input_contract.primary_refs", "нужен точный АРТ-001, АРТ-133 или АРТ-134")
        constraints = self.require_list(
            inputs,
            "external_research_constraints",
            "$.input_contract",
            nonempty=complete,
        )
        if complete and any(not nonempty_string(item) for item in constraints):
            self.error("$.input_contract.external_research_constraints", "ограничения должны быть непустыми строками")
        conditional = inputs.get("conditional_refs", [])
        if not isinstance(conditional, list):
            self.error("$.input_contract.conditional_refs", "ожидался список")

    def _validate_target(self, complete: bool) -> dict[str, Any]:
        target = self.require_object(self.data, "target", "$")
        self.require_string(target, "task_ref", "$.target")
        self.require_string(target, "boundary", "$.target")
        reps = self.require_list(target, "representations", "$.target", nonempty=complete)
        if complete and len(reps) < 2:
            self.error("$.target.representations", "завершённый проход требует минимум две репрезентации цели")
        seen: set[str] = set()
        for index, rep in enumerate(reps):
            path = f"$.target.representations[{index}]"
            if not isinstance(rep, dict):
                self.error(path, "ожидался объект")
                continue
            rep_id = self.require_string(rep, "representation_id", path)
            if rep_id in seen:
                self.error(f"{path}.representation_id", "дублирующийся ИД")
            seen.add(rep_id)
            self.require_string(rep, "version", path)
            self.require_string(rep, "type", path)
            if rep.get("status") not in REPRESENTATION_STATUSES:
                self.error(f"{path}.status", "допустимы inherited/ai_candidate/human_approved")
            self.require_string(rep, "useful_function", path)
            self.require_string(rep, "desired_effect", path)
            self.require_list(rep, "relations", path, nonempty=complete)
            self.require_list(rep, "constraints", path)
        return target

    def _validate_search(self, complete: bool) -> None:
        search = self.require_object(self.data, "search", "$")
        descriptors = self.require_list(search, "descriptors", "$.search", nonempty=complete)
        if complete and len(descriptors) < 3:
            self.error("$.search.descriptors", "нужно минимум три различающихся поисковых дескриптора")
        distances = self.require_list(search, "planned_distances", "$.search", nonempty=complete)
        invalid = [item for item in distances if item not in DISTANCES]
        if invalid:
            self.error("$.search.planned_distances", f"недопустимые дистанции: {invalid}")
        if complete and len(set(distances)) < 2 and not nonempty_string(search.get("narrowing_rationale")):
            self.error("$.search", "нужно минимум две дистанции источников либо обоснование сужения")
        self.require_list(search, "queries", "$.search", nonempty=complete)
        self.require_string(search, "deduplication_rule", "$.search")

    def _validate_gates(self) -> list[dict[str, Any]]:
        gates = self.require_list(self.data, "human_gates", "$")
        valid: list[dict[str, Any]] = []
        seen: set[str] = set()
        for index, gate in enumerate(gates):
            path = f"$.human_gates[{index}]"
            if not isinstance(gate, dict):
                self.error(path, "ожидался объект")
                continue
            gate_id = self.require_string(gate, "gate_id", path)
            if gate_id in seen:
                self.error(f"{path}.gate_id", "дублирующийся ИД")
            seen.add(gate_id)
            self.require_string(gate, "trigger", path)
            if not isinstance(gate.get("required"), bool):
                self.error(f"{path}.required", "ожидалось логическое значение")
            if gate.get("result") not in GATE_RESULTS:
                self.error(f"{path}.result", f"недопустимый результат: {gate.get('result')!r}")
            if gate.get("result") in {"approved", "accepted", "rejected", "conditional"}:
                self.require_string(gate, "decided_by", path)
            valid.append(gate)
        return valid

    def _validate_art167(
        self,
        artifacts: dict[str, Any],
        complete: bool,
    ) -> tuple[set[str], dict[str, dict[str, Any]]]:
        art = self.require_object(artifacts, "ART-167", "$.artifacts")
        if art and art.get("artifact_type") != "КАРТА_АНАЛОГОВ_И_СТРУКТУРНЫХ_СООТВЕТСТВИЙ":
            self.error("$.artifacts.ART-167.artifact_type", "неверный тип артефакта")
        if art.get("schema_version") != "0.2":
            self.error("$.artifacts.ART-167.schema_version", "ожидалась версия схемы '0.2'")
        self.require_string(art, "version", "$.artifacts.ART-167")
        analogs = self.require_list(art, "analogs", "$.artifacts.ART-167")
        analog_ids: set[str] = set()
        analog_by_id: dict[str, dict[str, Any]] = {}
        for index, analog in enumerate(analogs):
            path = f"$.artifacts.ART-167.analogs[{index}]"
            if not isinstance(analog, dict):
                self.error(path, "ожидался объект")
                continue
            branch_id = self.require_string(analog, "branch_id", path)
            if branch_id in analog_ids:
                self.error(f"{path}.branch_id", "дублирующийся ИД")
            analog_ids.add(branch_id)
            analog_by_id[branch_id] = analog
            self.require_string(analog, "target_representation_id", path)
            self.require_string(analog, "target_representation_version", path)
            if analog.get("target_abstraction_status") not in REPRESENTATION_STATUSES:
                self.error(f"{path}.target_abstraction_status", "недопустимый статус абстракции")
            self.require_string(analog, "source_identity", path)
            self.require_string(analog, "source_domain", path)
            if analog.get("analogy_distance") not in DISTANCES:
                self.error(f"{path}.analogy_distance", "недопустимая дистанция")
            if analog.get("evidence_status") not in EVIDENCE_STATUSES:
                self.error(f"{path}.evidence_status", "недопустимый доказательный статус")
            if not analog.get("source_provenance"):
                self.error(f"{path}.source_provenance", "нужно происхождение источника")
            self.require_list(analog, "source_functions", path)
            self.require_string(analog, "source_mechanism", path)
            correspondences = self.require_list(analog, "correspondences", path)
            if analog.get("branch_status") not in BRANCH_STATUSES:
                self.error(f"{path}.branch_status", "недопустимый статус ветви")
            if analog.get("branch_status") in {"structurally_promising", "transferred"} and not correspondences:
                self.error(f"{path}.correspondences", "перспективная/переданная ветвь требует соответствий")
            for ci, item in enumerate(correspondences):
                cpath = f"{path}.correspondences[{ci}]"
                if not isinstance(item, dict):
                    self.error(cpath, "ожидался объект")
                    continue
                self.require_string(item, "correspondence_id", cpath)
                self.require_string(item, "source_relation", cpath)
                self.require_string(item, "target_relation", cpath)
                if item.get("basis") not in CORRESPONDENCE_BASES:
                    self.error(f"{cpath}.basis", "недопустимое основание")
                if item.get("confidence_status") not in CONFIDENCE_STATUSES:
                    self.error(f"{cpath}.confidence_status", "недопустимый статус уверенности")
                if item.get("confidence_status") == "supported" and not item.get("supporting_source_ref"):
                    self.error(f"{cpath}.supporting_source_ref", "поддержанное соответствие требует источника")
                self.require_list(item, "limitations", cpath)
            for key in (
                "surface_similarities",
                "uncovered_target_relations",
                "extra_source_relations",
                "negative_correspondences",
                "break_conditions",
                "critical_unverified_properties",
            ):
                self.require_list(analog, key, path)
            if (
                analog.get("branch_status") in {"structurally_promising", "transferred"}
                and not analog.get("negative_correspondences")
                and not analog.get("break_conditions")
            ):
                self.error(
                    f"{path}.negative_correspondences",
                    "перспективная/переданная ветвь требует отрицательного соответствия или явного условия разрыва",
                )
            for ui, prop in enumerate(analog.get("critical_unverified_properties", [])):
                upath = f"{path}.critical_unverified_properties[{ui}]"
                if not isinstance(prop, dict):
                    self.error(upath, "ожидался объект")
                    continue
                self.require_string(prop, "property", upath)
                if str(prop.get("route_atom")) not in {"017", "021"}:
                    self.error(f"{upath}.route_atom", "критичное неподтверждённое свойство требует маршрута 017 или 021")
            if not isinstance(analog.get("human_gate_required"), bool):
                self.error(f"{path}.human_gate_required", "ожидалось логическое значение")
            if analog.get("human_gate_required") and not nonempty_string(analog.get("human_gate_reason")):
                self.error(f"{path}.human_gate_reason", "нужна причина обязательного human gate")
        if complete and len(analogs) == 1:
            self.warning("$.artifacts.ART-167.analogs", "сохранён только один источник; проверьте фиксацию или обоснование сужения")
        return analog_ids, analog_by_id

    def _validate_art168(
        self,
        artifacts: dict[str, Any],
        analog_ids: set[str],
        analog_by_id: dict[str, dict[str, Any]],
        gates: list[dict[str, Any]],
        complete: bool,
    ) -> set[str]:
        art = self.require_object(artifacts, "ART-168", "$.artifacts")
        if art and art.get("artifact_type") != "КАРТА_ПЕРЕНОСА_АНАЛОГИИ_В_КОНЦЕПЦИЮ":
            self.error("$.artifacts.ART-168.artifact_type", "неверный тип артефакта")
        if art.get("schema_version") != "0.2":
            self.error("$.artifacts.ART-168.schema_version", "ожидалась версия схемы '0.2'")
        self.require_string(art, "version", "$.artifacts.ART-168")
        transfers = self.require_list(art, "transfers", "$.artifacts.ART-168")
        transfer_ids: set[str] = set()
        approved = self._has_approved_gate(gates)
        for index, transfer in enumerate(transfers):
            path = f"$.artifacts.ART-168.transfers[{index}]"
            if not isinstance(transfer, dict):
                self.error(path, "ожидался объект")
                continue
            transfer_id = self.require_string(transfer, "transfer_id", path)
            if transfer_id in transfer_ids:
                self.error(f"{path}.transfer_id", "дублирующийся ИД")
            transfer_ids.add(transfer_id)
            branch_ref = self.require_string(transfer, "art167_branch_ref", path)
            if branch_ref and branch_ref not in analog_ids:
                self.error(f"{path}.art167_branch_ref", "ссылка не найдена в АРТ-167")
            self.require_string(transfer, "source_identity", path)
            self.require_string(transfer, "transferable_mechanism", path)
            self.require_list(transfer, "nontransferable_parts", path)
            adaptations = self.require_object(transfer, "adaptations", path)
            missing = sorted(ADAPTATION_KEYS - set(adaptations))
            if missing:
                self.error(f"{path}.adaptations", f"нет полей адаптации: {', '.join(missing)}")
            for key in ("resources", "new_assumptions", "new_unknowns", "conflicts", "new_routes"):
                self.require_list(transfer, key, path)
            status = transfer.get("transfer_status")
            if status not in TRANSFER_STATUSES:
                self.error(f"{path}.transfer_status", "недопустимый статус переноса")
            if status == "accepted_mechanism" and not approved:
                self.error(f"{path}.transfer_status", "принятый механизм требует фактического approved/accepted human gate")
            source = analog_by_id.get(branch_ref, {})
            if source.get("analogy_distance") == "biological":
                bio = self.require_object(transfer, "biological_transfer", path)
                for key in ("function", "mechanism", "form"):
                    self.require_string(bio, key, f"{path}.biological_transfer")
        if complete and analog_ids and not transfers:
            self.warning("$.artifacts.ART-168.transfers", "есть аналоги, но ни одна ветвь не адаптирована; проверьте отрицательный результат и объяснение")
        return transfer_ids

    def _validate_art137(
        self,
        artifacts: dict[str, Any],
        analog_ids: set[str],
        transfer_ids: set[str],
        gates: list[dict[str, Any]],
        complete: bool,
    ) -> None:
        art = self.require_object(artifacts, "ART-137", "$.artifacts")
        if art and art.get("artifact_type") != "РЕЕСТР_ИДЕЙ_РЕШЕНИЯ":
            self.error("$.artifacts.ART-137.artifact_type", "неверный тип артефакта")
        if art.get("schema_version") != "1.6":
            self.error("$.artifacts.ART-137.schema_version", "ожидалась версия схемы '1.6'")
        updates = self.require_list(art, "updates", "$.artifacts.ART-137")
        approved = self._has_approved_gate(gates)
        seen: set[str] = set()
        for index, idea in enumerate(updates):
            path = f"$.artifacts.ART-137.updates[{index}]"
            if not isinstance(idea, dict):
                self.error(path, "ожидался объект")
                continue
            idea_id = self.require_string(idea, "idea_id", path)
            if idea_id in seen:
                self.error(f"{path}.idea_id", "дублирующийся ИД")
            seen.add(idea_id)
            self.require_string(idea, "idea_version", path)
            if str(idea.get("origin_atom")) != "053":
                self.error(f"{path}.origin_atom", "ожидалось '053'")
            a167 = self.require_string(idea, "art167_branch_ref", path)
            a168 = self.require_string(idea, "art168_transfer_ref", path)
            if a167 and a167 not in analog_ids:
                self.error(f"{path}.art167_branch_ref", "ссылка не найдена в АРТ-167")
            if a168 and a168 not in transfer_ids:
                self.error(f"{path}.art168_transfer_ref", "ссылка не найдена в АРТ-168")
            for key in ("original_formulation", "normalized_formulation", "target_result", "mechanism"):
                self.require_string(idea, key, path)
            for key in ("components", "interfaces", "resources", "conditions", "conflicts", "unknowns", "routes"):
                self.require_list(idea, key, path)
            status = idea.get("idea_status")
            if status not in IDEA_STATUSES:
                self.error(f"{path}.idea_status", "недопустимый статус идеи")
            if status == "accepted" and not approved:
                self.error(f"{path}.idea_status", "принятая идея требует фактического approved/accepted human gate")
            mechanism = str(idea.get("mechanism", ""))
            if re.fullmatch(r"\s*(?:сделать|работать)\s+как\s+.+", mechanism, re.I):
                self.error(f"{path}.mechanism", "название аналога без целевого механизма не является идеей")
        if complete and transfer_ids and not updates:
            self.warning("$.artifacts.ART-137.updates", "есть адаптированные ветви, но нет конкретной идеи; проверьте завершённость переноса")

    def _validate_art169(self, artifacts: dict[str, Any], complete: bool, has_analogs: bool) -> None:
        art = self.require_object(artifacts, "ART-169", "$.artifacts")
        if art and art.get("artifact_type") != "ПАКЕТ_МЕТОДА_АНАЛОГИЙ":
            self.error("$.artifacts.ART-169.artifact_type", "неверный тип артефакта")
        if art.get("schema_version") != "0.2":
            self.error("$.artifacts.ART-169.schema_version", "ожидалась версия схемы '0.2'")
        self.require_string(art, "version", "$.artifacts.ART-169")
        if complete:
            self.require_string(art, "summary", "$.artifacts.ART-169")
        non_claims = self.require_list(art, "non_claims", "$.artifacts.ART-169", nonempty=complete)
        missing = sorted(NON_CLAIMS - set(non_claims))
        if complete and missing:
            self.error("$.artifacts.ART-169.non_claims", f"нет обязательных ограничений: {', '.join(missing)}")
        if complete and not has_analogs and not nonempty_string(art.get("negative_result_reason")):
            self.error("$.artifacts.ART-169.negative_result_reason", "при отсутствии аналогов нужен явный отрицательный результат")
        playbook = art.get("playbook_context")
        if playbook is not None:
            if not isinstance(playbook, dict):
                self.error("$.artifacts.ART-169.playbook_context", "ожидался объект или null")
            else:
                if playbook.get("playbook_id") != "PB-001":
                    self.error("$.artifacts.ART-169.playbook_context.playbook_id", "ожидалось PB-001")
                if playbook.get("node_id") != "PB1-N040":
                    self.error("$.artifacts.ART-169.playbook_context.node_id", "ожидалось PB1-N040")
                if playbook.get("inclusion_decision") != "included":
                    self.error("$.artifacts.ART-169.playbook_context.inclusion_decision", "ожидалось included")
                self.require_string(playbook, "inclusion_reason", "$.artifacts.ART-169.playbook_context")
                prototypable = playbook.get("prototypable_idea_or_mechanism")
                if not isinstance(prototypable, bool):
                    self.error("$.artifacts.ART-169.playbook_context.prototypable_idea_or_mechanism", "ожидалось логическое значение")
                if prototypable and playbook.get("next_node") != "PB1-N042":
                    self.error("$.artifacts.ART-169.playbook_context.next_node", "для прототипируемого механизма ожидалось PB1-N042")
                if prototypable is False and playbook.get("next_node") is not None:
                    self.error("$.artifacts.ART-169.playbook_context.next_node", "без механизма next_node должен быть null")

    def _validate_routes(self, analog_by_id: dict[str, dict[str, Any]]) -> None:
        routes = self.require_list(self.data, "routes", "$")
        route_atoms: set[str] = set()
        for index, route in enumerate(routes):
            path = f"$.routes[{index}]"
            if not isinstance(route, dict):
                self.error(path, "ожидался объект")
                continue
            atom = self.require_string(route, "target_atom", path)
            route_atoms.add(atom)
            self.require_string(route, "object_ref", path)
            self.require_string(route, "reason", path)
            self.require_string(route, "expected_result", path)
        required_atoms = {
            str(prop.get("route_atom"))
            for analog in analog_by_id.values()
            for prop in analog.get("critical_unverified_properties", [])
            if isinstance(prop, dict) and prop.get("route_atom")
        }
        missing = sorted(required_atoms - route_atoms)
        if missing:
            self.error("$.routes", f"нет верхнеуровневых маршрутов для критичных свойств: {', '.join(missing)}")

    def _validate_acceptance(
        self,
        status: str,
        gates: list[dict[str, Any]],
        artifacts: dict[str, Any],
    ) -> None:
        if status == "complete_accepted" and not self._has_approved_gate(gates):
            self.error("$.status", "complete_accepted требует approved/accepted human gate")
        if status == "complete_candidate":
            ideas = artifacts.get("ART-137", {}).get("updates", []) if isinstance(artifacts.get("ART-137"), dict) else []
            accepted = [idea for idea in ideas if isinstance(idea, dict) and idea.get("idea_status") == "accepted"]
            if accepted:
                self.error("$.status", "complete_candidate не должен содержать accepted-идеи")
        pending_required = [
            gate for gate in gates if gate.get("required") is True and gate.get("result") == "pending"
        ]
        if pending_required and status.startswith("complete_"):
            self.error("$.status", "нельзя завершить пакет при pending обязательном human gate")

    def _validate_target_refs(
        self,
        target: dict[str, Any],
        analog_by_id: dict[str, dict[str, Any]],
    ) -> None:
        reps = target.get("representations", []) if isinstance(target, dict) else []
        rep_ids = {
            rep.get("representation_id")
            for rep in reps
            if isinstance(rep, dict) and nonempty_string(rep.get("representation_id"))
        }
        for branch_id, analog in analog_by_id.items():
            ref = analog.get("target_representation_id")
            if ref and ref not in rep_ids:
                self.error(
                    f"$.artifacts.ART-167.analogs[{branch_id}].target_representation_id",
                    "ссылка не найдена в target.representations",
                )

    @staticmethod
    def _has_approved_gate(gates: list[dict[str, Any]]) -> bool:
        return any(gate.get("result") in {"approved", "accepted"} for gate in gates)

    def result(self) -> dict[str, Any]:
        return {
            "valid": not self.errors,
            "errors": self.errors,
            "warnings": self.warnings,
            "summary": {
                "error_count": len(self.errors),
                "warning_count": len(self.warnings),
            },
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an ATOM-053 analogy package")
    parser.add_argument("package", type=Path, help="Path to analogy-package.json")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    args = parser.parse_args()

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(json.dumps({"valid": False, "errors": [f"file not found: {args.package}"]}, ensure_ascii=False, indent=2))
        return 2
    except json.JSONDecodeError as exc:
        print(json.dumps({"valid": False, "errors": [f"invalid JSON: {exc}"]}, ensure_ascii=False, indent=2))
        return 2

    result = Validator(data, strict=args.strict).validate()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
