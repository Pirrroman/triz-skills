#!/usr/bin/env python3
"""Проверить машиночитаемый пакет АТОМА-056 версии 0.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
EXECUTION_MODES = {"AI-led", "individual-human+AI", "group", "hybrid"}
EXECUTION_STATUSES = {
    "qualifying", "framing", "distancing", "returning",
    "draft_pending_human_gate", "complete_candidate", "complete_accepted", "blocked",
}
ANALOGY_TYPES = {"direct", "personal", "symbolic", "fantastical"}
SOURCE_TYPES = {"human", "ai", "joint", "human_material"}
EXPERIENTIAL_STATUSES = {"human_lived", "machine_synthetic", "not_applicable"}
BRANCH_STATUSES = {
    "raw", "exploring", "returned_candidate", "returned_accepted",
    "needs_validation", "rejected", "dead_end",
}
EVIDENCE_STATUSES = {"verified", "unverified", "not_applicable"}
GATE_STATUSES = {"not_triggered", "pending", "approved", "rejected"}
IDEA_STATUSES = {"raw_candidate", "normalized", "needs_validation", "accepted"}
KNOWN_ROUTE_ATOMS = {
    "008", "009", "010", "011", "012", "013", "014", "015", "016", "017",
    "021", "041", "042", "043", "044", "045", "046", "047", "048", "049",
    "050", "051", "052", "053", "054", "055", "057", "058", "059", "060",
    "061", "062", "063", "064", "065", "066", "067", "068", "069", "085",
}
FORBIDDEN_KEYS = {
    "winner", "ranking", "scores", "final_recommendation", "feasibility_proven",
    "safety_proven", "economic_value_proven", "optimal_solution",
}


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.critical_unverified_claims = 0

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
        if str(root.get("atom_id")) != "056":
            self.error("$.atom_id", "ожидалось значение '056'")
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

        art_174 = self.require_dict(root.get("art_174"), "$.art_174")
        pass_id, returned_branches, accepted_gates, pending_gates = self._validate_art_174(
            art_174, context, mode
        )

        updates = self.require_list(root.get("art_137_updates"), "$.art_137_updates")
        update_branch_refs, accepted_ideas = self._validate_art_137_updates(
            updates, pass_id, returned_branches
        )

        art_175 = self.require_dict(root.get("art_175"), "$.art_175")
        self._validate_art_175(art_175, pass_id, update_branch_refs)

        routes = self.require_list(root.get("routes"), "$.routes")
        route_atoms = self._validate_routes(routes, "$.routes")
        self.require_list(root.get("limitations"), "$.limitations")

        if status == "draft_pending_human_gate" and pending_gates == 0:
            self.error("$.execution_status", "статус ожидания требует хотя бы одной pending-контрольной точки")
        if status == "complete_candidate" and (not returned_branches or not updates):
            self.error("$.execution_status", "завершённый кандидатный проход требует возврата и обновления АРТ-137")
        if status == "complete_accepted":
            if not returned_branches or not updates:
                self.error("$.execution_status", "принятый проход требует возврата и обновления АРТ-137")
            if accepted_gates == 0 or accepted_ideas == 0:
                self.error("$.execution_status", "complete_accepted требует человеческого принятия и идеи со статусом accepted")
        if status in {"complete_candidate", "complete_accepted"} and pending_gates:
            self.error("$.execution_status", "завершённый проход не может иметь сработавший pending human gate")
        if self.critical_unverified_claims and not ({"017", "021", "053"} & route_atoms):
            self.error("$.routes", "критичные неподтверждённые факты требуют маршрута в 017, 021 или 053")

        self._scan_forbidden_keys(root, "$")

    def _validate_art_174(
        self, art: dict[str, Any], context: Any, mode: Any
    ) -> tuple[str, set[str], int, int]:
        if art.get("artifact_id") != "ART-174":
            self.error("$.art_174.artifact_id", "ожидалось 'ART-174'")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.art_174.schema_version", "ожидалась версия '0.2'")
        pass_id = self.require_text(art, "pass_id", "$.art_174")
        self.require_text(art, "execution_context", "$.art_174")
        self.require_text(art, "execution_mode", "$.art_174")
        if art.get("execution_context") != context:
            self.error("$.art_174.execution_context", "не совпадает с корневым контекстом")
        if art.get("execution_mode") != mode:
            self.error("$.art_174.execution_mode", "не совпадает с корневым режимом")

        problem = self.require_dict(art.get("problem_as_given"), "$.art_174.problem_as_given")
        self.require_text(problem, "text", "$.art_174.problem_as_given")
        self.require_text(problem, "source_ref", "$.art_174.problem_as_given")
        self.require_list(art.get("obvious_ideas"), "$.art_174.obvious_ideas")

        understood = self.require_list(
            art.get("problems_as_understood"), "$.art_174.problems_as_understood"
        )
        for idx, value in enumerate(understood):
            path = f"$.art_174.problems_as_understood[{idx}]"
            item = self.require_dict(value, path)
            self.require_text(item, "formulation", path)
            if item.get("status") not in {"inherited", "ai_candidate", "human_approved"}:
                self.error(f"{path}.status", "неизвестный статус рабочей формулировки")
            self.require_text(item, "provenance", path)

        questions = self.require_list(
            art.get("provoking_questions"), "$.art_174.provoking_questions"
        )
        branches = self.require_list(art.get("branches"), "$.art_174.branches")
        if branches and not questions:
            self.error("$.art_174.provoking_questions", "ветви требуют провоцирующего вопроса")

        branch_ids: set[str] = set()
        returned: set[str] = set()
        parent_refs: list[tuple[str, str]] = []
        for idx, value in enumerate(branches):
            path = f"$.art_174.branches[{idx}]"
            branch = self.require_dict(value, path)
            branch_id = self.require_text(branch, "branch_id", path)
            if branch_id in branch_ids:
                self.error(f"{path}.branch_id", "дублирующийся ИД ветви")
            branch_ids.add(branch_id)
            parent = branch.get("parent_branch_id")
            if parent not in (None, ""):
                parent_refs.append((path, str(parent)))

            analogy_type = branch.get("analogy_type")
            source_type = branch.get("source_type")
            experiential = branch.get("experiential_status")
            status = branch.get("status")
            if analogy_type not in ANALOGY_TYPES:
                self.error(f"{path}.analogy_type", f"допустимо: {sorted(ANALOGY_TYPES)}")
            if source_type not in SOURCE_TYPES:
                self.error(f"{path}.source_type", f"допустимо: {sorted(SOURCE_TYPES)}")
            if experiential not in EXPERIENTIAL_STATUSES:
                self.error(f"{path}.experiential_status", "неизвестный опытный статус")
            if status not in BRANCH_STATUSES:
                self.error(f"{path}.status", "неизвестный статус ветви")
            if analogy_type == "personal":
                if experiential == "not_applicable":
                    self.error(f"{path}.experiential_status", "личная аналогия требует явного типа опыта")
                if source_type == "ai" and experiential == "human_lived":
                    self.error(f"{path}.experiential_status", "ИИ не может быть источником human_lived")
            elif experiential != "not_applicable":
                self.warn(f"{path}.experiential_status", "для неличной ветви обычно not_applicable")

            self.require_text(branch, "image_or_metaphor", path)
            self.require_list(branch.get("explored_relations"), f"{path}.explored_relations")
            principles = self.require_list(
                branch.get("transferable_principles"), f"{path}.transferable_principles"
            )
            returns = self.require_list(branch.get("returns"), f"{path}.returns")
            factual_claims = self.require_list(
                branch.get("factual_claims"), f"{path}.factual_claims"
            )
            for claim_idx, claim_value in enumerate(factual_claims):
                claim_path = f"{path}.factual_claims[{claim_idx}]"
                claim = self.require_dict(claim_value, claim_path)
                self.require_text(claim, "claim", claim_path)
                evidence = claim.get("evidence_status")
                if evidence not in EVIDENCE_STATUSES:
                    self.error(f"{claim_path}.evidence_status", "неизвестный доказательный статус")
                if evidence == "verified" and not claim.get("source_ref"):
                    self.error(f"{claim_path}.source_ref", "подтверждённый факт требует источника")
                if claim.get("critical") is True and evidence == "unverified":
                    self.critical_unverified_claims += 1

            if status in {"returned_candidate", "returned_accepted", "needs_validation"}:
                if not principles:
                    self.error(f"{path}.transferable_principles", "возвращённая ветвь требует принципа")
                if not returns:
                    self.error(f"{path}.returns", "возвращённая ветвь требует явного возврата")
                self.require_text(branch, "disrupted_assumption", path)
                self.require_text(branch, "target_mechanism", path)
                returned.add(branch_id)
            if status == "dead_end" and not branch.get("dead_end_reason"):
                self.error(f"{path}.dead_end_reason", "тупик требует причины")

        for path, parent in parent_refs:
            if parent not in branch_ids:
                self.error(f"{path}.parent_branch_id", "родительская ветвь отсутствует")

        gates = self.require_list(art.get("human_gates"), "$.art_174.human_gates")
        accepted_gates = 0
        pending_gates = 0
        for idx, value in enumerate(gates):
            path = f"$.art_174.human_gates[{idx}]"
            gate = self.require_dict(value, path)
            self.require_text(gate, "trigger", path)
            gate_status = gate.get("status")
            if gate_status not in GATE_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(GATE_STATUSES)}")
            if gate_status == "pending" and gate.get("required") is True:
                pending_gates += 1
            if gate_status == "approved":
                accepted_gates += 1
                self.require_text(gate, "decision_source", path)
                self.require_text(gate, "result", path)

        self.require_text(art, "stop_reason", "$.art_174")
        return pass_id, returned, accepted_gates, pending_gates

    def _validate_art_137_updates(
        self, updates: list[Any], pass_id: str, returned: set[str]
    ) -> tuple[set[str], int]:
        refs: set[str] = set()
        accepted = 0
        for idx, value in enumerate(updates):
            path = f"$.art_137_updates[{idx}]"
            item = self.require_dict(value, path)
            for key in (
                "idea_id", "idea_version", "origin_pass_id", "origin_art_174_branch_id",
                "target_problem_or_job", "proposed_mechanism", "provenance", "status",
            ):
                self.require_text(item, key, path)
            if str(item.get("origin_atom")) != "056":
                self.error(f"{path}.origin_atom", "ожидалось '056'")
            if item.get("origin_pass_id") != pass_id:
                self.error(f"{path}.origin_pass_id", "не совпадает с АРТ-174")
            branch_ref = item.get("origin_art_174_branch_id")
            if branch_ref not in returned:
                self.error(f"{path}.origin_art_174_branch_id", "АРТ-137 требует возвращённую ветвь")
            else:
                refs.add(str(branch_ref))
            if item.get("status") not in IDEA_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(IDEA_STATUSES)}")
            if item.get("status") == "accepted":
                accepted += 1
            self.require_list(item.get("assumptions"), f"{path}.assumptions")
            self.require_list(item.get("constraints_or_conflicts"), f"{path}.constraints_or_conflicts")
        return refs, accepted

    def _validate_art_175(
        self, art: dict[str, Any], pass_id: str, update_branch_refs: set[str]
    ) -> None:
        if art.get("artifact_id") != "ART-175":
            self.error("$.art_175.artifact_id", "ожидалось 'ART-175'")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.art_175.schema_version", "ожидалась версия '0.2'")
        if art.get("pass_id") != pass_id:
            self.error("$.art_175.pass_id", "не совпадает с АРТ-174")
        self.require_text(art, "summary", "$.art_175")
        mechanism_refs = self.require_list(
            art.get("concrete_mechanism_refs"), "$.art_175.concrete_mechanism_refs"
        )
        missing = update_branch_refs - {str(value) for value in mechanism_refs}
        if missing:
            self.error("$.art_175.concrete_mechanism_refs", f"не перечислены ветви АРТ-137: {sorted(missing)}")
        self.require_list(
            art.get("strong_images_without_mechanism"),
            "$.art_175.strong_images_without_mechanism",
        )
        self.require_list(art.get("factual_gaps"), "$.art_175.factual_gaps")
        self.require_list(art.get("human_gate_summary"), "$.art_175.human_gate_summary")
        self.require_text(art, "stop_reason", "$.art_175")
        self._validate_routes(
            self.require_list(art.get("routes"), "$.art_175.routes"), "$.art_175.routes"
        )
        self.require_list(art.get("limitations"), "$.art_175.limitations")
        disclaimer = self.require_text(art, "epistemic_disclaimer", "$.art_175")
        if disclaimer and not any(word in disclaimer.lower() for word in ("не доказ", "does not prove")):
            self.warn("$.art_175.epistemic_disclaimer", "явно укажите, что генерация не доказывает свойства решения")

    def _validate_routes(self, routes: list[Any], base_path: str) -> set[str]:
        atoms: set[str] = set()
        for idx, value in enumerate(routes):
            path = f"{base_path}[{idx}]"
            route = self.require_dict(value, path)
            target_atom = route.get("target_atom")
            if target_atom:
                target = str(target_atom).zfill(3)
                atoms.add(target)
                if target not in KNOWN_ROUTE_ATOMS:
                    self.warn(f"{path}.target_atom", "атом вне известного контура 056; проверьте каталог")
            elif not (route.get("human_owner") or route.get("external_method")):
                self.error(path, "требуется target_atom, human_owner или external_method")
            self.require_text(route, "branch_or_mechanism_ref", path)
            self.require_text(route, "reason", path)
            if not (route.get("question") or route.get("handoff_claim")):
                self.error(path, "требуется точный question или handoff_claim")
        return atoms

    def _scan_forbidden_keys(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                child_path = f"{path}.{key}"
                if key in FORBIDDEN_KEYS:
                    self.error(child_path, "поле выполняет запрещённую оценку/выбор внутри 056")
                self._scan_forbidden_keys(item, child_path)
        elif isinstance(value, list):
            for idx, item in enumerate(value):
                self._scan_forbidden_keys(item, f"{path}[{idx}]")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="JSON-пакет АТОМА-056")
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
        print(f"FAIL: {len(validator.errors)} error(s), {len(validator.warnings)} warning(s)")
        return 1
    print(f"PASS: 0 error(s), {len(validator.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
