# Контракты АРТ-050 и АРТ-051

## Содержание

1. Общие перечисления
2. АРТ-050 — СИСТЕМНАЯ_КАРТА
3. АРТ-051 — ПАКЕТ_СИСТЕМНОГО_КАРТИРОВАНИЯ
4. JSON-контракт
5. Версионирование и источник истины

## 1. Общие перечисления

### Режим карты

- `rich_picture`
- `structured_integration_map`

### Способ исполнения

- `analyst_assisted`
- `collaborative`

### Статус знания

- `observed_fact_or_data` — наблюдение или данные с происхождением;
- `participant_claim` — утверждение конкретного участника/группы;
- `imported_specialized_result` — результат другого атома с ИД и версией;
- `analytical_hypothesis` — аналитическое предположение, требующее проверки;
- `unknown` — явно зарегистрированный пробел.

### Тип источника

- `project_artifact` — версионированный артефакт проекта;
- `external_document` — внешний документ или документальный факт;
- `public_source` — публичный источник факта;
- `interview` — разрешённый материал интервью;
- `workshop` — материал совместной сессии;
- `dataset` — набор данных;
- `other` — иной явно описанный источник.

Каждая запись `source_registry` должна иметь `id`, `source_type`, `source_ref`, `knowledge_status`, `context_or_period` и `limitations`. Для `external_document` и `public_source` дополнительно хранить `art_004_ref`; завершённый пакет без этой ссылки не выполняет условный выход АРТ-004.

### Статус относительно границы

- `inside`
- `outside`
- `interface`

### Класс отношения

- `general_interaction` — предметно названное взаимодействие без причинного статуса;
- `observed_flow` — фактическая передача объекта/ресурса/информации;
- `participant_asserted_relation` — связь заявлена участником;
- `causal_hypothesis` — причинное предположение с маршрутом в 034;
- `imported_causal_relation` — причинная связь из артефакта 034;
- `imported_network_relation` — сеть, поток или показатель из 038;
- `imported_dynamic_relation` — накопитель, поток, петля или результат из 033;
- `imported_scenario_relation` — условие, развилка или последствие из 036;
- `semantic_relation` — семантика из 029 либо локальное предметное определение без новых аксиом.

Не использовать `влияет`, `связано`, `related` или `influences` как самостоятельный окончательный тип.

## 2. АРТ-050 — СИСТЕМНАЯ_КАРТА

Назначение: хранить версионированное интеграционное ядро и определения представлений конкретной проблемной ситуации.

### Обязательные поля карты

- `map_id`, `version`, `created_at`, `updated_at`;
- `focus_question`, `supported_decision`, `audience`, `owner`;
- `map_mode`, `execution_mode`, `context`;
- `boundary` с правилом включения и альтернативой;
- `perspectives`, `elements`, `relations`;
- `external_influences`, `disagreements`, `unknowns`, `imported_layers`, `views`, `legend`;
- `rich_pictures` — пустой массив допустим только вне режима `rich_picture`;
- `intervention_hypotheses`, `change_log`.

### Граница

Хранить:

- в `context`: `content_scope`, `time_scope`, `organizational_or_geographic_scope`;
- правило включения;
- списки `inside`, `outside`, `interfaces`;
- затронутые или влияющие объекты снаружи;
- хотя бы одну запись в `alternative_boundaries` для критичных выводов либо `alternative_boundary_note` с объяснением неприменимости;
- `boundary_implications` — последствия выбора границы.

### Перспектива

Для каждой перспективы хранить:

- `id`, `name`, `holder_or_group`;
- `context`, `source_refs`;
- `participation_or_confirmation`;
- `representation_limits`;
- `disagreements`.

### Элемент

Для каждого элемента хранить:

- `id`, `name`, `type_or_role`, `layer`;
- `boundary_status`;
- `perspective_refs`;
- `knowledge_status`;
- `source_refs`;
- `confidence_or_limitation`.

Если присутствуют оценки интереса, влияния, позиции или власти стейкхолдера, требовать ссылку на импортированный результат 009.

### Отношение

Для каждого отношения хранить:

- `id`, `source_element_id`, `target_element_id`;
- `relation_class`, `label`, `direction`;
- `perspective_refs`, `knowledge_status`, `source_refs`;
- `temporal_note`;
- `imported_layer_ref` при импорте;
- `validation_status` и `limitations`.

Для `observed_flow` дополнительно требовать:

- `flow_object`;
- `period_or_window`;
- `unit_or_proxy`;
- различение канала и фактического потока.

Для `causal_hypothesis` требовать `next_atom: "034"`. Для импортированной причинной, сетевой, динамической или сценарной связи требовать ссылку на слой соответствующего атома.

### Импортированный слой

Хранить:

- `id`, `origin_atom`, `artifact_id`, `artifact_version`;
- `scope`, `semantics_preserved`, `imported_at`;
- `staleness_status`;
- `view_refs` — список представлений, где слой используется.

### Представление

Хранить:

- `id`, `name`, `purpose`, `view_type`;
- `element_refs` и `relation_refs` ядра, которые оно показывает;
- `legend` и визуальные правила;
- `format_or_ref` — формат/ссылку на изображение, Mermaid или иной вид;
- пометку `informal`, если это самостоятельная богатая картина.

Визуальные виды не являются источником истины для структурированной карты; источник истины — версионированное ядро.

### Богатая картина

Для каждой записи `rich_pictures` хранить:

- `id`, `original_ref`, `author_or_group`, `created_at`, `context`;
- `legend`, `interpretation_notes`, `interpreter`;
- `confirmation_status` и ссылки на извлечённые структурированные утверждения;
- `version_kind` для различения оригинала и фасилитаторской/аналитической версии.

В режиме `rich_picture` нужна хотя бы одна такая запись. Критичное извлечённое утверждение без подтверждения оставлять интерпретацией или неизвестностью.

### Гипотеза вмешательства

Хранить:

- `id`, `if_change`, `possible_effect`, `assumed_mechanism`;
- наблюдаемое основание и предположения;
- возможные побочные цепочки;
- `knowledge_status: analytical_hypothesis`;
- `next_atoms`;
- `validation_status`.

Не хранить оценку силы вмешательства без специализированной проверки.

## 3. АРТ-051 — ПАКЕТ_СИСТЕМНОГО_КАРТИРОВАНИЯ

Назначение: передать самодостаточный результат владельцу и последующим атомам.

Хранить:

- `purpose`, `supported_decision`, `map_mode`, `execution_mode`;
- `boundary_summary`, `boundary_critique`;
- `perspective_summary`, `representation_limits`;
- `system_map_ref`, `system_overview`;
- `view_refs`, `legend`, `rich_picture_refs`;
- `key_claim_provenance`;
- `agreements`, `conflicts`, `unknowns`;
- `imported_result_refs` без изменения семантики;
- `intervention_hypotheses` и возможные побочные цепочки;
- `follow_up_questions` и слепые зоны;
- `limitations`, `validation_log`, `recommended_routes`.

Не трактовать АРТ-051 как доказательство причинности, динамической устойчивости, влияния стейкхолдеров или эффективности вмешательства.

## 4. JSON-контракт

Корневой объект:

```json
{
  "schema_version": "0.1",
  "method_card_version": "0.2",
  "atom": "040",
  "execution": {
    "status": "draft_pending_human_validation",
    "map_mode": "structured_integration_map",
    "execution_mode": "analyst_assisted"
  },
  "route_context": {
    "playbook_id": null,
    "node_id": null,
    "art_134_ref": null,
    "selected_by_atom_016": false,
    "inclusion_condition": null,
    "downstream_join": null
  },
  "source_registry": [],
  "system_map": {},
  "handoff_package": {},
  "human_validation": {
    "status": "pending",
    "validated_by": [],
    "decisions": [],
    "open_disputes": []
  }
}
```

`route_context` обязателен как объект, но значения могут быть пустыми для автономного запуска 040. Если указан `PB-001`, требовать узел `PB1-N035`; если `PB-002` — `PB2-N024`. В обоих случаях нужны `art_134_ref`, `selected_by_atom_016: true`, условие включения и целевой join 080. Плейбук не заменяет АРТ-134.

Использовать значения статусов исполнения из SKILL.md. Статусы человеческой валидации:

- `not_requested`
- `pending`
- `partially_validated`
- `validated`
- `needs_revision`

`execution.status: complete` допустим только при `human_validation.status: validated`.

## 5. Версионирование и источник истины

Создавать новую версию при существенном изменении назначения, границы, типа отношения, интерпретации ключевого слоя или импортированной модели. Косметическая перестановка визуальных элементов не должна менять семантику ядра.

Хранить в `change_log`: дату, автора/роль, тип изменения, основание, затронутые сущности и необходимость повторной валидации.

При устаревании импортированного слоя не обновлять его по памяти. Пометить `stale`, запросить новую версию и ограничить выводы до обновления.
