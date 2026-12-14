# Контракты АТОМА-014

## Оглавление

1. Входной контракт
2. Корневой машинный пакет
3. АРТ-124
4. АРТ-125
5. АРТ-126
6. АРТ-127
7. АРТ-128
8. Человеческое утверждение
9. Инварианты согласованности
10. Допустимые состояния

## 1. Входной контракт

Принимать один базовый вход:

- АРТ-113 `ПАКЕТ_РЕФРЕЙМИНГА_ЗАДАЧИ`; либо
- документированный эквивалент утверждённой рабочей рамки с ИД, версией, происхождением, владельцем и человеческим утверждением.

Подключать условно:

- АРТ-105–110 из 008–009 — ветви проблемы и заинтересованные стороны;
- АРТ-116 из 011 — работы и желаемые результаты;
- АРТ-119 из 012 — условия, допущения и границы;
- АРТ-123 из 013 — критерии успеха и метрики;
- АРТ-002/003/004, АРТ-007/010/017 и иные существующие исследовательские пакеты;
- актуальные внешние документы, статистику, нормативные акты и отраслевые/научные материалы с происхождением.

Для `PERIODIC_DELTA` подключать предыдущие утверждённые версии АРТ-124–128 как условные ссылки. Не считать их обязательными для `BASELINE`. Не требовать предварительного 017; отсутствие доказательной базы фиксировать и маршрутизировать.

## 2. Корневой машинный пакет

Использовать UTF-8 JSON:

```json
{
  "schema_version": "0.4",
  "atom": "014",
  "status": "complete",
  "mode": "BASELINE",
  "execution_profile": "standalone",
  "execution_context": {},
  "art_124": {},
  "art_125": {},
  "art_126": {},
  "art_127": {},
  "art_128": {}
}
```

### `execution_context`

Требовать:

- `run_id`, `analysis_date`, `purpose`, `supported_decision`;
- `owner` — человек/роль, владеющие контекстным срезом;
- `frame` — `id`, `version`, `approval_status`, `approved_by`, `approval_date`;
- `input_artifacts` — канонические ИД и версии фактически использованных входов;
- `current_fact_policy` — правило актуальной проверки изменчивых фактов;
- `tool_access` — доступность веб-поиска, внутренних данных и иных источников;
- `limitations` — известные ограничения выполнения.

Допустимые `execution_profile`: `standalone`, `pb001_disrupt`, `pb002_quarterly_trends`, `pb003_innovation_potential`.

## 3. АРТ-124

Использовать:

```json
{
  "artifact_id": "АРТ-124",
  "version": "1.0",
  "frame_ref": "FRAME-1@1.0",
  "purpose": "...",
  "decision_question": "...",
  "focus_system": {},
  "geographies": [],
  "horizons": [],
  "required_lenses": [],
  "additional_tags": [],
  "relevance_rule": "...",
  "materiality_rule": "...",
  "evidence_policy": {},
  "contradiction_policy": "...",
  "research_boundary": {},
  "sufficiency_rule": "...",
  "owner": "...",
  "human_gates": [],
  "previous_snapshot": null,
  "comparability": null
}
```

### Граница среза

Требовать:

- `focus_system`: `id`, `name`, `included`, `excluded`, `rationale`;
- `geographies`: массив `{id, level, name, rationale}`;
- `horizons`: массив `{id, label, start, end, rationale}` либо понятный относительный горизонт;
- `required_lenses`: ровно `political`, `economic`, `social`, `technological`, `environmental`, `legal`;
- `additional_tags` — только обоснованные дополнительные линзы;
- `relevance_rule` — какой путь влияния делает фактор частью анализа;
- `materiality_rule` — что считается способным изменить постановку/решение;
- `sufficiency_rule` — критерий остановки, не равный фиксированному числу пунктов.

### Политика доказательств

В `evidence_policy` хранить:

- `preferred_source_types`, `critical_claim_standard`;
- `freshness_rules` по классу изменчивых фактов;
- `required_source_fields`;
- `conflict_handling`;
- `no_model_memory_for_current_facts: true`;
- `unverified_status: "requires_verification"`.

В `research_boundary` хранить `light_fact_check_allowed`, критерий существенного нового поиска и `route_atom: "017"` либо профильный атом.

### Повторный срез

Для `PERIODIC_DELTA` требовать:

```json
{
  "previous_snapshot": {
    "snapshot_date": "2026-05-31",
    "approval_status": "approved",
    "artifact_refs": ["АРТ-124@0.9", "АРТ-125@0.9", "АРТ-126@0.9", "АРТ-127@0.9", "АРТ-128@0.9"]
  },
  "comparability": {
    "status": "compatible",
    "dimensions_checked": ["focus_system", "geographies", "horizons", "classification_rules"],
    "differences": [],
    "decision": "delta"
  }
}
```

Допустимые `comparability.status`: `compatible`, `partially_compatible`, `incompatible`. При `incompatible` не разрешать `complete` в режиме delta; ставить `scope_rebase_required`.

## 4. АРТ-125

Использовать:

```json
{
  "artifact_id": "АРТ-125",
  "version": "1.0",
  "art_124_ref": "АРТ-124@1.0",
  "sources": [],
  "records": []
}
```

Одна запись — один нормализованный фактор или сигнал.

### Источник

Каждая запись `sources` содержит:

- `id`, `source_type`, `title`, `publisher_or_owner`;
- `url_or_locator`, `published_at`, `period_covered`;
- `geography`, `checked_at`, `supports_claim`;
- `method_or_definition`, `quality_note`, `access_status`.

Допустимые `source_type`: `official_law`, `official_statistics`, `primary_document`, `regulatory_registry`, `peer_reviewed`, `industry_data`, `news_signal`, `secondary_review`, `internal_qualified`, `other_defined`.

### Запись фактора

Требовать:

```json
{
  "id": "F-001",
  "version": "1.0",
  "statement": "Одно атомарное утверждение",
  "tags": ["technological", "legal"],
  "primary_tag": "technological",
  "temporal_status": "emerging_signal",
  "geography_refs": ["GEO-1"],
  "observation_period": "2026-Q3",
  "horizon_refs": ["H-1"],
  "evidence_refs": ["SRC-1"],
  "contradicting_evidence_refs": [],
  "materiality": {"level": "high", "rationale": "..."},
  "evidence_strength": {"level": "medium", "rationale": "..."},
  "future_uncertainty": {"level": "high", "rationale": "..."},
  "time_proximity": {"level": "medium", "rationale": "..."},
  "change_velocity": {"level": "high", "rationale": "..."},
  "relevance_mechanism": "...",
  "affected_refs": ["АРТ-119@1.0"],
  "alternative_interpretations": ["..."],
  "monitoring_trigger": "...",
  "verification_question": "...",
  "research_request_ref": "RQ-001",
  "delta": null,
  "human_review": {}
}
```

Допустимые `tags`: шесть обязательных линз и значения из `additional_tags`. Один фактор разрешено помечать несколькими тегами. `primary_tag` служит только навигации.

Допустимые `temporal_status`: `current_condition`, `persistent_trend`, `emerging_signal`, `potential_disruption`, `context_hypothesis`.

Уровни пяти осей: `low`, `medium`, `high`, `unknown`, `not_applicable`; каждый уровень требует `rationale`. Не создавать интегральный балл.

Для `current_condition` и `persistent_trend` требовать непустые `evidence_refs`, период, географию и дату проверки источника. Для `emerging_signal` требовать источник сигнала, альтернативную трактовку и триггер. Для `potential_disruption` не хранить вероятность без ссылки на профильную модель. Для `context_hypothesis` требовать вопрос и маршрут проверки.

### Delta

В `PERIODIC_DELTA` требовать:

```json
{
  "status": "strengthened",
  "previous_factor_ref": "F-001@0.9",
  "change_basis": "Новое первичное свидетельство",
  "changed_evidence_refs": ["SRC-9"]
}
```

Допустимые статусы: `new`, `strengthened`, `weakened`, `confirmed`, `refuted`, `retired`, `unchanged`. Для `new` предыдущая ссылка не требуется; для остальных обязательна. Не удалять историческую запись.

## 5. АРТ-126

Использовать:

```json
{
  "artifact_id": "АРТ-126",
  "version": "1.0",
  "art_125_ref": "АРТ-125@1.0",
  "relationships": []
}
```

Для каждой связи требовать:

- `id`, `from_factor_ref`, `to_factor_ref`;
- `relationship_type`;
- `direction`: `directed`, `bidirectional`, `undirected`;
- `rationale`, `evidence_refs`, `evidence_status`;
- `lag_or_horizon`, `conditions`, `alternative_interpretation`;
- `affected_refs`, `route_flags`, `human_review`.

Допустимые `relationship_type`: `co_occurs`, `amplifies`, `weakens`, `transmits_influence`, `creates_dependency`, `conflicts_with`, `possible_causal_hypothesis`, `other_defined`.

Допустимые `evidence_status`: `observed_association`, `analytical_interaction`, `hypothesis`, `requires_verification`. Не использовать `proven_causality` внутри 014. В `route_flags` разрешать `requires_034`, `requires_036`, `requires_040`.

## 6. АРТ-127

Использовать:

```json
{
  "artifact_id": "АРТ-127",
  "version": "1.0",
  "art_125_ref": "АРТ-125@1.0",
  "art_126_ref": "АРТ-126@1.0",
  "implications": [],
  "research_requests": [],
  "reentry_requests": [],
  "monitoring_items": []
}
```

### Последствие

Требовать:

- `id`, `source_factor_refs`, `source_relationship_refs`;
- `affected_object` с `type` и `ref`;
- `consequence_type`, `statement`, `mechanism`, `confidence`;
- `unknowns`, `review_trigger`, `required_information`;
- `recommended_atom_or_owner`, `blocks_progress`, `human_decision`.

Допустимые `consequence_type`: `confirms`, `challenges`, `expands_scope`, `creates_constraint_candidate`, `makes_assumption_critical`, `requires_metric`, `opens_future_option`, `creates_risk`, `requires_monitoring`.

Не использовать `opens_future_option` как готовое решение. Не считать `creates_risk` универсальным свойством фактора: всегда указывать затронутый объект и механизм.

### Исследовательский запрос

Каждый `research_requests` содержит:

- `id`, `question`, `why_material`, `source_factor_refs`;
- `required_evidence`, `selection_or_quality_requirements`;
- `route_atom_or_owner`, `blocks_progress`, `status`.

Маршрутизировать существенный новый поиск в 017 или профильный атом. Не маскировать его как выполненный внутри 014.

### Возврат

Каждый `reentry_requests` содержит:

- `id`, `target_atom` из `008`–`013`;
- `reason`, `source_factor_refs`, `affected_artifact_refs`;
- `proposed_change`, `human_decision`, `status`.

Возврат предлагает пересмотр, но не переписывает исходный артефакт.

### Наблюдение

Каждый `monitoring_items` содержит `id`, `factor_ref`, `trigger`, `owner`, `review_date_or_cadence`, `action_if_triggered`, `status`. Один срез не превращать в бесконечный мониторинг.

## 7. АРТ-128

Использовать:

```json
{
  "artifact_id": "АРТ-128",
  "version": "1.0",
  "frame_ref": "FRAME-1@1.0",
  "art_124_ref": "АРТ-124@1.0",
  "art_125_ref": "АРТ-125@1.0",
  "art_126_ref": "АРТ-126@1.0",
  "art_127_ref": "АРТ-127@1.0",
  "summary": "...",
  "coverage": [],
  "key_factor_refs": [],
  "key_relationship_refs": [],
  "key_implication_refs": [],
  "contradictions": [],
  "gaps": [],
  "research_request_refs": [],
  "reentry_request_refs": [],
  "monitoring_item_refs": [],
  "human_decisions": [],
  "limitations": [],
  "non_claims": [],
  "human_approval": {},
  "handoffs": []
}
```

`coverage` должен содержать все шесть линз с `lens`, `status`, `questions_checked`, `source_refs`, `factor_refs` и `note`. Допустимые `status`: `material_factors_found`, `no_material_factors_found`, `insufficient_evidence`, `out_of_scope_with_approval`.

В `non_claims` явно сохранять:

- пакет не является прогнозом;
- пакет не является сценарием;
- связи не являются доказанной причинной моделью;
- пакет не является SWOT;
- пакет не заменяет 017/024/025/040.

Каждая передача `handoffs` содержит `atom_or_owner`, `purpose`, `artifact_refs`, `required_decision_or_evidence`, `usage_semantics` и `status`. Допустимые `usage_semantics`: `direct_input`, `conditional_input`, `optional_context`, `context_only`, `reentry_request`.

## 8. Человеческое утверждение

Использовать:

```json
{
  "status": "approved",
  "approver": "Имя или устойчивый ИД",
  "role": "Владелец решения",
  "date": "2026-08-26",
  "rationale": "Основание решения",
  "changes": []
}
```

Допустимые статусы: `pending`, `approved`, `approved_with_changes`, `rejected`, `not_required`. Для `complete` требовать `approved` или `approved_with_changes` у АРТ-128, спорных границ, критических политико-правовых/этических трактовок, приоритета ключевых факторов и всех предлагаемых изменений 008–013.

## 9. Инварианты согласованности

Проверять:

1. Все внутренние ИД уникальны; ссылки на факторы, источники, связи, последствия, запросы и элементы наблюдения разрешаются.
2. Все шесть линз отражены в покрытии; пустая линза имеет видимый охват, а межсферный фактор не продублирован как разные сущности.
3. Каждый материальный фактор имеет последствие либо явное основание отсутствия последствия; каждый `requires_verification` имеет исследовательский маршрут.
4. Пять осей существуют отдельно; текущий факт, тенденция, сигнал, разрыв и гипотеза не смешаны.
5. `PERIODIC_DELTA` ссылается на предыдущий утверждённый пакет, сохраняет историю и имеет delta-статусы; несовместимый срез не объявляется delta.

Дополнительно проверять, что критические интерпретации имеют человеческое решение, возвраты не маскируются как выполненные изменения, связи не объявлены причинными, handoff-семантика соответствует потребителю, а оговорки АРТ-128 присутствуют.

## 10. Допустимые состояния

Корневой `status`:

- рабочие: `qualifying`, `scoping`, `scanning`, `normalizing`, `mapping_interactions`, `deriving_implications`, `pending_human_approval`;
- возвраты/пробелы: `blocked_inputs`, `research_gap`, `reentry_required`, `scope_rebase_required`;
- конечные: `not_applicable`, `blocked`, `complete`.

Не понижать ошибки готовности до предупреждений при `complete`. Для черновых состояний сохранять структурные ошибки как ошибки, а незавершённость содержательных полей — как предупреждения только там, где схема допускает постепенное заполнение.
