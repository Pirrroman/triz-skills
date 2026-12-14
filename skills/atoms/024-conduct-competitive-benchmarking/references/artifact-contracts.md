# Контракты артефактов АТОМА-024

## Содержание

1. Входные контракты
2. Общий машинный пакет
3. Набор конкурентов
4. Паспорта показателей
5. АРТ-013
6. АРТ-014
7. АРТ-004 и АРТ-005
8. Контроль качества и человеческие решения
9. Форматы передачи

## 1. Входные контракты

### АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ` — обязательно

Минимальные поля:

- `artifact_id`, `version`, `target_atom: "024"`;
- `question`, `dependent_decision`, `expected_output`, `sufficiency_criterion`;
- `focus_object`, `analysis_level`;
- `as_of_date`, `period_or_time_window`, `geography`, `segment_scope`;
- `allowed_sources`, `access_constraints`, `human_decision_owner`.

### Внутренняя базовая линия — обязательно

Принимать как разрешённый внутренний материал. Для каждого значения хранить внутренний идентификатор источника, владельца/систему, период, определение, единицу и правила доступа. Если сырые данные требуют отдельной подготовки, маршрутизировать в 028; не маскировать такую работу внутри 024.

### Условные артефакты

- АРТ-002 `ПАКЕТ_КАБИНЕТНОГО_ИССЛЕДОВАНИЯ` от 017;
- АРТ-006 `РЕЕСТР_ТЕХНОЛОГИЧЕСКИХ_КАНДИДАТОВ` от 021;
- АРТ-007 `ПАКЕТ_ТЕХНОЛОГИЧЕСКОГО_СКАУТИНГА` от 021;
- иные проверенные сведения с происхождением, датой и границами применимости.

Наличие условных входов не отменяет АРТ-001 и внутреннюю базовую линию.

## 2. Общий машинный пакет

Использовать верхний уровень:

```json
{
  "atom_id": "024",
  "atom_version": "0.2",
  "profile": "standalone",
  "status": "complete",
  "external_search_performed": true,
  "art_001": {},
  "comparators": [],
  "metric_passports": [],
  "art_013": {},
  "art_014": {},
  "art_004": {},
  "art_005": {},
  "quality_control": {},
  "human_gates": {}
}
```

Допустимые `profile`:

- `standalone`;
- `pb001_disrupt`;
- `pb002_quarterly_trends`;
- `pb003_innovation_potential`.

Допустимые `status`:

- `blocked_inputs`;
- `blocked_access`;
- `scope_change_required`;
- `not_applicable`;
- `partial`;
- `pending_human_approval`;
- `complete`.

## 3. Набор конкурентов

Каждая запись `comparators[]`:

```json
{
  "object_id": "OBJ-001",
  "name": "Фокусный продукт",
  "object_role": "focus",
  "comparator_type": "focus",
  "analysis_level": "product",
  "inclusion_basis": ["общая потребность", "совпадающий сегмент"],
  "boundary_notes": "",
  "approved_before_interpretation": true
}
```

Правила:

- иметь ровно один `object_role: focus`;
- использовать `object_role: competitor` для остальных;
- использовать `comparator_type: direct_competitor | substitute | boundary_case` для сравниваемых объектов;
- иметь не менее одного `direct_competitor` для `complete`;
- не смешивать уровни анализа внутри одного `comparison_id`.

## 4. Паспорта показателей

Каждая запись `metric_passports[]`:

```json
{
  "metric_id": "MET-001",
  "name": "Время выполнения сценария",
  "exact_definition": "Медианное время от ... до ...",
  "formula": "median(completed_at - started_at)",
  "unit": "minute",
  "preference_direction": "lower",
  "period_or_date": "2026-Q2",
  "geography": "RU",
  "segment_scope": "крупные компании",
  "allowed_normalization": "единый сценарий и границы времени",
  "comparability_rule": "одинаковые начало, конец и совокупность",
  "decision_use": "приоритизация улучшения процесса",
  "critical": true,
  "include_in_summary_score": false,
  "weight": null
}
```

Допустимые `preference_direction`: `higher | lower | target | descriptive`.

Если используется сводный балл, у всех включённых показателей задавать числовой `weight`, а сумма весов должна быть равна 1 с допустимой погрешностью округления.

## 5. АРТ-013

`art_013.schema_version` должен быть `0.1`. Единица хранения — одно наблюдение `объект x показатель`.

```json
{
  "schema_version": "0.1",
  "comparison_id": "CMP-001",
  "observations": [
    {
      "observation_id": "OBS-001",
      "object_id": "OBJ-001",
      "object_role": "focus",
      "metric_id": "MET-001",
      "metric_name": "Время выполнения сценария",
      "metric_definition": "Медианное время от ... до ...",
      "preference_direction": "lower",
      "value_status": "available",
      "raw_value": 18.2,
      "raw_unit": "minute",
      "period_or_date": "2026-Q2",
      "geography": "RU",
      "segment_scope": "крупные компании",
      "source_refs": ["INT-001"],
      "value_type": "observed",
      "estimation_method": null,
      "normalized_value": 18.2,
      "normalized_unit": "minute",
      "normalization_method": "identity",
      "comparability": "high",
      "limitation_reason": "",
      "gap_vs_focus_or_reference": null,
      "gap_formula": null,
      "confidence": "high",
      "comment": ""
    }
  ]
}
```

Допустимые значения:

- `value_status`: `available | missing | not_disclosed | not_found | not_applicable`;
- `value_type`: `observed | estimated`;
- `comparability`: `high | medium | low | incomparable | not_assessed`;
- `confidence`: `high | medium | low | not_assessable`.

Правила:

- при `value_status != available` использовать `raw_value: null`, не ноль;
- при `value_type: estimated` заполнять `estimation_method` и указывать диапазон/неопределённость в комментарии или структурированном расширении;
- сохранять исходное и нормализованное значения отдельно;
- при `incomparable` не рассчитывать числовой разрыв;
- хранить идентификаторы источников непосредственно в строке.

## 6. АРТ-014

`art_014.schema_version` должен быть `0.1`. Обязательные поля для `complete`:

```json
{
  "schema_version": "0.1",
  "purpose_and_decision": "...",
  "focus_object": "...",
  "scope": {
    "analysis_level": "product",
    "as_of_date": "2026-08-26",
    "period_or_time_window": "2026-Q2",
    "geography": "RU",
    "segment_scope": "крупные компании"
  },
  "comparator_set_rationale": "...",
  "measurement_passport_summary": "...",
  "art_013_ref": "CMP-001",
  "key_gaps_and_relative_strengths": [],
  "incomparable_or_missing_data": [],
  "temporal_dynamics_if_available": [],
  "practice_hypotheses": [],
  "summary_score_used": false,
  "summary_score_method": null,
  "summary_score_sensitivity": [],
  "limitations": [],
  "sources_and_search_log_refs": [],
  "questions_for_follow_up": [],
  "recommended_update_date": "2026-11-26",
  "handoff": []
}
```

Каждая `practice_hypotheses[]` должна отделять наблюдение от причинного вывода:

```json
{
  "hypothesis": "Практика может быть связана с разрывом ...",
  "evidence_status": "hypothesis_only",
  "supporting_observation_refs": ["OBS-003"],
  "alternative_explanations": ["масштаб", "состав клиентов"],
  "transferability_conditions": ["сопоставимый процесс"],
  "next_check": "АТОМ-034 или профильная проверка"
}
```

Не использовать `practice_hypotheses` как скрытую рекомендацию. Если `summary_score_used: true`, заполнять метод и непустую проверку чувствительности.

## 7. АРТ-004 и АРТ-005

Если `external_search_performed: true`, включать оба объекта.

Минимум для `art_004.sources[]`:

- `source_id`, `title`, `publisher_or_owner`, `url_or_internal_ref`;
- `source_type`, `publication_or_access_date`;
- `primary_or_secondary`, `origin_group`;
- `used_for`, `limitations`.

Минимум для `art_005.search_iterations[]`:

- `iteration_id`, `date`, `query_or_channel`, `scope`;
- `results_reviewed`, `sources_added`, `decision`;
- `remaining_gap`, `stop_signal`.

Не создавать фиктивные АРТ-004/005, если внешнего поиска не было. Тогда использовать `external_search_performed: false` и ссылаться на ранее квалифицированные входные артефакты.

## 8. Контроль качества и человеческие решения

`quality_control` должен содержать булевы признаки:

- `question_and_decision_fixed`;
- `unit_and_scope_fixed`;
- `boundary_checked`;
- `comparator_set_precommitted`;
- `metric_passports_precommitted`;
- `focus_baseline_comparable_or_limit_explicit`;
- `observations_traceable`;
- `raw_and_normalized_separated`;
- `missing_never_treated_as_zero`;
- `comparability_assessed`;
- `gaps_reproducible`;
- `weights_precommitted_or_not_used`;
- `sensitivity_done_or_not_applicable`;
- `causality_separated`;
- `transferability_limits_explicit`;
- `search_stop_rule_met_or_not_applicable`;
- `residual_questions_routed`;
- `human_gates_passed`.

`human_gates` должен содержать:

- `scope_approved`;
- `comparator_set_approved_before_interpretation`;
- `critical_metrics_approved`;
- `weights_precommitted_or_not_used`;
- `disputed_comparability_resolved_or_disclosed`;
- `practice_interpretation_approved_or_left_as_hypothesis`;
- `final_package_approved`;
- `decisions` — список решений с ролью, датой, предметом и результатом.

Для `complete` все булевы признаки должны быть `true`. Если финальное утверждение отсутствует, использовать `pending_human_approval`.

## 9. Форматы передачи

По умолчанию передавать:

1. Краткий управленческий вывод.
2. Паспорт рамки и набора сравнения.
3. АРТ-013 как таблицу или ссылку на таблицу.
4. АРТ-014 как структурированный пакет.
5. Статус качества, человеческие решения и адресный маршрут.

Для таблицы сохранять формулы разрывов, типизированные даты/числа, источники и статусы сопоставимости. Для автоматизации создавать JSON и запускать валидатор навыка.
