# Контракты АТОМА-017

## Оглавление

1. Входной контракт
2. Корневой машинный пакет
3. АРТ-002
4. АРТ-003
5. АРТ-004
6. АРТ-005
7. Человеческие решения
8. Инварианты согласованности
9. Версионирование и совместное использование

## 1. Входной контракт

Обязательно принимать АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ`, материализованный АТОМОМ-016 или совместимый утверждённый экземпляр. Требовать:

- `artifact_id`, версию задания, ссылку на узел маршрута и `target_atom: "017"`;
- исследовательский вопрос, требуемый результат, цель использования и зависимое решение;
- объект и существенные границы, включая период/географию/популяцию по применимости;
- известные факты, позиции, гипотезы, идеи и неизвестности с происхождением;
- разрешённые входные материалы, классы источников, доступы и ограничения;
- ожидаемые АРТ-002–005 и критерий достаточности/готовности;
- владельца и человеческие точки, если они известны.

Условно подключать существующие:

- АРТ-119 — условия, допущения и границы;
- АРТ-123 — критерии успеха, конструкты и измерительный смысл;
- АРТ-127/128 — внешние последствия и целевые вопросы из 014;
- АРТ-130/131 — решение-специфичные неизвестности из 015 как происхождение вопроса, не доказательство;
- предыдущие АРТ-002–005 для обновления или delta-профиля.

Не исполнять методику при нечитаемом АРТ-001. Не достраивать обязательные поля из памяти соседних атомов.

## 2. Корневой машинный пакет

Использовать UTF-8 JSON:

```json
{
  "schema_version": "0.4",
  "atom": "017",
  "status": "complete",
  "depth_mode": "structured",
  "execution_profile": "standalone",
  "execution_context": {},
  "art_001": {},
  "art_002": {},
  "art_003": {},
  "art_004": {},
  "art_005": {},
  "human_gates": {}
}
```

Допустимые `status`:

`qualifying`, `scoping`, `designing_search`, `searching`, `screening`, `appraising`, `extracting`, `synthesizing`, `pending_human_approval`, `blocked_inputs`, `blocked_access`, `research_gap`, `scope_change_required`, `not_applicable`, `partial`, `blocked`, `complete`.

Допустимые `depth_mode`: `overview`, `structured`, `strict_systematic`.

Допустимые `execution_profile`: `standalone`, `pb001_disrupt`, `pb002_quarterly_trends`, `pb003_innovation_potential`.

### `execution_context`

Требовать:

- `run_id`, `research_date`, `owner`, `purpose`, `supported_decision`;
- `criticality`: `low`, `medium`, `high`;
- `date_cutoff` — дата среза или `not_applicable`;
- `input_artifacts` — ИД и версии фактически использованных входов;
- `tool_access` — фактически доступные внешние и внутренние поверхности;
- `access_limitations`, `content_handling_constraints`, `limitations`;
- `previous_package_ref` и `delta_policy` для обновления, иначе `null`.

## 3. АРТ-002 — ПАКЕТ_КАБИНЕТНОГО_ИССЛЕДОВАНИЯ

Использовать:

```json
{
  "artifact_id": "АРТ-002",
  "version": "1.0",
  "research_id": "DR-001",
  "art_001_ref": "АРТ-001:DR-001@1.0",
  "research_question": "...",
  "scope_summary": "...",
  "brief_answer": "...",
  "subquestion_syntheses": [],
  "overall_synthesis": "...",
  "key_claim_refs": [],
  "contradiction_refs": [],
  "limitations": [],
  "open_questions": [],
  "routing_requests": [],
  "artifact_refs": {
    "evidence_matrix": "АРТ-003@1.0",
    "source_registry": "АРТ-004@1.0",
    "search_log": "АРТ-005@1.0"
  },
  "handoff_status": "ready"
}
```

Для каждого `subquestion_syntheses` требовать:

- `subquestion_id`, формулировку и статус;
- `answer` либо явную причину отсутствия ответа;
- `claim_refs`, `contradiction_refs`, `limitations`;
- `decision_relevance` и `next_evidence_need` при пробеле.

Допустимые статусы подвопроса: `answered`, `answered_with_caveat`, `contested`, `insufficient_evidence`, `out_of_scope`.

`routing_requests` хранить как `{request_id, question, required_evidence_class, candidate_atom, rationale, route_via: "016", impact_if_unresolved}`. Не маркировать соседний атом запущенным.

Допустимые `handoff_status`: `draft`, `partial`, `blocked`, `pending_human_approval`, `ready`.

## 4. АРТ-003 — МАТРИЦА_ДОКАЗАТЕЛЬСТВ

Использовать:

```json
{
  "artifact_id": "АРТ-003",
  "version": "1.0",
  "art_002_ref": "АРТ-002@1.0",
  "claims": [],
  "contradictions": []
}
```

### Утверждение

Одна запись — одно атомарное утверждение:

```json
{
  "claim_id": "CLM-001",
  "subquestion_ref": "SQ-001",
  "statement": "...",
  "claim_type": "fact",
  "key_claim": true,
  "evidence_status": "supported_multi_source",
  "evidence_links": [
    {
      "source_ref": "SRC-001",
      "relation": "supports",
      "locator": "page 12, table 3",
      "excerpt": "Короткий допустимый фрагмент"
    }
  ],
  "derived_from_claim_refs": [],
  "period": "...",
  "geography": "...",
  "definition_or_unit": "...",
  "caveats": [],
  "contradiction_refs": [],
  "synthesis_role": "supports_answer"
}
```

Допустимые `claim_type`: `fact`, `source_estimate`, `source_position`, `interpretation`, `assumption`.

Допустимые `evidence_status`: `supported_multi_source`, `supported_single_source`, `contested`, `insufficient`, `not_applicable`.

Допустимые `evidence_links[].relation`: `supports`, `contradicts`, `context_only`.

Для ключевого `fact`, `source_estimate` или `source_position` требовать хотя бы одну ссылку на источник с непустым `locator`. Для `interpretation` требовать `derived_from_claim_refs` или доказательные ссылки. Для `assumption` разрешать отсутствие источника только при явном типе и оговорке.

Не хранить длинные защищённые фрагменты. Использовать минимальный фрагмент, страницу, раздел, таблицу, диапазон или иной устойчивый указатель.

### Противоречие

Требовать:

- `contradiction_id`, `claim_refs`, `source_refs`;
- `conflict_type`: `definition`, `unit`, `period`, `geography`, `sample`, `method`, `origin_dependency`, `substantive`, `other_defined`;
- `analysis`, `resolution_status`, `resolution_or_alternatives`, `decision_impact`.

Допустимые `resolution_status`: `resolved`, `partially_resolved`, `unresolved`, `not_resolvable_with_available_evidence`.

## 5. АРТ-004 — РЕЕСТР_ИСТОЧНИКОВ_ИССЛЕДОВАНИЯ

Использовать:

```json
{
  "artifact_id": "АРТ-004",
  "version": "1.0",
  "sources": []
}
```

Для каждого источника требовать:

- `source_id`, `source_class`, `title`, `authors_or_owner`, `publisher`;
- `published_at`, `period_covered`, `accessed_at`;
- `url_or_persistent_id` либо внутренний `locator`;
- `origin_level`: `primary`, `secondary`, `tertiary`, `unknown`;
- `primary_origin_ref` для производного пересказа, если первичное происхождение известно;
- `method_or_definition`, `geography`, `conflict_of_interest`;
- `suitability`: `suitable`, `suitable_with_caveat`, `do_not_use`;
- `suitability_rationale`, `caveats`, `access_status`;
- `search_entry_refs` или `discovery_method: "provided_input"`.

Допустимые `source_class`: `peer_reviewed_primary`, `systematic_review`, `official_statistics`, `official_or_legal`, `company_primary`, `industry_report`, `grey_literature`, `news_or_press`, `internal_document`, `open_dataset`, `other_defined`.

Допустимые `access_status`: `full_text`, `abstract_only`, `metadata_only`, `restricted_authorized`, `restricted_unavailable`, `broken_or_unverified`.

Источник с `suitability: do_not_use` разрешено хранить для аудита исключения, но запрещено использовать в `supports`/`contradicts` ключевого вывода.

## 6. АРТ-005 — ЖУРНАЛ_ПОИСКА

Использовать:

```json
{
  "artifact_id": "АРТ-005",
  "version": "1.0",
  "protocol": {},
  "entries": [],
  "coverage_summary": {},
  "stopping_decision": {}
}
```

### Протокол

Требовать:

- `research_question`, `subquestions`, `source_classes`;
- `search_terms`, `languages`, `time_boundary`, `geography_boundary`;
- `inclusion_criteria`, `exclusion_criteria`;
- `sufficiency_rule`, `contradiction_policy`, `deduplication_policy`;
- `fixed_before_search` и `protocol_changes`.

Для `strict_systematic` дополнительно требовать:

- `fixed_before_search: true`;
- базы/платформы и полные стратегии поиска;
- процедуру отбора и извлечения;
- заранее установленное правило завершения;
- `reporting_guidelines` с `PRISMA 2020` и `PRISMA-S` при релевантности;
- объяснение любых изменений протокола после начала поиска.

### Запись поиска

Для каждой записи требовать:

- `search_id`, `searched_at`, `database_or_source`, `query`;
- `subquestion_refs`, `filters`, `result_count` как целое число либо `null`;
- `screened_count`, `included_source_refs`, `excluded_count` как число либо `null`;
- `exclusion_reasons`, `limitations`, `operator_or_tool`.

Не выдумывать числа, которых инструмент не показывает. Сохранять `null` и объяснение.

### Остановка

В `stopping_decision` хранить `status`, `rationale`, `subquestion_statuses`, `new_information_yield`, `critical_classes_checked`, `unavailable_classes`, `approved_by` при необходимости.

Допустимые `status`: `continue`, `sufficient_for_mode`, `protocol_complete`, `blocked_access`, `insufficient_secondary_evidence`.

## 7. Человеческие решения

Использовать:

```json
{
  "scope": {"status": "not_required"},
  "weak_evidence_acceptance": {"status": "not_required"},
  "source_conflict": {"status": "not_required"},
  "final_acceptance": {"status": "not_required"}
}
```

Допустимые статусы: `pending`, `approved`, `approved_with_changes`, `rejected`, `not_required`.

Для `approved`/`approved_with_changes` требовать `approver`, `role`, `date`, `scope` и `rationale`. Для `high` критичности требовать финальное утверждение до `complete`. Для существенной смены границ требовать утверждённый `scope` либо новую версию АРТ-001.

## 8. Инварианты согласованности

- ИД источников, утверждений, противоречий, поисков и запросов маршрутизации уникальны.
- Все `source_ref` существуют в АРТ-004; все `claim_ref` — в АРТ-003.
- Все ключевые `fact`/`source_estimate`/`source_position` имеют доказательные ссылки и локаторы.
- Источник `do_not_use` не поддерживает ключевой вывод.
- Несколько производных материалов с одним `primary_origin_ref` не считаются независимым multi-source подтверждением.
- Все ключевые выводы АРТ-002 ссылаются на ключевые утверждения АРТ-003.
- Все существенные противоречия АРТ-003 отражены в АРТ-002 либо обоснованно не влияют на ответ.
- Каждый фактически использованный источник имеет путь обнаружения или статус предоставленного входа.
- `complete` требует `handoff_status: ready`, достаточное решение остановки и отсутствие необъяснённых блокирующих пробелов.
- `strict_systematic` требует воспроизводимый протокол и не разрешает заявление полноты только по упоминанию PRISMA.

## 9. Версионирование и совместное использование

АРТ-004 и АРТ-005 переиспользуются атомами 002, 021–025 и другими совместимыми поисковыми атомами. При общем проектном экземпляре:

- сохранять одного владельца схемы и версию;
- добавлять записи с происхождением атома/запуска;
- не менять существующий ИД источника ради другого атома;
- не дублировать один материал без явной причины новой версии;
- не смешивать патентные семейства или внутренние операционные наборы со специализированными реестрами 022/028.

АРТ-002/003 принадлежат конкретному запуску 017 и версионируются без перезаписи истории. При `QUARTERLY_DELTA` хранить ссылки на предыдущие утверждения/источники и статус изменения, а не удалять старую картину.
