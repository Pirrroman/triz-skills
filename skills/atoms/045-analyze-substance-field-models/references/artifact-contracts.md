# Контракты АРТ-137 и АРТ-147–149

## Содержание

1. Общие правила
2. АРТ-147
3. АРТ-148
4. АРТ-137
5. АРТ-149
6. Машиночитаемый пакет

## 1. Общие правила

- Версионировать записи и сохранять происхождение.
- Хранить одну локальную модель или одно преобразование в одной записи.
- Отделять исходный предметный текст от нормализованной ТРИЗ-модели.
- Не повышать доказательный статус из-за формальной правдоподобности.
- Сохранять альтернативы, отклонённые ветви и человеческие исправления.
- Использовать `null` или явный статус `missing/unknown`, а не выдуманное значение.

## 2. АРТ-147 РЕЕСТР_ВЕПОЛЬНЫХ_МОДЕЛЕЙ

Назначение: хранить исходные, промежуточные, альтернативные и целевые модели локальных физических взаимодействий.

Одна запись содержит:

- `id`, `version`, `model_role`: `initial`, `alternative`, `intermediate`, `target`;
- `source_refs`: АРТ-001/137/139/142/145 или проверяемый эквивалент;
- `focus_function`, `undesired_effect`, `boundary`, `local_level`;
- `substance_1`, `substance_2`, `field` по контракту слота ниже;
- `additional_elements` только для связанной модели;
- `completeness`: `full`, `incomplete`, `linked_set`;
- `interaction_character`: `useful_sufficient`, `useful_insufficient`, `useful_excessive`, `harmful`, `uncontrollable_or_unstable`, `absent`, `ambiguous`;
- `defect_description`, `defect_basis_refs`;
- `constraints_refs`, `ikr_refs`;
- `linked_model_refs`, `previous_model_refs`, `transformation_refs`;
- `alternative_mapping_refs`;
- `human_status`: `unreviewed`, `confirmed`, `corrected`, `rejected`;
- `human_reason`.

Контракт вещества:

```json
{
  "presence": "present",
  "object_name": "предметное имя",
  "model_role": "объект воздействия",
  "source_refs": ["source:..."],
  "evidence_status": "confirmed"
}
```

`presence`: `present`, `missing`, `unknown`. Для `present` обязательны `object_name`, `model_role` и `source_refs`. `evidence_status`: `confirmed`, `hypothesis`, `needs_check`.

Контракт поля:

```json
{
  "presence": "present",
  "physical_interaction": "теплопередача через контакт",
  "direction": "В2 -> В1",
  "ontology_ref": "local:thermal/contact-transfer",
  "source_refs": ["source:..."],
  "evidence_status": "confirmed",
  "non_metaphorical_check": true
}
```

Для присутствующего поля обязательны физическое взаимодействие, направление, источник и `non_metaphorical_check: true`. Свободное название допустимо, если локальная онтология не содержит подходящей категории; тогда использовать `ontology_ref: local:unclassified-physical` и объяснить физический носитель.

Производители: 045 и 047. Прямые потребители: 046–051 по квалификации. Контекст: 044, 045, 058–068, селектор квалифицированных результатов 016/053.

## 3. АРТ-148 КАРТА_ТРАНСФОРМАЦИЙ_ВЕПОЛЬНОЙ_МОДЕЛИ

Назначение: хранить цепочку `исходная модель → диагноз → класс преобразования → целевая модель → идея`.

Одна запись содержит:

- `id`, `version`;
- `source_model_id`, `diagnosis`, `diagnosis_basis_refs`;
- `library_id`, `library_version`, `transformation_id`, `transformation_class`;
- `changed_elements`: конкретные структурные изменения;
- `resource`: описание, `status` (`confirmed`, `hypothesis`, `needs_check`) и `source_refs`;
- `target_model_id`;
- `expected_effect_change`;
- `new_interactions_and_risks`;
- `constraint_conflicts`;
- `idea_refs`;
- `requires_canonical_standard`, `route_047`;
- `requires_systematic_resource_search`, `route_049`;
- `physical_check_status`: `unverified`, `needs_check`, `supported`, `refuted`;
- `human_status`: `unreviewed`, `confirmed`, `corrected`, `rejected`.

`transformation_class` должен совпадать с классом выбранной записи библиотеки. Для `other_explicit` обязательно описать расширение и установить `local_extension_pending_review: true`.

Производители: 045 и 047. Прямые потребители: 046–052 по квалификации. Контекст: 044, 045, 058–068, селектор 016/053.

## 4. АРТ-137 РЕЕСТР_ИДЕЙ_РЕШЕНИЯ

АТОМ-045 обновляет общий межатомный реестр; не создавать отдельный тип «вепольная идея».

Для одной идеи хранить:

- `id`, `version`, `origin_atom: "045"`, `session_or_source`;
- `source_material_refs` и ссылку на АРТ-148;
- `exact_original_wording` и `normalized_wording` отдельно;
- `idea_type`: набросок, принцип действия, механизм, концепция, вариант, модификация или иная;
- `problem_or_job_or_desired_result`;
- `proposed_mechanism` без заявления доказанности;
- `assumption_refs`, `constraint_refs`, `explicit_conflict`;
- `relations`, `cluster`;
- `unknowns`, `provenance`;
- `status`: `raw_candidate`, `normalized`, `needs_clarification`, `explicit_conflict`, `routed_to_next_generator`, `routed_to_058`.

Не помещать в АРТ-137 абстрактную целевую модель, вопрос, ресурс или оператор без конкретного предметного механизма. Не добавлять рейтинг.

## 5. АРТ-149 ПАКЕТ_ВЕПОЛЬНОГО_АНАЛИЗА

Пакет содержит:

- цель, режим, версию задания и маршрута;
- границу и фокус проблемного взаимодействия;
- версии нотации и библиотеки;
- ссылки на существенные АРТ-117/119/123/139/142/145;
- исходные, альтернативные и целевые АРТ-147;
- сводку диагнозов без универсального балла;
- АРТ-148 и созданные/обновлённые АРТ-137;
- локальные ресурсы и их доказательный статус;
- новые вредные взаимодействия, конфликты и неизвестности;
- человеческие исправления и подтверждения;
- маршруты в 042/044/047/049/058–068/085 или исследование/расчёт;
- обязательную оговорку о границе результата.

Производитель: 045. Прямые потребители: 046, 047, 049, 050, 051, 055. Контекст: 044, 048, 058–069, 016 при пересборке и селектор 016/053.

## 6. Машиночитаемый пакет

Использовать верхний объект:

```json
{
  "package_version": "0.1",
  "atom": "045",
  "execution_context": "ad_hoc",
  "status": "draft_pending_human_validation",
  "source_task": {},
  "focus": {
    "technical_system": "",
    "useful_function": "",
    "undesired_effect": "",
    "boundary": ""
  },
  "reference_versions": {
    "notation_version": "local-notation-id",
    "transformation_library_id": "atom-045-general-transformations",
    "transformation_library_version": "atom-045-v0.1"
  },
  "models": [],
  "transformations": [],
  "ideas": [],
  "human_validation": {
    "status": "pending",
    "decisions": [],
    "unresolved_physical_questions": []
  },
  "handoff": {
    "routes": [],
    "return_to_ariz_branch": null
  },
  "disclaimer": "Вепольные модели и идеи являются генеративными гипотезами и не доказывают физическую осуществимость, безопасность, патентную новизну, ценность, оптимальность или готовность к внедрению."
}
```

Допустимые статусы пакета:

- `draft_pending_human_validation`;
- `validated_for_handoff`;
- `blocked_input`;
- `blocked_evidence`;
- `not_applicable`.

Проверять файл `scripts/validate_su_field_package.py`. Для `not_applicable` разрешить пустые модели только с объяснением в `focus` и маршрутом. Для `validated_for_handoff` требовать завершённую человеческую проверку, подтверждённую исходную модель и прослеживаемость каждого механизма.
