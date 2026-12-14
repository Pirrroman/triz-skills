#!/usr/bin/env python3
"""Validate a machine-readable ATOM-061 package."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any


STATUSES = {
    "qualifying",
    "drafting_specification",
    "awaiting_specification_gate",
    "modeling_cash_flows",
    "awaiting_data_gate",
    "calculating",
    "countercheck",
    "review_pending_human_gate",
    "complete_approved",
    "blocked",
}
APPROVALS = {"pending", "approved", "rejected", "not_applicable"}
EPISTEMIC = {
    "observed_fact",
    "confirmed_contractual_data",
    "calculated_model",
    "expert_judgment",
    "forecast",
    "assumption",
    "unknown",
}
METRICS = {"npv", "roi", "payback", "discounted_payback", "irr", "other"}
ROUTES = {"016", *{f"{value:03d}" for value in range(41, 70)}, "085"}


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def obj(self, value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            self.error(path, "ожидался объект")
            return {}
        return value

    def arr(self, value: Any, path: str) -> list[Any]:
        if not isinstance(value, list):
            self.error(path, "ожидался массив")
            return []
        return value

    def text(self, obj: dict[str, Any], key: str, path: str) -> str:
        value = obj.get(key)
        if not isinstance(value, str) or not value.strip():
            self.error(f"{path}.{key}", "требуется непустая строка")
            return ""
        return value.strip()

    def number(self, obj: dict[str, Any], key: str, path: str) -> float | None:
        value = obj.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            self.error(f"{path}.{key}", "требуется конечное число")
            return None
        return float(value)

    @staticmethod
    def norm_ref(value: Any) -> str:
        return str(value).strip().upper().replace("АРТ-", "ART-")

    def artifact_header(self, art: dict[str, Any], expected: str, path: str) -> None:
        if self.norm_ref(art.get("artifact_id")) != expected:
            self.error(f"{path}.artifact_id", f"ожидалось {expected}")
        self.text(art, "schema_version", path)

    def validate(self, package: dict[str, Any]) -> None:
        if str(package.get("atom_id")) != "061":
            self.error("$.atom_id", "ожидалось 061")
        if str(package.get("atom_version")) != "0.1":
            self.error("$.atom_version", "ожидалось 0.1")
        context = package.get("execution_context")
        if context not in {"system_project", "ad_hoc"}:
            self.error("$.execution_context", "допустимо system_project или ad_hoc")
        status = package.get("execution_status")
        if status not in STATUSES:
            self.error("$.execution_status", f"допустимо: {sorted(STATUSES)}")
        self.text(package, "execution_mode", "$")
        task = self.validate_task(self.obj(package.get("task_context"), "$.task_context"), context)
        self.validate_gates(self.obj(package.get("human_gates"), "$.human_gates"), status)
        art_189 = self.validate_189(self.obj(package.get("art_189"), "$.art_189"), task)

        art_190_raw = package.get("art_190")
        art_191_raw = package.get("art_191")
        art_192_raw = package.get("art_192")
        later = {"awaiting_data_gate", "calculating", "countercheck", "review_pending_human_gate", "complete_approved"}
        if status in later and art_190_raw is None:
            self.error("$.art_190", f"статус {status} требует АРТ-190")
        if status in {"countercheck", "review_pending_human_gate", "complete_approved"} and art_191_raw is None:
            self.error("$.art_191", f"статус {status} требует АРТ-191")
        if status in {"review_pending_human_gate", "complete_approved"} and art_192_raw is None:
            self.error("$.art_192", f"статус {status} требует АРТ-192")

        rows: list[dict[str, Any]] = []
        if art_190_raw is not None:
            rows = self.validate_190(self.obj(art_190_raw, "$.art_190"), task, art_189)
        if art_191_raw is not None:
            self.validate_191(self.obj(art_191_raw, "$.art_191"), rows, art_189)
        if art_192_raw is not None:
            self.validate_192(self.obj(art_192_raw, "$.art_192"), task, status)
        self.validate_routes(self.arr(package.get("planned_routes", []), "$.planned_routes"))
        self.arr(package.get("limitations", []), "$.limitations")
        self.obj(package.get("telemetry", {}), "$.telemetry")
        self.forbid_probability_layer(package)

    def validate_task(self, task: dict[str, Any], context: Any) -> dict[str, Any]:
        for key in (
            "context_id",
            "decision_informed",
            "decision_owner_role",
            "solution_ref",
            "solution_version",
            "base_scenario_ref",
            "perspective",
        ):
            self.text(task, key, "$.task_context")
        refs = self.arr(task.get("input_refs"), "$.task_context.input_refs")
        if context == "system_project":
            normalized = {self.norm_ref(value) for value in refs}
            if not normalized.intersection({"ART-001", "ART-133", "ART-134"}):
                self.error("$.task_context.input_refs", "system_project требует ART-001/133/134")
            for ref in ("ART-178", "ART-179", "ART-180"):
                if ref not in normalized:
                    self.error("$.task_context.input_refs", f"system_project требует {ref}")
            for value in range(117, 124):
                ref = f"ART-{value:03d}"
                if ref not in normalized:
                    self.error("$.task_context.input_refs", f"system_project требует {ref}")
        return task

    def validate_gates(self, gates: dict[str, Any], status: Any) -> None:
        parsed: dict[str, dict[str, Any]] = {}
        for name in ("specification_approval", "data_confirmation", "final_review"):
            gate = self.obj(gates.get(name), f"$.human_gates.{name}")
            parsed[name] = gate
            if gate.get("status") not in APPROVALS:
                self.error(f"$.human_gates.{name}.status", f"допустимо: {sorted(APPROVALS)}")
            self.text(gate, "approver_role", f"$.human_gates.{name}")
            if gate.get("status") == "approved":
                self.text(gate, "decision_source", f"$.human_gates.{name}")
        spec = parsed.get("specification_approval", {})
        data = parsed.get("data_confirmation", {})
        final = parsed.get("final_review", {})
        after_spec = {"modeling_cash_flows", "awaiting_data_gate", "calculating", "countercheck", "review_pending_human_gate", "complete_approved"}
        after_data = {"calculating", "countercheck", "review_pending_human_gate", "complete_approved"}
        if status in after_spec and spec.get("status") != "approved":
            self.error("$.human_gates.specification_approval.status", f"статус {status} требует approved")
        if status in after_data and data.get("status") != "approved":
            self.error("$.human_gates.data_confirmation.status", f"статус {status} требует approved")
        if status == "awaiting_specification_gate" and spec.get("status") != "pending":
            self.error("$.human_gates.specification_approval.status", "ожидалось pending")
        if status == "awaiting_data_gate" and data.get("status") != "pending":
            self.error("$.human_gates.data_confirmation.status", "ожидалось pending")
        if status == "review_pending_human_gate" and final.get("status") != "pending":
            self.error("$.human_gates.final_review.status", "ожидалось pending")
        if status == "complete_approved" and final.get("status") != "approved":
            self.error("$.human_gates.final_review.status", "ожидалось approved")

    def validate_189(self, art: dict[str, Any], task: dict[str, Any]) -> dict[str, Any]:
        self.artifact_header(art, "ART-189", "$.art_189")
        for key in ("case_id", "solution_ref", "solution_version", "decision_owner_role", "base_scenario_ref", "perspective", "horizon", "period_unit", "currency", "price_basis"):
            self.text(art, key, "$.art_189")
        for key in ("solution_ref", "solution_version", "decision_owner_role", "base_scenario_ref", "perspective"):
            if art.get(key) != task.get(key):
                self.error(f"$.art_189.{key}", "не совпадает с task_context")
        if art.get("inflation_regime") not in {"nominal", "real"}:
            self.error("$.art_189.inflation_regime", "допустимо nominal или real")
        if art.get("tax_regime") not in {"pre_tax", "post_tax"}:
            self.error("$.art_189.tax_regime", "допустимо pre_tax или post_tax")
        discount = self.obj(art.get("discount_policy"), "$.art_189.discount_policy")
        if discount.get("method") not in {"constant_rate", "explicit_factors"}:
            self.error("$.art_189.discount_policy.method", "допустимо constant_rate или explicit_factors")
        self.text(discount, "source_ref", "$.art_189.discount_policy")
        if discount.get("human_approved") not in {True, False}:
            self.error("$.art_189.discount_policy.human_approved", "требуется boolean")
        metrics = self.arr(art.get("metric_policies"), "$.art_189.metric_policies")
        for index, raw in enumerate(metrics):
            path = f"$.art_189.metric_policies[{index}]"
            item = self.obj(raw, path)
            if item.get("metric") not in METRICS:
                self.error(f"{path}.metric", f"допустимо: {sorted(METRICS)}")
            self.text(item, "definition", path)
            self.text(item, "decision_rule", path)
            self.text(item, "rule_source", path)
            if item.get("metric") == "roi":
                for key in ("numerator_definition", "denominator_definition", "horizon"):
                    self.text(item, key, path)
        if not any(isinstance(item, dict) and item.get("metric") == "npv" for item in metrics):
            self.warn("$.art_189.metric_policies", "ЧПС отсутствует; требуется явное основание неприменимости")
        self.obj(art.get("cash_flow_policies"), "$.art_189.cash_flow_policies")
        self.arr(art.get("sensitivity_plan"), "$.art_189.sensitivity_plan")
        self.arr(art.get("deterministic_scenarios", []), "$.art_189.deterministic_scenarios")
        self.text(art, "nonmonetized_effects_policy", "$.art_189")
        return art

    def validate_190(self, art: dict[str, Any], task: dict[str, Any], art_189: dict[str, Any]) -> list[dict[str, Any]]:
        self.artifact_header(art, "ART-190", "$.art_190")
        for key in ("case_id", "solution_ref", "solution_version", "currency", "period_unit"):
            self.text(art, key, "$.art_190")
        if art.get("case_id") != art_189.get("case_id"):
            self.error("$.art_190.case_id", "не совпадает с АРТ-189")
        if art.get("solution_ref") != task.get("solution_ref") or art.get("solution_version") != task.get("solution_version"):
            self.error("$.art_190", "версия решения не совпадает с task_context")
        if art.get("currency") != art_189.get("currency") or art.get("period_unit") != art_189.get("period_unit"):
            self.error("$.art_190", "валюта/шаг не совпадают с АРТ-189")
        rows = self.arr(art.get("cash_flow_rows"), "$.art_190.cash_flow_rows")
        if not rows:
            self.error("$.art_190.cash_flow_rows", "требуется хотя бы одна строка")
        seen: set[str] = set()
        parsed: list[dict[str, Any]] = []
        for index, raw in enumerate(rows):
            path = f"$.art_190.cash_flow_rows[{index}]"
            row = self.obj(raw, path)
            row_id = self.text(row, "row_id", path)
            if row_id in seen:
                self.error(f"{path}.row_id", "дублирующийся ИД")
            seen.add(row_id)
            self.text(row, "category", path)
            period = self.number(row, "period", path)
            baseline = self.number(row, "baseline", path)
            solution = self.number(row, "solution", path)
            incremental = self.number(row, "incremental_cash_flow", path)
            if None not in (baseline, solution, incremental) and not math.isclose(solution - baseline, incremental, rel_tol=1e-9, abs_tol=1e-9):
                self.error(f"{path}.incremental_cash_flow", "должен равняться solution - baseline")
            if period is not None and period < 0:
                self.error(f"{path}.period", "должен быть >= 0")
            if row.get("epistemic_status") not in EPISTEMIC:
                self.error(f"{path}.epistemic_status", f"допустимо: {sorted(EPISTEMIC)}")
            self.text(row, "source_ref", path)
            self.text(row, "units", path)
            self.text(row, "formula_or_driver", path)
            if row.get("cash_or_accounting") not in {"cash", "accounting"}:
                self.error(f"{path}.cash_or_accounting", "допустимо cash или accounting")
            include = row.get("include_in_cash_model")
            if not isinstance(include, bool):
                self.error(f"{path}.include_in_cash_model", "требуется boolean")
            if row.get("cash_or_accounting") == "accounting" and include is True:
                self.error(path, "бухгалтерская строка не может входить в денежный итог")
            if row.get("sunk_cost") is True and include is True:
                self.error(path, "невозвратная затрата не может входить в решение")
            factor = self.number(row, "discount_factor", path)
            discounted = self.number(row, "discounted_cash_flow", path)
            if None not in (incremental, factor, discounted) and not math.isclose(incremental * factor, discounted, rel_tol=1e-8, abs_tol=1e-8):
                self.error(f"{path}.discounted_cash_flow", "не равно incremental_cash_flow × discount_factor")
            parsed.append(row)
        return parsed

    def validate_191(self, art: dict[str, Any], rows: list[dict[str, Any]], art_189: dict[str, Any]) -> None:
        self.artifact_header(art, "ART-191", "$.art_191")
        if art.get("case_id") != art_189.get("case_id"):
            self.error("$.art_191.case_id", "не совпадает с АРТ-189")
        metrics = self.arr(art.get("metrics"), "$.art_191.metrics")
        npv_value = None
        for index, raw in enumerate(metrics):
            path = f"$.art_191.metrics[{index}]"
            item = self.obj(raw, path)
            if item.get("metric") not in METRICS:
                self.error(f"{path}.metric", f"допустимо: {sorted(METRICS)}")
            self.text(item, "definition", path)
            self.text(item, "formula_or_algorithm", path)
            self.text(item, "units", path)
            value = item.get("value")
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                self.error(f"{path}.value", "требуется число или null")
            self.text(item, "decision_rule", path)
            self.text(item, "rule_source", path)
            if item.get("metric") == "roi":
                for key in ("numerator_definition", "denominator_definition", "horizon"):
                    self.text(item, key, path)
            if item.get("metric") == "irr":
                roots = self.arr(item.get("roots"), f"{path}.roots")
                if item.get("root_count") != len(roots):
                    self.error(f"{path}.root_count", "не совпадает с числом roots")
            if item.get("metric") == "npv" and isinstance(value, (int, float)) and not isinstance(value, bool):
                npv_value = float(value)
        if rows and npv_value is not None:
            calculated = sum(float(row["discounted_cash_flow"]) for row in rows if row.get("include_in_cash_model") is True)
            if not math.isclose(npv_value, calculated, rel_tol=1e-8, abs_tol=1e-8):
                self.error("$.art_191.metrics[npv].value", "не совпадает с суммой дисконтированных строк АРТ-190")
        self.arr(art.get("sensitivity"), "$.art_191.sensitivity")
        self.arr(art.get("break_even"), "$.art_191.break_even")
        self.arr(art.get("deterministic_scenarios"), "$.art_191.deterministic_scenarios")
        self.arr(art.get("metric_conflicts"), "$.art_191.metric_conflicts")
        self.arr(art.get("machine_countercheck"), "$.art_191.machine_countercheck")

    def validate_192(self, art: dict[str, Any], task: dict[str, Any], status: Any) -> None:
        self.artifact_header(art, "ART-192", "$.art_192")
        for key in ("case_id", "solution_ref", "solution_version", "base_scenario_ref", "perspective", "investment_logic", "human_interpretation"):
            self.text(art, key, "$.art_192")
        for key in ("solution_ref", "solution_version", "base_scenario_ref", "perspective"):
            if art.get(key) != task.get(key):
                self.error(f"$.art_192.{key}", "не совпадает с task_context")
        refs = {self.norm_ref(value) for value in self.arr(art.get("artifact_refs"), "$.art_192.artifact_refs")}
        for ref in ("ART-189", "ART-190", "ART-191"):
            if ref not in refs:
                self.error("$.art_192.artifact_refs", f"требуется {ref}")
        self.arr(art.get("key_assumptions"), "$.art_192.key_assumptions")
        self.arr(art.get("limitations"), "$.art_192.limitations")
        self.arr(art.get("nonmonetized_effects"), "$.art_192.nonmonetized_effects")
        self.arr(art.get("metric_conflicts"), "$.art_192.metric_conflicts")
        approval = self.obj(art.get("human_approval"), "$.art_192.human_approval")
        if status == "complete_approved" and approval.get("status") != "approved":
            self.error("$.art_192.human_approval.status", "complete_approved требует approved")
        if approval.get("status") == "approved":
            self.text(approval, "decision_source", "$.art_192.human_approval")
        self.validate_routes(self.arr(art.get("routes"), "$.art_192.routes"), "$.art_192.routes")

    def validate_routes(self, routes: list[Any], base_path: str = "$.planned_routes") -> None:
        for index, raw in enumerate(routes):
            path = f"{base_path}[{index}]"
            route = self.obj(raw, path)
            atom = str(route.get("atom_id", ""))
            if atom not in ROUTES:
                self.error(f"{path}.atom_id", f"недопустимый маршрут {atom}")
            self.text(route, "reason", path)

    def forbid_probability_layer(self, value: Any, path: str = "$") -> None:
        forbidden = {"probability", "probabilities", "distribution", "correlation", "monte_carlo", "likelihood"}
        if isinstance(value, dict):
            for key, child in value.items():
                if str(key).lower() in forbidden:
                    self.error(f"{path}.{key}", "вероятностный слой относится к АТОМУ-062")
                self.forbid_probability_layer(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                self.forbid_probability_layer(child, f"{path}[{index}]")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ATOM-061 investment-case JSON")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        package = json.loads(args.input.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    validator = Validator()
    if not isinstance(package, dict):
        validator.error("$", "ожидался объект")
    else:
        validator.validate(package)
    for warning in validator.warnings:
        print(f"WARNING: {warning}")
    for error in validator.errors:
        print(f"ERROR: {error}")
    if validator.errors:
        print(f"FAILED: {len(validator.errors)} error(s), {len(validator.warnings)} warning(s)")
        return 1
    print(f"OK: ATOM-061 package valid; {len(validator.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
