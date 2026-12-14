#!/usr/bin/env python3
"""Проверить машиночитаемый пакет АТОМА-057 версии 0.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
EXECUTION_MODES = {"AI-led", "individual-human+AI", "group", "hybrid"}
EXECUTION_STATUSES = {
    "qualifying", "framing", "planning", "materializing", "executing",
    "observing", "transforming", "draft_pending_human_gate",
    "complete_candidate", "complete_accepted", "blocked",
}
PROTOTYPE_MODES = {"physical", "digital", "hybrid", "role-play"}
OBSERVATION_CLASSES = {"machine-observable", "experiential-physical", "mixed"}
PROTOTYPE_STATUSES = {"planned", "built", "executed", "not-built", "discarded"}
OBSERVER_TYPES = {"AI", "tool", "human", "authorized-physical-actor", "mixed"}
OBSERVATION_TYPES = {"machine", "human-experiential", "physical-instrumental", "assumption"}
GATE_STATUSES = {"not-triggered", "pending", "completed", "approved", "rejected"}
IDEA_STATUSES = {"raw_candidate", "normalized", "needs_validation", "accepted"}
EVIDENCE_STATUSES = {"verified", "unverified", "not_applicable"}
KNOWN_ROUTE_ATOMS = {
    "008", "009", "010", "011", "012", "013", "014", "015", "016", "017",
    "018", "019", "020", "021", "028", "032", "033", "041", "042", "043",
    "044", "045", "046", "047", "048", "049", "050", "051", "052", "053",
    "054", "055", "056", "058", "059", "060", "061", "062", "063", "064",
    "065", "066", "067", "068", "069", "070", "085", "086",
}
FACT_GAP_ATOMS = {"017", "021", "028", "032"}
FORBIDDEN_KEYS = {
    "winner", "ranking", "rank", "scores", "final_recommendation",
    "validation_result", "feasibility_proven", "usability_proven", "value_proven",
    "safety_proven", "preferred_solution", "optimal_solution", "production_ready",
}


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.critical_unverified_gaps = 0

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def require_dict(self, value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            self.error(path, "ожидался объект")
            return {}
        return value

    def require_list(self, value: Any, path: str) -> list[Any]:
        if not isinstance(value, list):
            self.error(path, "ожидался массив")
            return []
        return value

    def require_text(self, obj: dict[str, Any], key: str, path: str) -> str:
        value = obj.get(key)
        if not isinstance(value, str) or not value.strip():
            self.error(f"{path}.{key}", "требуется непустая строка")
            return ""
        return value.strip()

    def validate(self, payload: Any) -> None:
        root = self.require_dict(payload, "$")
        if str(root.get("atom_id")) != "057":
            self.error("$.atom_id", "ожидалось значение '057'")
        if str(root.get("atom_version")) != "0.2":
            self.error("$.atom_version", "ожидалась версия '0.2'")

        context = root.get("execution_context")
        mode = root.get("execution_mode")
        status = root.get("execution_status")
        if context not in EXECUTION_CONTEXTS:
            self.error("$.execution_context", f"допустимо: {sorted(EXECUTION_CONTEXTS)}")
        if mode not in EXECUTION_MODES:
            self.error("$.execution_mode", f"допустимо: {sorted(EXECUTION_MODES)}")
        if status not in EXECUTION_STATUSES:
            self.error("$.execution_status", "неизвестное состояние исполнения")

        task = self.require_dict(root.get("task_context"), "$.task_context")
        self.require_text(task, "context_id", "$.task_context")
        self.require_text(task, "desired_result_or_function", "$.task_context")
        self.require_text(task, "boundary", "$.task_context")
        self.require_list(task.get("constraints"), "$.task_context.constraints")
        self.require_list(task.get("safety_constraints"), "$.task_context.safety_constraints")
        self.require_list(task.get("input_refs"), "$.task_context.input_refs")

        art_176 = self.require_dict(root.get("art_176"), "$.art_176")
        (
            pass_id,
            prototype_ids,
            executed_prototypes,
            observation_refs,
            accepted_gates,
            pending_gates,
            declared_mechanism_refs,
        ) = self._validate_art_176(art_176, context, mode, status)

        updates = self.require_list(root.get("art_137_updates"), "$.art_137_updates")
        mechanism_refs, accepted_ideas = self._validate_art_137_updates(
            updates, pass_id, executed_prototypes, observation_refs,
            declared_mechanism_refs,
        )

        art_177 = self.require_dict(root.get("art_177"), "$.art_177")
        self._validate_art_177(
            art_177, pass_id, prototype_ids, executed_prototypes, mechanism_refs
        )

        routes = self.require_list(root.get("routes"), "$.routes")
        route_atoms = self._validate_routes(routes, "$.routes")
        self.require_list(root.get("limitations"), "$.limitations")

        if status == "draft_pending_human_gate" and pending_gates == 0:
            self.error("$.execution_status", "статус ожидания требует обязательной pending-контрольной точки")
        if status in {"complete_candidate", "complete_accepted"} and not executed_prototypes:
            self.error("$.execution_status", "завершённый проход требует хотя бы одного фактически исполненного прототипа")
        if status in {"complete_candidate", "complete_accepted"} and pending_gates:
            self.error("$.execution_status", "завершённый проход не может иметь обязательный pending human gate")
        if status == "complete_accepted" and (accepted_gates == 0 or accepted_ideas == 0):
            self.error("$.execution_status", "complete_accepted требует человеческого принятия и accepted АРТ-137")
        if self.critical_unverified_gaps and not (FACT_GAP_ATOMS & route_atoms):
            self.error("$.routes", "критичный неподтверждённый фактический пробел требует маршрута в 017/021/028/032")

        self._scan_forbidden_keys(root, "$")

    def _validate_art_176(
        self, art: dict[str, Any], context: Any, mode: Any, status: Any
    ) -> tuple[str, set[str], set[str], dict[str, set[str]], int, int, dict[str, set[str]]]:
        if art.get("artifact_id") != "ART-176":
            self.error("$.art_176.artifact_id", "ожидалось 'ART-176'")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.art_176.schema_version", "ожидалась версия '0.2'")
        pass_id = self.require_text(art, "pass_id", "$.art_176")
        if art.get("execution_context") != context:
            self.error("$.art_176.execution_context", "не совпадает с корневым контекстом")
        if art.get("execution_mode") != mode:
            self.error("$.art_176.execution_mode", "не совпадает с корневым режимом")
        if art.get("execution_status") != status:
            self.error("$.art_176.execution_status", "не совпадает с корневым состоянием")

        prototypes = self.require_list(art.get("prototypes"), "$.art_176.prototypes")
        prototype_ids: set[str] = set()
        executed: set[str] = set()
        observation_refs: dict[str, set[str]] = {}
        declared_mechanism_refs: dict[str, set[str]] = {}
        parent_refs: list[tuple[str, str]] = []

        for idx, value in enumerate(prototypes):
            path = f"$.art_176.prototypes[{idx}]"
            item = self.require_dict(value, path)
            prototype_id = self.require_text(item, "prototype_id", path)
            self.require_text(item, "version_id", path)
            if prototype_id in prototype_ids:
                self.error(f"{path}.prototype_id", "дублирующийся ИД прототипа")
            prototype_ids.add(prototype_id)
            observation_refs[prototype_id] = set()
            declared_mechanism_refs[prototype_id] = set()

            parent = item.get("parent_prototype_id")
            if parent not in (None, ""):
                parent_refs.append((path, str(parent)))
            self.require_list(item.get("source_idea_refs"), f"{path}.source_idea_refs")
            self.require_text(item, "generative_question", path)
            self.require_text(item, "focus", path)
            self.require_list(item.get("omissions"), f"{path}.omissions")
            self.require_text(item, "material_or_environment", path)
            self.require_text(item, "detail_or_scale", path)
            self.require_list(item.get("simulations"), f"{path}.simulations")
            self.require_dict(item.get("limit"), f"{path}.limit")
            self.require_dict(item.get("actual_resources"), f"{path}.actual_resources")
            self.require_text(item, "instructions", path)
            self.require_text(item, "created_by", path)

            prototype_mode = item.get("prototype_mode")
            observation_class = item.get("observation_class")
            prototype_status = item.get("status")
            observer_type = item.get("observer_type")
            if prototype_mode not in PROTOTYPE_MODES:
                self.error(f"{path}.prototype_mode", f"допустимо: {sorted(PROTOTYPE_MODES)}")
            if observation_class not in OBSERVATION_CLASSES:
                self.error(f"{path}.observation_class", f"допустимо: {sorted(OBSERVATION_CLASSES)}")
            if prototype_status not in PROTOTYPE_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(PROTOTYPE_STATUSES)}")
            if observer_type not in OBSERVER_TYPES:
                self.error(f"{path}.observer_type", f"допустимо: {sorted(OBSERVER_TYPES)}")

            artifact_ref = item.get("artifact_ref")
            execution_evidence = self.require_list(
                item.get("execution_evidence"), f"{path}.execution_evidence"
            )
            observations = self.require_list(
                item.get("raw_observations"), f"{path}.raw_observations"
            )
            self.require_list(item.get("interpretations"), f"{path}.interpretations")
            self.require_list(item.get("surprises_or_constraints"), f"{path}.surprises_or_constraints")
            self.require_list(item.get("branch_comparison"), f"{path}.branch_comparison")
            self.require_list(item.get("generative_transformations"), f"{path}.generative_transformations")
            declared_mechanism_refs[prototype_id] = {
                str(ref) for ref in self.require_list(
                    item.get("new_mechanism_refs"), f"{path}.new_mechanism_refs"
                )
            }
            self.require_list(item.get("downstream_questions"), f"{path}.downstream_questions")
            self.require_dict(item.get("safety_and_access"), f"{path}.safety_and_access")

            if prototype_status in {"built", "executed", "discarded"} and not artifact_ref:
                self.error(f"{path}.artifact_ref", "построенный/исполненный прототип требует фактического следа")
            if prototype_status in {"executed", "discarded"}:
                executed.add(prototype_id)
                self.require_text(item, "expectation", path)
                if not execution_evidence:
                    self.error(f"{path}.execution_evidence", "исполненный прототип требует доказательства исполнения")
                if not observations:
                    self.error(f"{path}.raw_observations", "исполненный прототип требует сырого наблюдения")
            if prototype_status == "not-built" and not item.get("not_built_reason"):
                self.error(f"{path}.not_built_reason", "непостроенная ветвь требует причины")
            if prototype_status == "discarded" and not item.get("discard_reason"):
                self.error(f"{path}.discard_reason", "отброшенная ветвь требует причины")

            factual_observation_types: set[str] = set()
            for obs_idx, obs_value in enumerate(observations):
                obs_path = f"{path}.raw_observations[{obs_idx}]"
                obs = self.require_dict(obs_value, obs_path)
                obs_id = self.require_text(obs, "observation_id", obs_path)
                if obs_id in observation_refs[prototype_id]:
                    self.error(f"{obs_path}.observation_id", "дублирующееся наблюдение в прототипе")
                observation_refs[prototype_id].add(obs_id)
                self.require_text(obs, "text", obs_path)
                obs_type = obs.get("observation_type")
                if obs_type not in OBSERVATION_TYPES:
                    self.error(f"{obs_path}.observation_type", f"допустимо: {sorted(OBSERVATION_TYPES)}")
                self.require_text(obs, "observer_ref", obs_path)
                if obs_type != "assumption":
                    factual_observation_types.add(str(obs_type))
                    self.require_text(obs, "evidence_ref", obs_path)

            if prototype_status in {"executed", "discarded"} and not factual_observation_types:
                self.error(f"{path}.raw_observations", "исполнение требует хотя бы одного фактического наблюдения, не только assumption")

            if observation_class == "machine-observable":
                if prototype_status in {"executed", "discarded"} and observer_type not in {"AI", "tool", "mixed"}:
                    self.warn(f"{path}.observer_type", "machine-observable обычно требует AI/tool/mixed")
                for obs_idx, obs_value in enumerate(observations):
                    if isinstance(obs_value, dict) and obs_value.get("observation_type") == "human-experiential":
                        self.warn(f"{path}.raw_observations[{obs_idx}]", "человеческое наблюдение не соответствует чистому machine-observable классу")
                if prototype_status in {"executed", "discarded"} and not (
                    {"machine", "physical-instrumental"} & factual_observation_types
                ):
                    self.error(f"{path}.raw_observations", "machine-observable исполнение требует machine/physical-instrumental наблюдения")

            if observation_class in {"experiential-physical", "mixed"} and prototype_status in {"executed", "discarded"}:
                if observer_type not in {"human", "authorized-physical-actor", "mixed"}:
                    self.error(f"{path}.observer_type", "experiential/physical наблюдение требует реального человека/исполнителя")
                if item.get("human_gate_required") is not True:
                    self.error(f"{path}.human_gate_required", "experiential/physical исполнение требует human gate")
                self.require_text(item, "human_gate_ref", path)
                self.require_text(item, "human_gate_reason", path)
                if not ({"human-experiential", "physical-instrumental"} & factual_observation_types):
                    self.error(f"{path}.raw_observations", "experiential/physical исполнение требует человеческого или физически-инструментального наблюдения")
                if observation_class == "mixed" and "machine" not in factual_observation_types:
                    self.error(f"{path}.raw_observations", "mixed исполнение требует отдельного machine наблюдения")

        for path, parent in parent_refs:
            if parent not in prototype_ids:
                self.error(f"{path}.parent_prototype_id", "родительский прототип отсутствует")

        gates = self.require_list(art.get("human_gates"), "$.art_176.human_gates")
        gate_ids: set[str] = set()
        accepted_gates = 0
        pending_gates = 0
        for idx, value in enumerate(gates):
            path = f"$.art_176.human_gates[{idx}]"
            gate = self.require_dict(value, path)
            gate_id = self.require_text(gate, "gate_id", path)
            if gate_id in gate_ids:
                self.error(f"{path}.gate_id", "дублирующийся ИД human gate")
            gate_ids.add(gate_id)
            self.require_text(gate, "trigger", path)
            gate_status = gate.get("status")
            if gate_status not in GATE_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(GATE_STATUSES)}")
            if gate_status == "pending" and gate.get("required") is True:
                pending_gates += 1
            if gate_status in {"completed", "approved"}:
                self.require_text(gate, "decision_source", path)
                self.require_text(gate, "result", path)
            if gate_status == "approved":
                accepted_gates += 1

        for idx, value in enumerate(prototypes):
            if isinstance(value, dict) and value.get("human_gate_ref"):
                if value.get("human_gate_ref") not in gate_ids:
                    self.error(f"$.art_176.prototypes[{idx}].human_gate_ref", "ссылка на отсутствующий human gate")

        self.require_text(art, "stop_reason", "$.art_176")
        return (
            pass_id, prototype_ids, executed, observation_refs,
            accepted_gates, pending_gates, declared_mechanism_refs,
        )

    def _validate_art_137_updates(
        self,
        updates: list[Any],
        pass_id: str,
        executed: set[str],
        observation_refs: dict[str, set[str]],
        declared_mechanism_refs: dict[str, set[str]],
    ) -> tuple[set[str], int]:
        mechanism_refs: set[str] = set()
        accepted = 0
        for idx, value in enumerate(updates):
            path = f"$.art_137_updates[{idx}]"
            item = self.require_dict(value, path)
            for key in (
                "idea_id", "idea_version", "origin_pass_id",
                "origin_art_176_prototype_id", "origin_observation_id",
                "target_problem_or_job", "generative_transformation",
                "proposed_mechanism", "provenance", "status",
            ):
                self.require_text(item, key, path)
            if str(item.get("origin_atom")) != "057":
                self.error(f"{path}.origin_atom", "ожидалось '057'")
            if item.get("origin_pass_id") != pass_id:
                self.error(f"{path}.origin_pass_id", "не совпадает с АРТ-176")
            prototype_ref = str(item.get("origin_art_176_prototype_id", ""))
            if prototype_ref not in executed:
                self.error(f"{path}.origin_art_176_prototype_id", "АРТ-137 требует фактически исполненный прототип")
            observation_ref = str(item.get("origin_observation_id", ""))
            if observation_ref not in observation_refs.get(prototype_ref, set()):
                self.error(f"{path}.origin_observation_id", "ссылка на наблюдение отсутствует в исходном прототипе")
            idea_ref = str(item.get("idea_id", ""))
            if idea_ref not in declared_mechanism_refs.get(prototype_ref, set()):
                self.error(f"{path}.idea_id", "идея не объявлена в new_mechanism_refs исходного прототипа")
            status = item.get("status")
            if status not in IDEA_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(IDEA_STATUSES)}")
            if status == "accepted":
                accepted += 1
            self.require_list(item.get("assumptions"), f"{path}.assumptions")
            self.require_list(item.get("constraints_or_conflicts"), f"{path}.constraints_or_conflicts")
            self.require_list(item.get("questions"), f"{path}.questions")
            idea_id = idea_ref
            if idea_id in mechanism_refs:
                self.error(f"{path}.idea_id", "дублирующийся ИД идеи")
            mechanism_refs.add(idea_id)
        return mechanism_refs, accepted

    def _validate_art_177(
        self,
        art: dict[str, Any],
        pass_id: str,
        prototype_ids: set[str],
        executed: set[str],
        mechanism_refs: set[str],
    ) -> None:
        if art.get("artifact_id") != "ART-177":
            self.error("$.art_177.artifact_id", "ожидалось 'ART-177'")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.art_177.schema_version", "ожидалась версия '0.2'")
        if art.get("pass_id") != pass_id:
            self.error("$.art_177.pass_id", "не совпадает с АРТ-176")
        self.require_text(art, "summary", "$.art_177")

        prototype_refs = {str(v) for v in self.require_list(art.get("prototype_refs"), "$.art_177.prototype_refs")}
        if prototype_ids - prototype_refs:
            self.error("$.art_177.prototype_refs", f"не перечислены прототипы: {sorted(prototype_ids - prototype_refs)}")
        executed_refs = {str(v) for v in self.require_list(art.get("executed_prototype_refs"), "$.art_177.executed_prototype_refs")}
        if executed - executed_refs:
            self.error("$.art_177.executed_prototype_refs", f"не перечислены исполненные прототипы: {sorted(executed - executed_refs)}")
        self.require_list(art.get("not_built_prototype_refs"), "$.art_177.not_built_prototype_refs")
        new_refs = {str(v) for v in self.require_list(art.get("new_mechanism_refs"), "$.art_177.new_mechanism_refs")}
        if mechanism_refs - new_refs:
            self.error("$.art_177.new_mechanism_refs", f"не перечислены АРТ-137: {sorted(mechanism_refs - new_refs)}")
        if not mechanism_refs and not art.get("no_new_mechanism_reason"):
            self.warn("$.art_177.no_new_mechanism_reason", "при отсутствии АРТ-137 укажите причину")

        self.require_list(art.get("useful_dead_ends"), "$.art_177.useful_dead_ends")
        self.require_list(art.get("machine_observations"), "$.art_177.machine_observations")
        self.require_list(art.get("human_experiential_observations"), "$.art_177.human_experiential_observations")
        self.require_list(art.get("human_gate_summary"), "$.art_177.human_gate_summary")
        self.require_list(art.get("verification_questions"), "$.art_177.verification_questions")

        factual_gaps = self.require_list(art.get("factual_gaps"), "$.art_177.factual_gaps")
        for idx, value in enumerate(factual_gaps):
            path = f"$.art_177.factual_gaps[{idx}]"
            gap = self.require_dict(value, path)
            self.require_text(gap, "gap", path)
            evidence = gap.get("evidence_status")
            if evidence not in EVIDENCE_STATUSES:
                self.error(f"{path}.evidence_status", f"допустимо: {sorted(EVIDENCE_STATUSES)}")
            if evidence == "verified" and not gap.get("source_ref"):
                self.error(f"{path}.source_ref", "подтверждённый факт требует источника")
            if gap.get("critical") is True and evidence == "unverified":
                self.critical_unverified_gaps += 1

        self._validate_routes(
            self.require_list(art.get("routes"), "$.art_177.routes"), "$.art_177.routes"
        )
        self.require_list(art.get("limitations"), "$.art_177.limitations")
        self.require_text(art, "stop_reason", "$.art_177")
        disclaimer = self.require_text(art, "epistemic_disclaimer", "$.art_177")
        if disclaimer and not any(word in disclaimer.lower() for word in ("не доказ", "does not prove")):
            self.warn("$.art_177.epistemic_disclaimer", "явно укажите, что 057 не доказывает свойства решения")

    def _validate_routes(self, routes: list[Any], base_path: str) -> set[str]:
        atoms: set[str] = set()
        for idx, value in enumerate(routes):
            path = f"{base_path}[{idx}]"
            route = self.require_dict(value, path)
            target_atom = route.get("target_atom")
            if target_atom:
                target = str(target_atom).zfill(3)
                atoms.add(target)
                if target == "057":
                    self.warn(f"{path}.target_atom", "самомаршрут допустим только для новой явно выделенной ветви/вопроса")
                elif target not in KNOWN_ROUTE_ATOMS:
                    self.warn(f"{path}.target_atom", "атом вне известного контура 057; проверьте каталог")
            elif not (route.get("human_owner") or route.get("external_method")):
                self.error(path, "требуется target_atom, human_owner или external_method")
            self.require_text(route, "prototype_or_mechanism_ref", path)
            self.require_text(route, "reason", path)
            if not (route.get("question") or route.get("handoff_claim")):
                self.error(path, "требуется точный question или handoff_claim")
        return atoms

    def _scan_forbidden_keys(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                child_path = f"{path}.{key}"
                if key in FORBIDDEN_KEYS:
                    self.error(child_path, "поле выполняет запрещённую проверку/оценку/выбор внутри 057")
                self._scan_forbidden_keys(item, child_path)
        elif isinstance(value, list):
            for idx, item in enumerate(value):
                self._scan_forbidden_keys(item, f"{path}[{idx}]")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="JSON-пакет АТОМА-057")
    args = parser.parse_args()
    try:
        payload = json.loads(args.package.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    validator = Validator()
    validator.validate(payload)
    for warning in validator.warnings:
        print(f"WARNING: {warning}")
    for error in validator.errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if validator.errors:
        print(
            f"FAIL: {len(validator.errors)} error(s), {len(validator.warnings)} warning(s)",
            file=sys.stderr,
        )
        return 1
    print(f"OK: package valid; {len(validator.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
