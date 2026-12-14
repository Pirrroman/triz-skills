#!/usr/bin/env python3
"""Validate the machine-readable output contract of ATOM-055."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


HATS = ("blue", "white", "red", "yellow", "black", "green")
HAT_STATUSES = {"passed", "repeated", "justifiably_skipped", "incomplete"}
COMPLETION_MODES = {"FULL_SIX_HATS", "TASK_SUITABLE_PROFILE"}
EXECUTION_MODES = {"AI-led", "individual-human+AI", "group", "hybrid"}
SOURCE_TYPES = {"human", "ai", "evidence", "joint", "human_material"}
EXECUTION_STATUSES = {
    "qualifying",
    "blue_planning",
    "running_hat",
    "processing_parking",
    "blue_synthesis",
    "draft_pending_human_gate",
    "complete_task_profile",
    "complete_full_six_hats",
    "blocked",
}
FORBIDDEN_DECISION_KEYS = {
    "winner",
    "ranking",
    "scores",
    "final_recommendation",
    "approval_decision",
    "risk_probability",
    "financial_value",
}


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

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

        if str(root.get("atom_id")) != "055":
            self.error("$.atom_id", "ожидалось значение '055'")
        if str(root.get("atom_version")) != "0.2":
            self.error("$.atom_version", "ожидалась версия '0.2'")

        completion_mode = root.get("completion_mode")
        if completion_mode not in COMPLETION_MODES:
            self.error("$.completion_mode", f"допустимо: {sorted(COMPLETION_MODES)}")
        execution_mode = root.get("execution_mode")
        if execution_mode not in EXECUTION_MODES:
            self.error("$.execution_mode", f"допустимо: {sorted(EXECUTION_MODES)}")
        execution_status = root.get("execution_status")
        if execution_status not in EXECUTION_STATUSES:
            self.error("$.execution_status", "неизвестное состояние исполнения")
        if execution_status == "complete_full_six_hats" and completion_mode != "FULL_SIX_HATS":
            self.error("$.execution_status", "полный статус требует FULL_SIX_HATS")
        if execution_status == "complete_task_profile" and completion_mode != "TASK_SUITABLE_PROFILE":
            self.error("$.execution_status", "статус профиля требует TASK_SUITABLE_PROFILE")

        focus = self.require_dict(root.get("focus"), "$.focus")
        focus_id = self.require_text(focus, "idea_id", "$.focus")
        focus_version = self.require_text(focus, "idea_version", "$.focus")
        self.require_text(focus, "question", "$.focus")
        self.require_text(focus, "purpose", "$.focus")
        self.require_text(focus, "boundary", "$.focus")

        art_172 = self.require_dict(root.get("art_172"), "$.art_172")
        pass_id = self._validate_art_172(
            art_172, completion_mode, execution_mode, focus_id, focus_version
        )

        updates = self.require_list(root.get("art_137_updates"), "$.art_137_updates")
        self._validate_art_137_updates(updates, pass_id)

        art_173 = self.require_dict(root.get("art_173"), "$.art_173")
        self._validate_art_173(art_173, completion_mode, execution_status, pass_id)

        routes = self.require_list(root.get("routes"), "$.routes")
        for idx, route_value in enumerate(routes):
            path = f"$.routes[{idx}]"
            route = self.require_dict(route_value, path)
            self.require_text(route, "target_atom", path)
            self.require_text(route, "reason", path)
            if not (route.get("question") or route.get("handoff_claim")):
                self.warn(path, "желателен точный вопрос или передаваемый тезис")

        limitations = self.require_list(root.get("limitations"), "$.limitations")
        if completion_mode == "TASK_SUITABLE_PROFILE" and not limitations:
            self.warn("$.limitations", "для задачеспецифичного профиля обычно нужна явная граница")

        self._scan_forbidden_decision_keys(art_173, "$.art_173")

    def _validate_art_172(
        self,
        art: dict[str, Any],
        completion_mode: Any,
        execution_mode: Any,
        focus_id: str,
        focus_version: str,
    ) -> str:
        if art.get("artifact_id") != "ART-172":
            self.error("$.art_172.artifact_id", "ожидалось 'ART-172'")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.art_172.schema_version", "ожидалась версия '0.2'")
        pass_id = self.require_text(art, "pass_id", "$.art_172")
        if art.get("completion_mode") != completion_mode:
            self.error("$.art_172.completion_mode", "не совпадает с корневым режимом")
        if art.get("execution_mode") != execution_mode:
            self.error("$.art_172.execution_mode", "не совпадает с корневым режимом")

        art_focus = self.require_dict(art.get("focus"), "$.art_172.focus")
        if art_focus.get("idea_id") != focus_id:
            self.error("$.art_172.focus.idea_id", "фокус изменён относительно корня")
        if art_focus.get("idea_version") != focus_version:
            self.error("$.art_172.focus.idea_version", "версия фокуса изменена")

        planned = self.require_list(art.get("planned_sequence"), "$.art_172.planned_sequence")
        actual = self.require_list(art.get("actual_sequence"), "$.art_172.actual_sequence")
        for name, sequence in (("planned_sequence", planned), ("actual_sequence", actual)):
            for idx, hat in enumerate(sequence):
                if hat not in HATS:
                    self.error(f"$.art_172.{name}[{idx}]", f"неизвестная шляпа: {hat!r}")

        hats = self.require_dict(art.get("hats"), "$.art_172.hats")
        human_red_entries = 0
        for hat in HATS:
            path = f"$.art_172.hats.{hat}"
            hat_obj = self.require_dict(hats.get(hat), path)
            status = hat_obj.get("status")
            if status not in HAT_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(HAT_STATUSES)}")
            if completion_mode == "FULL_SIX_HATS" and status not in {"passed", "repeated"}:
                self.error(f"{path}.status", "FULL_SIX_HATS требует фактического покрытия")
            if status == "justifiably_skipped":
                self.require_text(hat_obj, "skip_reason", path)
                self.require_text(hat_obj, "interpretation_impact", path)
            entries = self.require_list(hat_obj.get("entries"), f"{path}.entries")
            for idx, entry_value in enumerate(entries):
                entry_path = f"{path}.entries[{idx}]"
                entry = self.require_dict(entry_value, entry_path)
                source_type = entry.get("source_type")
                if source_type not in SOURCE_TYPES:
                    self.error(f"{entry_path}.source_type", "неизвестный тип источника")
                self.require_text(entry, "entry_id", entry_path)
                self.require_text(entry, "source_id", entry_path)
                self.require_text(entry, "raw_text", entry_path)
                self.require_text(entry, "normalized_claim", entry_path)
                if entry.get("focus_idea_id") != focus_id:
                    self.error(f"{entry_path}.focus_idea_id", "запись относится к другому фокусу")
                if entry.get("focus_idea_version") != focus_version:
                    self.error(f"{entry_path}.focus_idea_version", "запись относится к другой версии")
                if not isinstance(entry.get("iteration"), int) or entry.get("iteration", 0) < 1:
                    self.error(f"{entry_path}.iteration", "требуется целое число >= 1")
                if hat == "white":
                    epistemic = entry.get("epistemic_status")
                    if epistemic not in {"fact", "data", "assumption", "unknown", "evidence_request"}:
                        self.error(f"{entry_path}.epistemic_status", "неизвестный доказательный статус")
                    if epistemic in {"fact", "data"} and not entry.get("source_ref"):
                        self.error(f"{entry_path}.source_ref", "факт/данные требуют источника")
                elif hat == "red":
                    if source_type not in {"human", "human_material"}:
                        self.error(f"{entry_path}.source_type", "красная запись должна быть человеческой")
                    else:
                        human_red_entries += 1
                elif hat == "yellow":
                    for key in ("value_claim", "beneficiary", "mechanism", "conditions"):
                        if not entry.get(key):
                            self.error(f"{entry_path}.{key}", "обязательное поле жёлтой шляпы")
                elif hat == "black":
                    for key in ("concern", "trigger_conditions", "causal_mechanism", "validation_question"):
                        if not entry.get(key):
                            self.error(f"{entry_path}.{key}", "обязательное поле чёрной шляпы")

        hypotheses = self.require_list(
            art.get("machine_reaction_hypotheses"),
            "$.art_172.machine_reaction_hypotheses",
        )
        for idx, hypothesis in enumerate(hypotheses):
            if isinstance(hypothesis, dict) and hypothesis.get("source_type") == "human":
                self.warn(
                    f"$.art_172.machine_reaction_hypotheses[{idx}]",
                    "человеческую реакцию следует хранить в красной шляпе",
                )
        if completion_mode == "FULL_SIX_HATS" and human_red_entries == 0:
            self.error("$.art_172.hats.red", "FULL_SIX_HATS требует реального красного сигнала")

        parking = self.require_list(art.get("parking_lot"), "$.art_172.parking_lot")
        for idx, item_value in enumerate(parking):
            path = f"$.art_172.parking_lot[{idx}]"
            item = self.require_dict(item_value, path)
            self.require_text(item, "parking_id", path)
            self.require_text(item, "raw_text", path)
            if item.get("from_hat") not in HATS or item.get("target_hat") not in HATS:
                self.error(path, "from_hat и target_hat должны быть известными шляпами")
            if item.get("return_status") not in {"pending", "returned", "unresolved"}:
                self.error(f"{path}.return_status", "неизвестный статус парковки")
            if item.get("return_status") == "returned" and not item.get("returned_entry_id"):
                self.error(f"{path}.returned_entry_id", "возвращённая запись требует ссылки")

        self.require_list(art.get("human_gates"), "$.art_172.human_gates")
        return pass_id

    def _validate_art_137_updates(self, updates: list[Any], pass_id: str) -> None:
        for idx, value in enumerate(updates):
            path = f"$.art_137_updates[{idx}]"
            update = self.require_dict(value, path)
            for key in (
                "idea_id",
                "idea_version",
                "parent_idea_id",
                "parent_idea_version",
                "origin_pass_id",
                "origin_art_172_ref",
                "exact_change",
                "target_problem_or_job",
                "proposed_mechanism",
                "provenance",
                "status",
            ):
                self.require_text(update, key, path)
            if str(update.get("origin_atom")) != "055":
                self.error(f"{path}.origin_atom", "ожидалось '055'")
            if update.get("origin_pass_id") != pass_id:
                self.error(f"{path}.origin_pass_id", "не совпадает с АРТ-172")
            green_ids = self.require_list(update.get("green_entry_ids"), f"{path}.green_entry_ids")
            if not green_ids:
                self.error(f"{path}.green_entry_ids", "нужна хотя бы одна зелёная ветвь")

    def _validate_art_173(
        self,
        art: dict[str, Any],
        completion_mode: Any,
        execution_status: Any,
        pass_id: str,
    ) -> None:
        if art.get("artifact_id") != "ART-173":
            self.error("$.art_173.artifact_id", "ожидалось 'ART-173'")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.art_173.schema_version", "ожидалась версия '0.2'")
        if art.get("pass_id") != pass_id:
            self.error("$.art_173.pass_id", "не совпадает с АРТ-172")
        if art.get("completion_mode") != completion_mode:
            self.error("$.art_173.completion_mode", "не совпадает с корневым режимом")
        if art.get("execution_status") != execution_status:
            self.error("$.art_173.execution_status", "не совпадает с корневым статусом")
        self.require_text(art, "art_172_ref", "$.art_173")
        self.require_text(art, "interpretation_boundary", "$.art_173")

        coverage = self.require_dict(art.get("coverage"), "$.art_173.coverage")
        for hat in HATS:
            path = f"$.art_173.coverage.{hat}"
            item = self.require_dict(coverage.get(hat), path)
            if item.get("status") not in HAT_STATUSES:
                self.error(f"{path}.status", "неизвестный статус покрытия")
            if item.get("status") == "justifiably_skipped" and not item.get("reason"):
                self.error(f"{path}.reason", "пропуск требует причины")

        red_present = art.get("human_red_signal_present")
        if not isinstance(red_present, bool):
            self.error("$.art_173.human_red_signal_present", "требуется boolean")
        if completion_mode == "FULL_SIX_HATS" and red_present is not True:
            self.error("$.art_173.human_red_signal_present", "полный проход требует true")

        for key in (
            "participants_and_sources",
            "art_137_updates",
            "human_gates",
            "limitations",
        ):
            self.require_list(art.get(key), f"$.art_173.{key}")
        for key in (
            "white_summary",
            "red_summary",
            "yellow_summary",
            "black_summary",
            "green_summary",
            "blue_summary",
        ):
            self.require_dict(art.get(key), f"$.art_173.{key}")

    def _scan_forbidden_decision_keys(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}"
                if key in FORBIDDEN_DECISION_KEYS:
                    self.error(child_path, "формальная оценка/решение не входит в АТОМ-055")
                self._scan_forbidden_decision_keys(child, child_path)
        elif isinstance(value, list):
            for idx, child in enumerate(value):
                self._scan_forbidden_decision_keys(child, f"{path}[{idx}]")


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМА-055")
    parser.add_argument("package", type=Path, help="Путь к JSON-пакету")
    parser.add_argument("--quiet", action="store_true", help="Печатать только итог")
    args = parser.parse_args()

    try:
        payload = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: файл не найден: {args.package}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2

    validator = Validator()
    validator.validate(payload)

    if not args.quiet:
        for item in validator.errors:
            print(f"ERROR {item}")
        for item in validator.warnings:
            print(f"WARNING {item}")

    if validator.errors:
        print(
            f"INVALID: errors={len(validator.errors)} warnings={len(validator.warnings)}",
            file=sys.stderr,
        )
        return 1

    print(f"VALID: errors=0 warnings={len(validator.warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
