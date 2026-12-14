# Контракты артефактов АТОМА-025

## Содержание

1. Входные контракты
2. Общий машинный пакет
3. Правило корпуса
4. АРТ-015
5. АРТ-016
6. АРТ-017
7. АРТ-004 и АРТ-005
8. Контроль качества и человеческие решения
9. Форматы передачи

## 1. Входные контракты

### АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ` — обязательно

Минимальные поля:

- `artifact_id`, `version`, `target_atom: "025"`;
- `question`, `dependent_decision`, `expected_output`, `sufficiency_criterion`;
- `domain_scope`, `geography`, `period_or_time_window`, `as_of_date`;
- `allowed_sources`, `access_constraints`, `human_decision_owner`.

### Корпус отраслевых отчётов — обязательно

Принимать как файлы, законно доступные ссылки или список документов. Если файлов ещё нет, требовать правило целевого формирования корпуса. Не принимать рекламный перечень недоступных платных отчётов как полноценный корпус.

### Условные артефакты

- АРТ-004 `РЕЕСТР_ИСТОЧНИКОВ_ИССЛЕДОВАНИЯ`;
- АРТ-002 `ПАКЕТ_КАБИНЕТНОГО_ИССЛЕДОВАНИЯ`;
- иные утверждённые артефакты, задающие контекст или перечень отчётов.

Наличие условных входов не отменяет АРТ-001 и корпус/правило корпуса.

## 2. Общий машинный пакет

Использовать верхний уровень:

```json
{
  "atom_id": "025",
  "atom_version": "0.2",
  "profile": "standalone",
  "status": "complete",
  "external_search_performed": false,
  "art_001": {},
  "corpus_rule": {},
  "art_015": {},
  "art_016": {},
  "art_017": {},
  "art_004": null,
  "art_005": null,
  "quality_control": {},
  "human_gates": {}
}
```

Допустимые `profile`:

- `standalone`;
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

## 3. Правило корпуса

`corpus_rule` должно содержать:

```json
{
  "corpus_id": "CORPUS-001",
  "formation_mode": "provided",
  "report_types": ["industry", "market", "government"],
  "publisher_classes": ["association", "consultancy", "public_body"],
  "domain_scope": "...",
  "geography": ["RU"],
  "period_or_time_window": "2023-2026",
  "cutoff_date": "2026-08-26",
  "minimum_access_status": "full_text",
  "inclusion_criteria": ["..."],
  "exclusion_criteria": ["..."],
  "edition_policy": "separate_record_per_edition",
  "sufficiency_rule": "...",
  "search_stop_rule": "...",
  "approved": true
}
```

Допустимые `formation_mode`: `provided | targeted_addition`. Для `targeted_addition` устанавливать `external_search_performed: true` и вести АРТ-004/005.

## 4. АРТ-015 `РЕЕСТР_ОТРАСЛЕВЫХ_ОТЧЁТОВ`

`art_015.schema_version` должен быть `0.1`. Единица хранения — одна конкретная редакция отчёта.

```json
{
  "schema_version": "0.1",
  "corpus_id": "CORPUS-001",
  "reports": [
    {
      "report_id": "REP-001",
      "title": "...",
      "publisher": "...",
      "organization_type": "consultancy",
      "authors": ["..."],
      "publication_date": "2026-05-10",
      "edition": "2026",
      "locator": "https://example.org/report",
      "access_status": "full_text",
      "purpose_and_audience": "...",
      "sponsor_or_interest": "...",
      "domain_scope": "...",
      "geography": ["RU"],
      "actual_data_period": "2024-2025",
      "forecast_horizon": "2030",
      "stated_methodology": "...",
      "primary_data_and_sample": "...",
      "secondary_sources": ["SRC-001"],
      "market_and_segment_definitions": "...",
      "units_currency_base_year": "RUB, 2025 prices",
      "key_assumptions_or_scenarios": ["..."],
      "origin_group_id": "ORG-001",
      "fitness": {
        "authenticity": "high",
        "credibility": "medium",
        "representativeness": "medium",
        "meaning": "high",
        "method_transparency": "medium",
        "currency": "high",
        "fitness_for_question": "medium",
        "notes": "..."
      },
      "inclusion_status": "included",
      "decision_reason": "..."
    }
  ]
}
```

Допустимые значения:

- `access_status`: `full_text | abridged | summary_only | inaccessible`;
- `inclusion_status`: `included | limited | excluded`;
- измерения `fitness`: `high | medium | low | unknown`.

Правила:

- регистрировать разные редакции отдельно;
- не считать `summary_only` полным доступом;
- для `limited` и `excluded` заполнять `decision_reason`;
- использовать `origin_group_id: "unknown"`, если происхождение не установлено;
- не выводить единый рейтинг доверия из измерений `fitness` по умолчанию.

## 5. АРТ-016 `МАТРИЦА_ИЗВЛЕЧЕНИЯ_ИЗ_ОТРАСЛЕВЫХ_ОТЧЁТОВ`

`art_016.schema_version` должен быть `0.1`. Единица хранения — один элемент одного отчёта.

```json
{
  "schema_version": "0.1",
  "extraction_id": "EXTRACT-001",
  "corpus_id": "CORPUS-001",
  "coding_scheme": ["market_size", "drivers", "barriers"],
  "elements": [
    {
      "element_id": "EL-001",
      "report_id": "REP-001",
      "analytic_category": "market_size",
      "statement_or_metric": "Размер рынка",
      "element_type": "author_estimate",
      "classification_status": "clear",
      "value_or_claim": "...",
      "raw_value": 120.0,
      "unit": "billion RUB",
      "currency": "RUB",
      "base_year_or_period": "2025",
      "forecast_horizon": null,
      "geography": "RU",
      "segment": "...",
      "exact_definition": "...",
      "locator": "p. 42, table 7",
      "stated_primary_source": "...",
      "origin_group_id": "ORG-001",
      "key_assumptions": ["..."],
      "normalized_value": 120.0,
      "normalization_rule": "identity",
      "comparability": "high",
      "independence_status": "dependent",
      "confidence": "medium",
      "contradictions_and_notes": "..."
    }
  ]
}
```

Допустимые значения:

- `element_type`: `observed_or_cited | author_estimate | forecast_or_scenario | interpretation | recommendation`;
- `classification_status`: `clear | ambiguous`;
- `comparability`: `high | partial | low | incomparable | not_assessed`;
- `independence_status`: `independent | dependent | unknown`;
- `confidence`: `high | medium | low | not_assessable`.

Правила:

- заполнять `report_id`, `element_type`, `locator` и `origin_group_id` для каждого элемента;
- для количественного значения сохранять определение, период, географию, сегмент и единицу;
- для `forecast_or_scenario` заполнять `forecast_horizon` и допущения либо явно указывать их недоступность;
- не использовать `normalized_value` без `normalization_rule`;
- не называть элементы одной `origin_group_id` независимыми друг от друга;
- не использовать `ambiguous` элемент как единственную основу точного вывода.

## 6. АРТ-017 `ПАКЕТ_АНАЛИЗА_ОТРАСЛЕВЫХ_ОТЧЁТОВ`

`art_017.schema_version` должен быть `0.1`. Для `complete` заполнять:

```json
{
  "schema_version": "0.1",
  "purpose_and_decision": "...",
  "scope": {
    "domain_scope": "...",
    "geography": ["RU"],
    "period_or_time_window": "2023-2026",
    "cutoff_date": "2026-08-26"
  },
  "corpus_rule_ref": "CORPUS-001",
  "art_015_ref": "CORPUS-001",
  "extraction_scheme_summary": "...",
  "art_016_ref": "EXTRACT-001",
  "answer": "...",
  "agreement_map": {
    "strong_consensus": [],
    "partial_consensus": [],
    "contradictions": [],
    "unique_claims": [],
    "blind_spots": []
  },
  "comparable_quantitative_ranges": [],
  "origin_groups_and_primary_sources": [],
  "conclusions": [
    {
      "conclusion_id": "CON-001",
      "text": "...",
      "conclusion_class": "interpretive_synthesis",
      "element_refs": ["EL-001"],
      "confidence": "medium",
      "decision_relevance": "..."
    }
  ],
  "facts_estimates_forecasts_interpretations_recommendations_separated": true,
  "corpus_and_access_limitations": [],
  "verification_questions": [],
  "sources_and_search_log_refs": [],
  "handoff": []
}
```

Допустимые `conclusion_class`:

- `observed_evidence`;
- `author_estimate_based`;
- `forecast_based`;
- `interpretive_synthesis`;
- `researcher_recommendation`.

Каждый вывод должен ссылаться на существующие `element_refs`. Для рекомендации отдельно показывать доказательную основу и человеческое утверждение; не переносить рекомендации авторов отчётов как собственные.

## 7. АРТ-004 и АРТ-005

Если `external_search_performed: true`, включать оба объекта.

Минимум для `art_004.sources[]`:

- `source_id`, `title`, `publisher_or_owner`, `url_or_internal_ref`;
- `source_type`, `publication_or_access_date`;
- `primary_or_secondary`, `origin_group_id`;
- `used_for`, `limitations`.

Минимум для `art_005.search_iterations[]`:

- `iteration_id`, `date`, `query_or_channel`, `scope`;
- `results_reviewed`, `sources_added`, `decision`;
- `remaining_gap`, `stop_signal`.

Если внешнего поиска не было, использовать `external_search_performed: false` и `art_004: null`, `art_005: null`. Не создавать пустые артефакты ради прохождения формальной проверки.

## 8. Контроль качества и человеческие решения

`quality_control` должен содержать булевы признаки:

- `question_scope_fixed`;
- `corpus_rule_reproducible`;
- `report_editions_registered`;
- `access_limits_explicit`;
- `methods_notes_appendices_reviewed_or_limit_explicit`;
- `element_types_separated`;
- `quantitative_context_complete`;
- `origin_groups_traced`;
- `raw_and_normalized_separated`;
- `normalization_reproducible`;
- `incomparable_not_averaged`;
- `forecasts_not_facts`;
- `historical_forecast_check_done_or_not_applicable`;
- `conflicts_explained_or_disclosed`;
- `claims_traceable`;
- `publisher_reputation_not_substitute`;
- `missing_method_not_reconstructed`;
- `search_stop_rule_met_or_not_applicable`;
- `residual_questions_routed`;
- `human_gates_passed`.

`human_gates` должен содержать:

- `question_scope_approved`;
- `corpus_or_inclusion_rule_approved`;
- `disputed_comparability_resolved_or_disclosed`;
- `critical_normalization_approved`;
- `high_impact_conclusions_approved`;
- `final_package_approved`;
- `decisions` — список решений с ролью, датой, предметом и результатом.

Для `complete` все булевы признаки должны быть `true`. Если финальное утверждение отсутствует, использовать `pending_human_approval`.

## 9. Форматы передачи

По умолчанию передавать:

1. Ответ на зависимый вопрос и уровень уверенности.
2. Границы и правило корпуса.
3. АРТ-015 как реестр либо ссылку на него.
4. АРТ-016 как матрицу либо ссылку на неё.
5. АРТ-017, ограничения, человеческие решения и адресный маршрут.

Для таблицы сохранять типизированные числа/даты, исходные и нормализованные значения, точные указатели и группы происхождения. Для автоматизации создавать JSON и запускать валидатор навыка.
