# Контракты АТОМА-057

## Содержание

- Входной контракт
- АРТ-176
- Обновление АРТ-137
- АРТ-177
- Машиночитаемый пакет

## Входной контракт

### Формальный контекст `system_project`

Минимум:

- один из АРТ-001, АРТ-133 или АРТ-134;
- задача/желаемый результат и существенные ограничения АРТ-117/119;
- одна прототипируемая идея, функция, взаимодействие, принцип или открытый вопрос из АРТ-129–131, АРТ-137 либо результатов 041–056;
- доступные материалы/инструменты, ограничения безопасности и разрешённый исполнитель;
- происхождение входов и владелец решений для возможных human gates.

Использовать по наличию, не требуя всё одновременно: АРТ-120–123; АРТ-157/158; АРТ-170–175; схемы, изображения, модели состава/функций/интерфейсов; цифровые файлы; квалифицированные результаты 017–040/078–084.

Машиночитаемые строки КТР-0861–0878 помечают эти входы как `CONDITIONAL` или `ALTERNATIVE`. Не превращать их в скрытый обязательный каскад. Обязательны содержательная задача, существенные ограничения, прототипируемый фрагмент и безопасная среда; конкретные номера АРТ зависят от формальности проекта.

### Неформальный контекст `ad_hoc`

Принимать содержательно эквивалентные описание задачи, прототипируемого фрагмента, доступных средств, существенных ограничений и желаемого результата. Не придумывать номера или версии отсутствующих артефактов.

## АРТ-176 — реестр поисковых прототипов

Назначение: хранить реальные итерации мышления через воплощение, включая запланированные, построенные, исполненные, не построенные и отброшенные ветви.

Корневые поля:

- `artifact_id: ART-176`, `schema_version: 0.2`, `pass_id`;
- `execution_context`, `execution_mode`, `execution_status`;
- `task_ref`, `input_refs`, `constraints`, `safety_constraints`;
- `prototypes`, `human_gates`, `stop_reason`.

Для каждого прототипа хранить:

- `prototype_id`, `version_id`, `parent_prototype_id`, `source_idea_refs`;
- открытый `generative_question`;
- `prototype_mode`: `physical`, `digital`, `hybrid`, `role-play`;
- `observation_class`: `machine-observable`, `experiential-physical`, `mixed`;
- `focus`, `omissions`, `material_or_environment`, `detail_or_scale`, `simulations`;
- плановый `limit` и фактические `actual_resources`;
- `instructions`, `artifact_ref`, `status`;
- `created_by`, `observer_type`, `execution_evidence`;
- ожидание до действия как `expectation`, а не критерий успеха;
- `raw_observations` отдельно от `interpretations`;
- `surprises_or_constraints`, `branch_comparison`, `generative_transformations`;
- ссылки `new_mechanism_refs`, `next_branch_ref`, `discard_reason`;
- `downstream_questions`, `safety_and_access`;
- `human_gate_required`, `human_gate_reason`, `human_gate_ref`.

Допустимые статусы: `planned`, `built`, `executed`, `not-built`, `discarded`.

Правила:

- `built` требует фактической ссылки/следа, но ещё не означает взаимодействие;
- `executed` требует execution evidence и хотя бы одно сырое наблюдение;
- `not-built` требует причины и не маскируется изображением или инструкцией;
- `discarded` сохраняет наблюдения и влияние на последующие ветви;
- experiential/physical наблюдение требует реального человека или уполномоченного физического исполнителя.

Каждое сырое наблюдение хранить как объект с `observation_id`, `text`, `observation_type`, `observer_ref` и `evidence_ref`. Допустимые `observation_type`: `machine`, `human-experiential`, `physical-instrumental`, `assumption`. Последний тип не считается фактическим наблюдением и не может единолично порождать подтверждённый вывод.

## Обновление АРТ-137 — реестр идей решения

Создавать запись только для нового связного целевого механизма. Обязательно хранить:

- `idea_id`, `idea_version`, `origin_atom: 057`, `origin_pass_id`;
- `origin_art_176_prototype_id`, `origin_observation_id`;
- `target_problem_or_job`, `generative_transformation`, `proposed_mechanism`;
- `assumptions`, `constraints_or_conflicts`, `questions`;
- `provenance`, статус `raw_candidate`, `normalized`, `needs_validation` или `accepted`.

Не создавать АРТ-137 для самого прототипа, изображения, свойства макета, ощущения, дефекта, неожиданности или общего направления. Нужен мост:

`реально исполненный прототип → конкретное наблюдение → преобразование → механизм`.

## АРТ-177 — пакет быстрого поискового прототипирования

Обязательная структура:

- цель, версия задания, контекст и режим;
- исходные идеи, ограничения и классы наблюдения;
- открытые вопросы и стратегия минимальной материализации;
- ссылка на АРТ-176 и карта ветвей;
- фактически построенные/исполненные и `not-built` прототипы;
- execution evidence отдельно от human experiential observations;
- ключевые сырые наблюдения и интерпретации;
- новые/изменённые АРТ-137;
- полезные тупики и отброшенные ветви;
- human gates только там, где они реально требовались;
- вопросы для 058–066/085, фактические пробелы и профильные маршруты;
- причина остановки, ограничения и предупреждение об эпистемическом статусе.

АРТ-177 не является пакетом валидации. Явно указать, что 057 не подтверждает осуществимость, удобство, пользовательский эффект, ценность, безопасность, предпочтительность или готовность продукта.

## Машиночитаемый пакет

Канонический исполняемый шаблон: [minimal-valid-package.json](minimal-valid-package.json). Для нового пакета копировать его структуру, а не угадывать типы полей. В частности:

- `limit`, `actual_resources`, `safety_and_access` — объекты;
- `execution_evidence`, `branch_comparison`, `new_mechanism_refs` — массивы;
- `observer_type` — `AI`, `tool`, `human`, `authorized-physical-actor` или `mixed`;
- `factual_gaps` — массив объектов с `gap` и `evidence_status`;
- каждый маршрут — объект с точной целью, ссылкой, причиной и вопросом/утверждением передачи.

Корень JSON:

```json
{
  "atom_id": "057",
  "atom_version": "0.2",
  "execution_context": "system_project",
  "execution_mode": "AI-led",
  "execution_status": "complete_candidate",
  "task_context": {
    "context_id": "TASK-1",
    "desired_result_or_function": "...",
    "boundary": "...",
    "constraints": ["..."],
    "safety_constraints": ["..."],
    "input_refs": ["ART-001", "ART-137:IDEA-1"]
  },
  "art_176": {
    "artifact_id": "ART-176",
    "schema_version": "0.2",
    "pass_id": "PROT-1",
    "execution_context": "system_project",
    "execution_mode": "AI-led",
    "execution_status": "complete_candidate",
    "prototypes": [],
    "human_gates": [],
    "stop_reason": "..."
  },
  "art_137_updates": [],
  "art_177": {
    "artifact_id": "ART-177",
    "schema_version": "0.2",
    "pass_id": "PROT-1",
    "summary": "...",
    "prototype_refs": [],
    "executed_prototype_refs": [],
    "not_built_prototype_refs": [],
    "new_mechanism_refs": [],
    "useful_dead_ends": [],
    "machine_observations": [],
    "human_experiential_observations": [],
    "human_gate_summary": [],
    "verification_questions": [],
    "factual_gaps": [],
    "routes": [],
    "limitations": [],
    "stop_reason": "...",
    "no_new_mechanism_reason": "",
    "epistemic_disclaimer": "АТOM-057 не доказывает свойства будущего решения."
  },
  "routes": [],
  "limitations": []
}
```

Маршрут должен содержать:

- `target_atom` либо явный `human_owner`/`external_method`;
- `prototype_or_mechanism_ref`;
- точный `reason`;
- `question` либо `handoff_claim`.

Human gate должен содержать `gate_id`, `trigger`, `required`, `status`; для `approved`/`completed` — `decision_source` и `result`. Допустимые статусы: `not-triggered`, `pending`, `completed`, `approved`, `rejected`.

Если завершённый проход не создал нового АРТ-137, заполнить `no_new_mechanism_reason`. Это допустимый отрицательный генеративный результат при наличии реального исполнения, наблюдений и честной причины остановки.
