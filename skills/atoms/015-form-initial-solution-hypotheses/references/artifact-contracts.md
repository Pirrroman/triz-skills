# Контракты АТОМА-015

## Оглавление

1. Входной контракт
2. Корневой машинный пакет
3. АРТ-129
4. АРТ-130
5. АРТ-131
6. Человеческое утверждение
7. Инварианты согласованности
8. Допустимые состояния

## 1. Входной контракт

Принимать один базовый вход:

- АРТ-113 `ПАКЕТ_РЕФРЕЙМИНГА_ЗАДАЧИ`; либо
- документированный эквивалент утверждённой рамки с ИД, версией, происхождением, владельцем и человеческим утверждением.

Подключать предпочтительно, но не обязательно:

- АРТ-116 — работы пользователей;
- АРТ-119 — ограничения, допущения и границы;
- АРТ-123 — критерии успеха и метрики;
- АРТ-128 — внешний контекст.

Подключать условно АРТ-105–112, 114–127 и уже существующие квалифицированные результаты 017–040/078–084/080. Предзаданное решение хранить как внешний кандидат с исходной формулировкой и происхождением, а не как факт пригодности.

## 2. Корневой машинный пакет

Использовать UTF-8 JSON:

```json
{
  "schema_version": "0.2",
  "atom": "015",
  "status": "complete",
  "mode": "exploratory_hypothesis_formation",
  "execution_profile": "standalone",
  "execution_context": {},
  "art_129": {},
  "art_130": {},
  "art_131": {}
}
```

### `execution_context`

Требовать:

- `run_id`, `analysis_date`, `purpose`, `supported_decision`;
- `owner` — человек/роль, владеющие портфелем;
- `frame` — `id`, `version`, `approval_status`, `approved_by`, `approval_date`;
- `input_artifacts` — массив `{artifact_id, version, applicability, usage, source}`;
- `preselected_candidates` — исходные идеи с автором, датой и неизменённым текстом;
- `tool_access`, `limitations` и `open_questions`.

Допустимые `mode`: `preselected_hypothesis`, `exploratory_hypothesis_formation`.

Допустимые `execution_profile`: `standalone`, `pb001_disrupt`.

Для входов разрешать `applicability`: `applicable`, `not_applicable`, `already_covered_equivalently`, `unknown`. Значение `usage` должно быть `base_frame`, `preferred_input`, `conditional_input`, `context_only` или `not_used`. Не превращать preferred/conditional в required.

## 3. АРТ-129

Использовать:

```json
{
  "artifact_id": "АРТ-129",
  "version": "1.0",
  "frame_ref": "АРТ-113@1.0",
  "mode": "exploratory_hypothesis_formation",
  "hypotheses": [],
  "deduplication_log": [],
  "portfolio_diversity": {},
  "human_approval": {}
}
```

### Гипотеза

Одна запись — одно раннее направление и механизм:

```json
{
  "id": "H-001",
  "version": "1.0",
  "origin": {
    "type": "analytical_hypothesis",
    "author_or_source": "...",
    "source_ref": "АРТ-113@1.0",
    "original_text": "..."
  },
  "frame_ref": "АРТ-113@1.0",
  "branch_ref": null,
  "actor_or_side": "...",
  "job_or_progress": "...",
  "problem_or_desired_result": "...",
  "intervention_class": "...",
  "mechanism": "...",
  "expected_result": "...",
  "completeness_gaps": [],
  "success_refs": ["АРТ-123@1.0"],
  "constraint_refs": ["АРТ-119@1.0"],
  "context_refs": ["АРТ-128@1.0"],
  "basis_items": [],
  "supporting_evidence_refs": [],
  "contradicting_evidence_refs": [],
  "alternative_mechanism_or_counterhypothesis": "...",
  "unknowns": [],
  "assumption_refs": ["A-001"],
  "side_effects": [],
  "conflicts": [],
  "criticality": "critical",
  "status": "candidate",
  "human_decision": {}
}
```

Допустимые `origin.type` и `basis_items[].type`:

- `input_evidence`;
- `source_position`;
- `analytical_hypothesis`;
- `analogy`;
- `participant_proposal`;
- `assumption`.

Каждый `basis_item` содержит `id`, `type`, `statement`, `source_ref` или явное `source_ref: null`, а также `epistemic_note`. Не называть `analytical_hypothesis`, `analogy`, `participant_proposal` или `assumption` доказательством.

Допустимые `criticality`: `critical`, `material`, `exploratory`.

Допустимые `status`: `candidate`, `needs_clarification`, `blocked_by_conditions`, `routed`, `removed`.

Для пустого `intervention_class`, `mechanism` или `expected_result` требовать соответствующий код в `completeness_gaps`: `missing_intervention`, `missing_mechanism`, `missing_expected_result`, с объяснением в `unknowns`. В `complete` не допускать пустую часть без явного пробела и маршрута.

Для `critical` требовать контргипотезу/альтернативный механизм либо явный пробел `missing_counterhypothesis`. Непустой массив `contradicting_evidence_refs` не обязателен, если входы не содержат противоречащего свидетельства; в этом случае фиксировать факт проверки в `basis_items` или `human_decision`.

### Дедубликация

В `deduplication_log` хранить:

```json
{
  "id": "D-001",
  "source_hypothesis_refs": ["H-001", "H-002"],
  "decision": "merged",
  "result_hypothesis_ref": "H-001",
  "mechanism_comparison": "...",
  "rationale": "...",
  "approved_by": "..."
}
```

Допустимые `decision`: `merged`, `kept_separate`, `removed_as_duplicate`. Для `merged`/`removed_as_duplicate` требовать результат или замену; для `kept_separate` — различие механизмов.

### Разнообразие портфеля

В `portfolio_diversity` хранить:

- `quota_policy: "no_universal_quota"`;
- `dimensions_checked`: механизмы, принципы воздействия, точки вмешательства, стороны/работы, ограничения;
- `mechanism_groups` — группы и ссылки на гипотезы;
- `gaps` и `additional_iteration_performed`;
- `sufficiency_rationale` — почему портфель достаточен именно для маршрутизации.

Не хранить числовой рейтинг качества, победителя или обязательную квоту.

## 4. АРТ-130

Использовать:

```json
{
  "artifact_id": "АРТ-130",
  "version": "1.0",
  "art_129_ref": "АРТ-129@1.0",
  "records": []
}
```

Одна запись — одна предпосылка или неизвестность:

```json
{
  "id": "A-001",
  "hypothesis_refs": ["H-001"],
  "statement": "...",
  "type": "technical_feasibility",
  "status": "solution_specific_assumption",
  "condition_ref": null,
  "current_basis": "...",
  "depends_on": [],
  "consequence_if_false": "...",
  "supporting_indicator": "...",
  "falsifying_indicator": "...",
  "supporting_evidence_refs": [],
  "contradicting_evidence_refs": [],
  "related_hypothesis_refs": [],
  "blocking_level": "blocking",
  "information_needed": "...",
  "recommended_route": {
    "route_via": "016",
    "target_atoms": ["017"],
    "required_result_or_evidence": "..."
  },
  "owner": "...",
  "review_trigger": "...",
  "human_decision": {}
}
```

Допустимые `type`: `mechanism`, `behavior_and_adoption`, `technical_feasibility`, `organizational`, `economic_resource`, `legal_ethical`, `external_dependency`, `side_effect`, `other_defined`.

Допустимые `status`: `condition_from_art117`, `solution_specific_assumption`, `unknown`, `disputed`.

Для `condition_from_art117` требовать `condition_ref` и не копировать содержание условия как новую предпосылку. Для остальных `condition_ref` может быть ссылкой на связанное условие, но не меняет семантику записи.

Допустимые `blocking_level`: `blocking`, `non_blocking`, `unknown`, `not_applicable`. Не заменять это числовым баллом.

Для существенной записи требовать `consequence_if_false`, `supporting_indicator` или объяснение невозможности наблюдения, `falsifying_indicator` или пометку ограниченной проверяемости, `information_needed` и маршрут либо человеческое решение.

## 5. АРТ-131

Использовать:

```json
{
  "artifact_id": "АРТ-131",
  "version": "1.0",
  "frame_ref": "АРТ-113@1.0",
  "input_versions": [],
  "mode": "exploratory_hypothesis_formation",
  "portfolio_logic": "...",
  "hypothesis_refs": ["H-001"],
  "assumption_refs": ["A-001"],
  "mechanism_diversity": "...",
  "deduplication_summary": "...",
  "critical_assumptions_and_unknowns": [],
  "constraint_conflicts": [],
  "counterevidence_and_alternatives": [],
  "side_effects": [],
  "reentry_requests": [],
  "routing_requests": [],
  "limitations": [],
  "explicit_nonclaims": [],
  "human_approval": {}
}
```

### Возвраты

Каждый `reentry_request` содержит:

- `id`, `target_atom` из 008–014;
- `affected_hypothesis_refs`;
- `defect_or_change`, `why_material`, `required_human_or_artifact_action`;
- `current_work_status` и `version_impact`.

Не создавать общий возврат во все 008–014.

### Маршрутизационные запросы

Каждый `routing_request` содержит:

- `id`, `source_refs`, `question_or_required_result`;
- `why_needed`, `decision_affected`, `object_and_boundary`;
- `required_evidence_or_output_class`;
- `route_via: "016"`;
- `candidate_target_atoms` и `blocking`;
- `sufficiency_criterion`, `owner`, `status`.

Допустимые `status`: `open`, `qualified_candidate`, `blocked`, `human_decision_required`, `closed_by_existing_input`.

В `explicit_nonclaims` требовать для `complete`:

- `not_a_detailed_solution_set`;
- `not_a_ranking_or_winner`;
- `not_a_test_or_experiment_plan`;
- `not_evidence_of_suitability`.

## 6. Человеческое утверждение

Использовать:

```json
{
  "status": "approved_with_changes",
  "approver": "...",
  "role": "...",
  "date": "2026-08-26",
  "rationale": "...",
  "portfolio_boundary_decision": "...",
  "sensitive_hypotheses_decisions": [],
  "removed_alternatives_decisions": [],
  "constraint_reconciliation_decisions": [],
  "residual_uncertainty_accepted": true
}
```

Допустимые `status`: `pending`, `approved`, `approved_with_changes`, `rejected`, `not_required`. Для `complete` требовать `approved` или `approved_with_changes`, идентифицированного человека/роль, решение по границе портфеля и явное принятие остаточной неопределённости.

## 7. Инварианты согласованности

Проверять:

1. Все `assumption_refs` гипотез существуют в АРТ-130, а все `hypothesis_refs` предпосылок существуют в АРТ-129.
2. Все существенные гипотезы связаны с рамкой, стороной/работой или имеют явный пробел и маршрут.
3. `condition_from_art117` содержит внешнюю ссылку и не маскируется как новая решение-специфичная предпосылка.
4. Новый доказательный вопрос проходит через 016; АРТ-129–131 не маркируются доказательным входом 080.
5. Нет ключей `overall_score`, `composite_score`, `priority_score`, `winner`, `selected_solution` или иной скрытой финальной селекции.
6. `removed` и объединённые гипотезы имеют прослеживаемое основание; удаление содержательно значимой альтернативы утверждено человеком.
7. Для профиля `pb001_disrupt` заполнены поля дизрапта из `references/playbooks.md` либо явно указан пробел и маршрут проверки.

## 8. Допустимые состояния

Корневой `status`:

- рабочие: `qualifying`, `selecting_mode`, `extracting_candidates`, `forming_hypotheses`, `mapping_assumptions`, `challenging`, `deduplicating`, `pending_human_approval`;
- остановка: `blocked_inputs`, `reentry_required`, `research_gap`, `blocked`;
- конечные: `not_applicable`, `complete`.

Не использовать `complete`, если есть неразрешённый блокирующий конфликт, неутверждённая граница портфеля, скрытый рейтинг, невалидная ссылка, критичная гипотеза без контрпроверки либо отсутствующий элемент механизма без явного пробела и маршрута.
