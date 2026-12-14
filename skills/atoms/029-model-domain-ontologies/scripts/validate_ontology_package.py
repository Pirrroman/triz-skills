#!/usr/bin/env python3
"""Validate the machine-readable package for ATOM-029.

The validator checks structural invariants only. It cannot establish domain truth.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Iterable


ALLOWED_FORMALITY = {"conceptual", "semi_formal", "formal"}
ALLOWED_ROLES = {
    "class",
    "instance",
    "attribute",
    "relation",
    "value",
    "role",
    "state",
    "process",
    "unresolved",
}
ALLOWED_ITEM_STATUS = {"candidate", "approved", "rejected", "unresolved"}
ALLOWED_PACKAGE_STATUS = {
    "qualifying",
    "blocked_input_missing",
    "conceptualizing",
    "draft_pending_language_approval",
    "modeling",
    "validating",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
ALLOWED_PRIORITY = {"required", "desired"}
ALLOWED_COVERAGE = {"covered", "partial", "uncovered", "out_of_scope"}
AMBIGUOUS_RELATION_LABELS = {
    "parent",
    "child",
    "parent-child",
    "родитель",
    "ребенок",
    "ребёнок",
    "родитель-ребенок",
    "родитель-ребёнок",
    "связан с",
    "related to",
}


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    path: str
    message: str


class Validator:
    def __init__(self, data: Any):
        self.data = data
        self.findings: list[Finding] = []

    def error(self, code: str, path: str, message: str) -> None:
        self.findings.append(Finding("ERROR", code, path, message))

    def warn(self, code: str, path: str, message: str) -> None:
        self.findings.append(Finding("WARNING", code, path, message))

    def require_text(self, obj: dict[str, Any], key: str, path: str) -> str:
        value = obj.get(key)
        if not isinstance(value, str) or not value.strip():
            self.error("REQUIRED_TEXT", f"{path}.{key}", "Требуется непустая строка.")
            return ""
        return value.strip()

    def require_list(self, obj: dict[str, Any], key: str, path: str) -> list[Any]:
        value = obj.get(key)
        if not isinstance(value, list):
            self.error("REQUIRED_LIST", f"{path}.{key}", "Требуется массив.")
            return []
        return value

    def index_records(
        self, records: list[Any], path: str, *, require_nonempty: bool = True
    ) -> dict[str, dict[str, Any]]:
        if require_nonempty and not records:
            self.error("EMPTY_COLLECTION", path, "Коллекция не должна быть пустой.")
        result: dict[str, dict[str, Any]] = {}
        for idx, item in enumerate(records):
            item_path = f"{path}[{idx}]"
            if not isinstance(item, dict):
                self.error("INVALID_RECORD", item_path, "Запись должна быть объектом.")
                continue
            item_id = self.require_text(item, "id", item_path)
            if not item_id:
                continue
            if item_id in result:
                self.error("DUPLICATE_ID", f"{item_path}.id", f"Повторяется ИД {item_id!r}.")
                continue
            result[item_id] = item
        return result

    def check_enum(self, value: Any, allowed: set[str], path: str, code: str) -> None:
        if value not in allowed:
            self.error(code, path, f"Недопустимое значение {value!r}; допустимо: {sorted(allowed)}.")

    def check_reference_list(
        self,
        value: Any,
        known: set[str],
        path: str,
        *,
        required: bool = False,
    ) -> list[str]:
        if value is None and not required:
            return []
        if not isinstance(value, list):
            self.error("INVALID_REFERENCE_LIST", path, "Ожидается массив идентификаторов.")
            return []
        result: list[str] = []
        for idx, ref in enumerate(value):
            if not isinstance(ref, str) or not ref.strip():
                self.error("INVALID_REFERENCE", f"{path}[{idx}]", "Ссылка должна быть непустой строкой.")
                continue
            ref = ref.strip()
            result.append(ref)
            if ref not in known:
                self.error("UNKNOWN_REFERENCE", f"{path}[{idx}]", f"Неизвестный ИД {ref!r}.")
        return result

    def validate(self) -> list[Finding]:
        if not isinstance(self.data, dict):
            self.error("ROOT_NOT_OBJECT", "$", "Корень JSON должен быть объектом.")
            return self.findings

        data = self.data
        atom = self.require_text(data, "atom", "$")
        if atom and atom != "029":
            self.error("WRONG_ATOM", "$.atom", "Пакет должен относиться к АТОМУ-029.")
        self.require_text(data, "card_version", "$")
        self.require_text(data, "package_id", "$")
        self.require_text(data, "package_version", "$")
        self.require_text(data, "purpose", "$")

        package_status = data.get("status")
        self.check_enum(package_status, ALLOWED_PACKAGE_STATUS, "$.status", "INVALID_PACKAGE_STATUS")

        scope = data.get("scope")
        if not isinstance(scope, dict):
            self.error("REQUIRED_OBJECT", "$.scope", "Требуется объект границы модели.")
            scope = {}
        formality = scope.get("formality_level")
        self.check_enum(formality, ALLOWED_FORMALITY, "$.scope.formality_level", "INVALID_FORMALITY")
        for key in ("included", "excluded", "users"):
            value = scope.get(key)
            if not isinstance(value, list):
                self.error("REQUIRED_LIST", f"$.scope.{key}", "Требуется массив.")
        if isinstance(scope.get("included"), list) and not scope["included"]:
            self.error("EMPTY_SCOPE", "$.scope.included", "Нужно явно указать включённую область.")

        questions = self.require_list(data, "competency_questions", "$")
        question_index = self.index_records(questions, "$.competency_questions")
        required_question_count = 0
        for qid, item in question_index.items():
            path = f"$.competency_questions[{qid}]"
            self.require_text(item, "question", path)
            self.check_enum(item.get("priority"), ALLOWED_PRIORITY, f"{path}.priority", "INVALID_PRIORITY")
            self.check_enum(item.get("coverage"), ALLOWED_COVERAGE, f"{path}.coverage", "INVALID_COVERAGE")
            if item.get("priority") == "required":
                required_question_count += 1
                if package_status == "complete" and item.get("coverage") != "covered":
                    self.error(
                        "REQUIRED_CQ_NOT_COVERED",
                        f"{path}.coverage",
                        "Полный пакет не может оставлять обязательный вопрос непокрытым.",
                    )
        if required_question_count == 0:
            self.error("NO_REQUIRED_CQ", "$.competency_questions", "Нужен хотя бы один обязательный вопрос.")

        sources = self.require_list(data, "sources", "$")
        source_index = self.index_records(sources, "$.sources")
        for sid, item in source_index.items():
            path = f"$.sources[{sid}]"
            self.require_text(item, "kind", path)
            self.require_text(item, "reference", path)

        concepts = self.require_list(data, "concepts", "$")
        concept_index = self.index_records(concepts, "$.concepts")
        normalized_terms: dict[str, list[str]] = defaultdict(list)
        normalized_lexemes: dict[str, list[str]] = defaultdict(list)
        for cid, item in concept_index.items():
            path = f"$.concepts[{cid}]"
            term = self.require_text(item, "preferred_term", path)
            self.require_text(item, "definition", path)
            role = item.get("modeling_role")
            self.check_enum(role, ALLOWED_ROLES, f"{path}.modeling_role", "INVALID_ROLE")
            status = item.get("status")
            self.check_enum(status, ALLOWED_ITEM_STATUS, f"{path}.status", "INVALID_ITEM_STATUS")
            provenance = self.check_reference_list(
                item.get("source_ids"), set(source_index), f"{path}.source_ids"
            )
            if status == "approved" and not provenance and not item.get("decision_id"):
                self.warn(
                    "APPROVED_WITHOUT_PROVENANCE",
                    path,
                    "Утверждённое понятие не связано ни с источником, ни с человеческим решением.",
                )
            if term:
                normalized_terms[normalize(term)].append(cid)
                normalized_lexemes[normalize(term)].append(cid)
            synonyms = item.get("synonyms", [])
            if not isinstance(synonyms, list):
                self.error("INVALID_SYNONYMS", f"{path}.synonyms", "Ожидается массив строк.")
            else:
                for idx, synonym in enumerate(synonyms):
                    if not isinstance(synonym, str) or not synonym.strip():
                        self.error("INVALID_SYNONYM", f"{path}.synonyms[{idx}]", "Синоним должен быть строкой.")
                    else:
                        normalized_lexemes[normalize(synonym)].append(cid)

        for term, ids in normalized_terms.items():
            unique = sorted(set(ids))
            if term and len(unique) > 1:
                self.warn(
                    "DUPLICATE_PREFERRED_TERM",
                    "$.concepts",
                    f"Одинаковый предпочтительный термин у понятий {unique}; проверить многозначность.",
                )
        for lexeme, ids in normalized_lexemes.items():
            unique = sorted(set(ids))
            if lexeme and len(unique) > 1:
                self.warn(
                    "LEXEME_SHARED_BY_CONCEPTS",
                    "$.concepts",
                    f"Лексема {lexeme!r} связана с несколькими понятиями {unique}; нужен явный статус многозначности.",
                )

        relation_types = self.require_list(data, "relation_types", "$")
        relation_index = self.index_records(relation_types, "$.relation_types")
        for rid, item in relation_index.items():
            path = f"$.relation_types[{rid}]"
            label = self.require_text(item, "label", path)
            self.require_text(item, "definition", path)
            self.require_text(item, "relation_class", path)
            status = item.get("status")
            self.check_enum(status, ALLOWED_ITEM_STATUS, f"{path}.status", "INVALID_ITEM_STATUS")
            for key in ("source_roles", "target_roles"):
                roles = item.get(key)
                if not isinstance(roles, list) or not roles:
                    self.error("INVALID_ROLE_DOMAIN", f"{path}.{key}", "Нужен непустой массив ролей или ['*'].")
                    continue
                for idx, role in enumerate(roles):
                    if role != "*" and role not in ALLOWED_ROLES:
                        self.error("INVALID_ROLE", f"{path}.{key}[{idx}]", f"Неизвестная роль {role!r}.")
            if normalize(label) in AMBIGUOUS_RELATION_LABELS:
                self.error(
                    "AMBIGUOUS_RELATION_LABEL",
                    f"{path}.label",
                    "Интерфейсная или неопределённая подпись не может быть смысловым предикатом.",
                )
            if item.get("strict_hierarchy"):
                source_roles = item.get("source_roles") if isinstance(item.get("source_roles"), list) else []
                target_roles = item.get("target_roles") if isinstance(item.get("target_roles"), list) else []
                if "class" not in source_roles:
                    self.error("STRICT_HIERARCHY_DOMAIN", f"{path}.source_roles", "Строгое подчинение должно исходить из класса.")
                if "class" not in target_roles:
                    self.error("STRICT_HIERARCHY_RANGE", f"{path}.target_roles", "Строгое подчинение должно вести в класс.")

        edges = self.require_list(data, "edges", "$")
        edge_index = self.index_records(edges, "$.edges", require_nonempty=False)
        triples: dict[tuple[str, str, str], list[str]] = defaultdict(list)
        strict_adjacency: dict[str, list[str]] = defaultdict(list)
        for eid, item in edge_index.items():
            path = f"$.edges[{eid}]"
            source = self.require_text(item, "source", path)
            predicate = self.require_text(item, "predicate", path)
            target = self.require_text(item, "target", path)
            status = item.get("status")
            self.check_enum(status, ALLOWED_ITEM_STATUS, f"{path}.status", "INVALID_ITEM_STATUS")
            provenance = self.check_reference_list(
                item.get("source_ids"), set(source_index), f"{path}.source_ids"
            )
            if source not in concept_index:
                self.error("UNKNOWN_SOURCE_NODE", f"{path}.source", f"Неизвестное понятие {source!r}.")
            if target not in concept_index:
                self.error("UNKNOWN_TARGET_NODE", f"{path}.target", f"Неизвестное понятие {target!r}.")
            relation = relation_index.get(predicate)
            if relation is None:
                self.error("UNKNOWN_PREDICATE", f"{path}.predicate", f"Неизвестный предикат {predicate!r}.")
            elif source in concept_index and target in concept_index:
                self.check_domain_range(item, path, relation, concept_index)
                if relation.get("strict_hierarchy") and status != "rejected":
                    strict_adjacency[source].append(target)
            if status == "approved" and not provenance and not item.get("decision_id"):
                self.warn(
                    "APPROVED_EDGE_WITHOUT_PROVENANCE",
                    path,
                    "Утверждённое ребро не связано ни с источником, ни с человеческим решением.",
                )
            if source and predicate and target and status != "rejected":
                triples[(source, predicate, target)].append(eid)

        for triple, ids in triples.items():
            if len(ids) > 1:
                self.warn("DUPLICATE_EDGE", "$.edges", f"Тройка {triple} повторяется в рёбрах {ids}.")

        for cycle in find_cycles(strict_adjacency):
            self.error(
                "STRICT_HIERARCHY_CYCLE",
                "$.edges",
                "Цикл строгого подчинения: " + " -> ".join(cycle),
            )

        axioms = data.get("axioms")
        if not isinstance(axioms, list):
            self.error("REQUIRED_LIST", "$.axioms", "Требуется массив, допускается пустой.")
        if formality == "formal" and isinstance(axioms, list) and not axioms:
            self.warn("FORMAL_WITHOUT_AXIOMS", "$.axioms", "Формальный режим не содержит аксиом.")

        decisions = data.get("human_decisions")
        if not isinstance(decisions, list):
            self.error("REQUIRED_LIST", "$.human_decisions", "Требуется массив, допускается пустой.")

        validation = data.get("validation")
        if not isinstance(validation, dict):
            self.error("REQUIRED_OBJECT", "$.validation", "Требуется объект результатов проверки.")
            validation = {}
        approval = data.get("human_approval")
        if not isinstance(approval, dict):
            self.error("REQUIRED_OBJECT", "$.human_approval", "Требуется объект человеческого утверждения.")
            approval = {}

        if package_status == "complete":
            if approval.get("status") != "approved":
                self.error("COMPLETE_WITHOUT_APPROVAL", "$.human_approval.status", "Полный пакет требует человеческого утверждения.")
            if not isinstance(approval.get("owner"), str) or not approval.get("owner", "").strip():
                self.error("APPROVAL_OWNER_MISSING", "$.human_approval.owner", "Нужно указать владельца решения.")
            if validation.get("structural") != "passed":
                self.error("STRUCTURAL_VALIDATION_NOT_PASSED", "$.validation.structural", "Полный пакет требует пройденной структурной проверки.")
            if formality == "formal" and validation.get("logical") not in {"passed", "issues_documented"}:
                self.error("LOGICAL_VALIDATION_MISSING", "$.validation.logical", "Формальный пакет требует логической проверки или явного протокола конфликтов.")

        routes = data.get("routes")
        if not isinstance(routes, list):
            self.error("REQUIRED_LIST", "$.routes", "Требуется массив, допускается пустой.")

        return self.findings

    def check_domain_range(
        self,
        edge: dict[str, Any],
        path: str,
        relation: dict[str, Any],
        concepts: dict[str, dict[str, Any]],
    ) -> None:
        source_role = concepts[edge["source"]].get("modeling_role")
        target_role = concepts[edge["target"]].get("modeling_role")
        source_roles = relation.get("source_roles", [])
        target_roles = relation.get("target_roles", [])
        if "*" not in source_roles and source_role not in source_roles:
            self.error(
                "DOMAIN_VIOLATION",
                f"{path}.source",
                f"Роль {source_role!r} не допускается предикатом {edge['predicate']!r}.",
            )
        if "*" not in target_roles and target_role not in target_roles:
            self.error(
                "RANGE_VIOLATION",
                f"{path}.target",
                f"Роль {target_role!r} не допускается предикатом {edge['predicate']!r}.",
            )


def normalize(value: str) -> str:
    return " ".join(value.casefold().replace("ё", "е").split())


def find_cycles(adjacency: dict[str, list[str]]) -> list[list[str]]:
    color: dict[str, int] = defaultdict(int)
    stack: list[str] = []
    position: dict[str, int] = {}
    cycles: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()

    def visit(node: str) -> None:
        color[node] = 1
        position[node] = len(stack)
        stack.append(node)
        for nxt in adjacency.get(node, []):
            if color[nxt] == 0:
                visit(nxt)
            elif color[nxt] == 1:
                cycle = stack[position[nxt] :] + [nxt]
                core = cycle[:-1]
                rotations = [tuple(core[i:] + core[:i]) for i in range(len(core))]
                key = min(rotations) if rotations else tuple()
                if key not in seen:
                    seen.add(key)
                    cycles.append(cycle)
        stack.pop()
        position.pop(node, None)
        color[node] = 2

    nodes = set(adjacency)
    for targets in adjacency.values():
        nodes.update(targets)
    for node in sorted(nodes):
        if color[node] == 0:
            visit(node)
    return cycles


def serialize_report(findings: Iterable[Finding]) -> dict[str, Any]:
    items = list(findings)
    return {
        "errors": sum(item.severity == "ERROR" for item in items),
        "warnings": sum(item.severity == "WARNING" for item in items),
        "findings": [asdict(item) for item in items],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМА-029.")
    parser.add_argument("package", type=Path, help="Путь к ontology-package.json")
    parser.add_argument("--strict", action="store_true", help="Считать предупреждения ошибкой запуска.")
    parser.add_argument("--report", type=Path, help="Сохранить машинный JSON-отчёт.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        with args.package.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR PARSE {args.package}: {exc}", file=sys.stderr)
        return 2

    findings = Validator(data).validate()
    report = serialize_report(findings)
    for item in findings:
        print(f"{item.severity} {item.code} {item.path}: {item.message}")
    print(f"SUMMARY errors={report['errors']} warnings={report['warnings']}")

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if report["errors"]:
        return 1
    if args.strict and report["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
