# Контракты и схемы артефактов АТОМА-046

## Содержание

1. Нормализованные входы
2. Обязательные выходы
3. Общий JSON-пакет
4. АРТ-150
5. АРТ-151
6. Обновления АРТ-137
7. АРТ-152
8. Трассировка и версии

## 1. Нормализованные входы

### Маршрутизирующий вход: один из трёх

- КТР-0537: АРТ-133 `ГРАФ_МЕТОДОЛОГИЧЕСКОГО_МАРШРУТА`, `ALTERNATIVE`.
- КТР-0538: АРТ-134 `ПАКЕТ_МЕТОДОЛОГИЧЕСКОГО_МАРШРУТА`, `ALTERNATIVE`.
- КТР-0539: АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ`, `ALTERNATIVE`.

В режиме `ad_hoc` допускается содержательный эквивалент, но проектные ИД не создаются автоматически.

### Постановочные входы

- КТР-0540/0541: АРТ-117/119 — ограничения, допущения, границы и граничные условия, `OPTIONAL` по нормализованному контракту, но все известные обязательные ограничения должны быть загружены.
- КТР-0542/0543: АРТ-120/123 — критерии успеха, метрики и измерительный пакет, `OPTIONAL`.

### Условные входы ТРИЗ-контура

- КТР-0544–0546: АРТ-142/143/144 — формулировки ИКР, карта разрывов и пакет 043.
- КТР-0547–0548: АРТ-145/146 — протокол и пакет АРИЗ 044.
- КТР-0549–0551: АРТ-147/148/149 — модели, трансформации и пакет вепольного анализа 045.
- КТР-0552: АРТ-137 — существующие конкретные идеи решения.

Использовать эти входы только при наличии и сохранять их версии. Они задают контекст и происхождение, но не доказывают линию или будущий переход.

### Доказательные и средовые входы

- КТР-0553: квалифицированные исторические сведения 017/021–025/028 и аналитические результаты 029–040/078–084, `REQUIRED` как селектор доступных результатов.
- КТР-0554: локальная версионированная библиотека линий развития ТРИЗ, `REQUIRED`.

Селектор означает «прочитать реально предоставленные квалифицированные результаты», а не запустить все перечисленные атомы и не использовать память модели вместо данных.

## 2. Обязательные выходы

- КТР-0555: создать АРТ-150 `РЕЕСТР_ЭВОЛЮЦИОННЫХ_ПРИЗНАКОВ_И_ЛИНИЙ`.
- КТР-0556: создать АРТ-151 `КАРТА_ЭВОЛЮЦИОННЫХ_ПЕРЕХОДОВ_И_НАПРАВЛЕНИЙ_РАЗВИТИЯ`.
- КТР-0557: обновить АРТ-137 `РЕЕСТР_ИДЕЙ_РЕШЕНИЯ`; пустой список обновлений допустим, если конкретных механизмов нет, но операция и причина фиксируются.
- КТР-0558: создать АРТ-152 `ПАКЕТ_АНАЛИЗА_ЭВОЛЮЦИОННЫХ_ЛИНИЙ`.

## 3. Общий JSON-пакет

Рекомендуемая корневая структура:

```json
{
  "package_schema": "atom-046-evolution-analysis-package",
  "schema_version": "0.1",
  "atom": {"id": "046", "card_version": "0.1"},
  "execution": {
    "mode": "system_project|ad_hoc|resume|audit|comparative",
    "evidence_mode": "historical|comparative|low_evidence",
    "status": "draft_pending_human_validation|provisional_source_bounded|validated_for_handoff|rejected|not_applicable",
    "library": {
      "library_id": "...",
      "version": "...",
      "school_or_owner": "...",
      "source": "...",
      "coverage": "complete_declared|project_subset|source_bounded_subset",
      "accessed_at": "YYYY-MM-DD",
      "required_line_ids": ["..."],
      "taxonomy_mapping_refs": []
    }
  },
  "task": {},
  "inputs": {},
  "art_150": {},
  "art_151": {},
  "art_137_updates": [],
  "art_152": {},
  "human_decisions": [],
  "telemetry": {}
}
```

`required_line_ids` содержит все линии, которые выбранная библиотека считает релевантными данному уровню анализа. АРТ-150 должен покрывать их без молчаливых пропусков.

### task

Обязательные поля:

- `task_ref`: системный ИД либо `ad_hoc:<устойчивый локальный идентификатор>`;
- `object_name`;
- `system_level`;
- `boundary`;
- `main_useful_function`;
- `result_recipient`;
- `supersystem_context`;
- `analysis_question`;
- `known_constraints`;
- `known_unknowns`.

### inputs

Хранить:

- `artifact_refs`: ИД, версия, тип и происхождение каждого системного входа;
- `historical_sources`: источник, тип, доступ, период, надёжность и ограничения;
- `analog_sources`: только для сравнительного режима, с различиями и степенью аналогии;
- `missing_inputs`: отсутствующий вход, влияние на вывод и маршрут восполнения.

## 4. АРТ-150

Корень:

```json
{
  "artifact_id": "АРТ-150:<id>",
  "version": "...",
  "object_ref": "...",
  "records": []
}
```

Одна запись — одна линия относительно конкретной системы или подсистемы:

```json
{
  "record_id": "...",
  "line_id": "...",
  "line_name": "...",
  "system_scope": "...",
  "historical_observations": [
    {
      "observation_id": "...",
      "period_or_generation": "...",
      "subsystem": "...",
      "observed_change_without_triz_label": "...",
      "source_refs": ["..."],
      "evidence_status": "documented|measured|patent_or_product|expert_statement|analog_evidence|unknown"
    }
  ],
  "line_interpretation": "...",
  "applicability_status": "observed|partially_observed|counterevidence_present|unknown|not_applicable",
  "status_basis": "...",
  "already_realized_steps": [],
  "alternative_interpretations": [],
  "counterevidence": [],
  "uneven_development_or_contradiction": [],
  "sigmoid_hypotheses": [],
  "future_transition_hypotheses": [],
  "unknowns": [],
  "evidence_routes": [],
  "human_validation": "pending|accepted|accepted_with_changes|rejected"
}
```

`historical_observations` может быть пустым только при статусе `unknown` или `not_applicable`. `counterevidence_present` требует непустого `counterevidence`. В любом статусе обязательно `status_basis`.

S-гипотеза:

```json
{
  "parameter_name": "...",
  "parameter_definition": "...",
  "unit_or_scale": "...",
  "observation_refs": ["..."],
  "qualitative_stage_hypothesis": "...",
  "alternatives": [],
  "uncertainty": "..."
}
```

Не добавлять дату насыщения, вероятность разрыва или общую стадию продукта.

Прямые потребители АРТ-150 по У1: 047, 049, 050, 051. Контекстно — 042–050, 051–056, 058 и пересборка 016/селектор 053.

## 5. АРТ-151

Корень:

```json
{
  "artifact_id": "АРТ-151:<id>",
  "version": "...",
  "transitions": []
}
```

Поля перехода:

```json
{
  "transition_id": "...",
  "source_art_150_record_refs": ["..."],
  "source_line_ids": ["..."],
  "from_state": "...",
  "affected_subsystem_or_function": "...",
  "structural_or_functional_change": "...",
  "expected_useful_effect": "...",
  "evidence_basis": "...",
  "constraints_and_conflicts": [],
  "known_required_resources": [],
  "unknowns": [],
  "links_to_ifr": [],
  "links_to_su_field_models": [],
  "maturity": "direction|candidate_mechanism|concrete_idea",
  "art_137_ref": null,
  "compatible_transition_refs": [],
  "conflicting_transition_refs": [],
  "routes": [],
  "human_validation": "pending|accepted|accepted_with_changes|rejected"
}
```

`art_137_ref` допустим только при `maturity: concrete_idea`. Переход не получает дату, вероятность или позицию в ранжировании.

Прямые потребители АРТ-151 по У1: 047, 049, 050, 051, 052. Контекстно — 042–050, 051–056, 058–069 и пересборка 016/селектор 053.

## 6. Обновления АРТ-137

Каждая добавляемая идея содержит:

```json
{
  "idea_id": "...",
  "idea_version": "...",
  "source_transition_id": "...",
  "what_changes": "...",
  "mechanism": "...",
  "expected_useful_effect": "...",
  "constraints_and_new_harms": [],
  "unknowns": [],
  "status": "generated_unvalidated|human_selected_for_development|rejected"
}
```

АРТ-137 — общая шина конкретных идей блока 041–057. Абстрактная линия, направление, ресурс, риск, вопрос или S-гипотеза сюда не попадают.

## 7. АРТ-152

Пакет должен позволить следующему исполнителю восстановить степень доказательности без устного контекста:

```json
{
  "artifact_id": "АРТ-152:<id>",
  "version": "...",
  "purpose_and_scope": "...",
  "library_summary": "...",
  "historical_evidence_summary": "...",
  "historical_limitations": [],
  "art_150_ref": "...",
  "art_151_ref": "...",
  "art_137_refs": [],
  "supported_disputed_unknown_lines": "...",
  "parameter_specific_sigmoid_summary": "...",
  "transition_combinations_and_conflicts": [],
  "research_and_resource_requirements": [],
  "routes": [],
  "human_validation_summary": "...",
  "epistemic_boundary": "Пакет не является гарантированным прогнозом или доказательством осуществимости."
}
```

Прямые потребители АРТ-152 по У1: 049, 050, 051, 055. Контекстно — 042–050, 051–056, 058–069, пересборка 016 и владелец решения.

## 8. Трассировка и версии

- Любая ссылка на артефакт содержит ИД и версию.
- Любая историческая запись имеет источник либо явный статус неизвестности.
- Каждая интерпретация указывает использованную линию и версию библиотеки.
- Каждый переход ссылается на запись АРТ-150.
- Каждая идея ссылается на переход АРТ-151.
- Любое человеческое исправление хранит старое значение, новое значение, основание, участника и дату.
- Отклонённые версии и контрсвидетельства не удаляются; создаётся новая версия или статус.
