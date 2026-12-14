# Контракты артефактов АТОМА-054

## Содержание

1. Входной контракт
2. Общий конверт
3. АРТ-170
4. АРТ-137
5. АРТ-171
6. Human gates и маршруты
7. Машиночитаемый пакет

## 1. Входной контракт

### Формальный системный контекст

Требовать хотя бы один разъём задания:

- АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ`;
- АРТ-133 `ГРАФ_МЕТОДОЛОГИЧЕСКОГО_МАРШРУТА`;
- АРТ-134 `ПАКЕТ_МЕТОДОЛОГИЧЕСКОГО_МАРШРУТА`.

Дополнительно требовать конкретную версию АРТ-137 либо другого версионированного решения и модель его состава/функций/процесса.

### Разговорный контекст

В `ad_hoc` принимать содержательно эквивалентные данные пользователя. Хранить `source_description` и рабочий ИД/версию, но не заявлять создание системных АРТ до явного перехода в проектный контекст.

### Условные входы

Читать только при наличии и релевантности:

- АРТ-117/119 — ограничения, допущения, границы и обязательные условия;
- АРТ-120–123 — критерии успеха и метрики;
- АРТ-129–131 — начальные гипотезы;
- АРТ-142/143 — ИКР и разрывы до него;
- АРТ-157/158 — ресурсы и способы их активации;
- АРТ-165/166 — морфологические концепции и пакет 052;
- АРТ-167–169 — аналогии и перенос из 053;
- квалифицированные факты и ограничения 017–040/078–084.

Не требовать все условные входы одновременно.

## 2. Общий конверт

Каждый машиночитаемый пакет хранит:

- `atom_id: "054"`, `atom_version: "0.2"`;
- `execution_context`: `system_project` или `ad_hoc`;
- `execution_mode`: `ai_led`, `co_creative` или `human_led_with_ai_support`;
- `status`, `input_contract`, `parent_solution`, `coverage_plan`;
- `artifacts`, `human_gates`, `routes`;
- версии, происхождение и технический статус материальных утверждений.

Не использовать `TODO`, `TBD`, синтетическое человеческое решение или ссылку «эквивалент текущего запроса» в завершённом пакете.

## 3. АРТ-170 — КАРТА_СЕМИ_ОПЕРАТОРОВ_МОДИФИКАЦИИ

Формат: версионированный реестр; одна запись — одна ветвь `родитель × единица × оператор` либо связанная ветвь второго порядка.

### План покрытия

Каждая единица содержит:

- `unit_id`, `unit_type`, `description`;
- `criticality`: `critical`, `high_change`, `ordinary`;
- `required_operators`;
- основание выбранного покрытия.

Для `critical/high_change` использовать все семь операторов, если явная граница задачи не обосновывает более узкое покрытие.

### Поля ветви

- `branch_id`, `parent_solution_ref`, `parent_branch_ref`;
- `unit_id`, `operator`, `coverage_status`;
- `question`, `exact_change`, `status_reason` для неприменимой/пустой/заблокированной ветви;
- `preserved_function`, `expected_mechanism`;
- `affected_functions`, `interfaces`, `resources`;
- `new_assumptions`, `new_constraints`, `new_contradictions`, `technical_unknowns`;
- `dependent_changes`, `consequences`;
- `chain_depth`, `proposal_source`;
- `idea_ref`, `technical_validity`;
- `human_gate_required`, `human_gate_reason`, `human_gate_ref`;
- `duplicate_of`, `rejection_reason`, `route_refs`.

Для `applied` требовать `exact_change`, сохранённую функцию и предполагаемый механизм. Для пустых/заблокированных статусов требовать причину вместо фиктивной идеи.

Второй порядок требует `parent_branch_ref`, указывающий на ветвь глубины 1. Глубина больше 2 недопустима.

## 4. Обновление АРТ-137 — РЕЕСТР_ИДЕЙ_РЕШЕНИЯ

Создавать запись только для связной целевой концепции.

Обязательные поля:

- `idea_id`, `idea_version`, `origin_atom: "054"`;
- `origin_branch_ref`, `parent_solution_ref`;
- исходная и нормализованная формулировки;
- желаемое улучшение и сохранённая полезная функция;
- конкретное изменение и предполагаемый механизм;
- компоненты, интерфейсы и ресурсы;
- обязательные условия и конфликты;
- допущения, неизвестности и маршруты проверки;
- `technical_validity` и `idea_status`;
- `acceptance_gate_ref` для статуса `accepted`;
- происхождение человеческого/машинного вклада.

Использовать `idea_status`: `candidate`, `needs_validation`, `accepted`, `rejected`. `accepted` требует подтверждённого human gate или профильной проверки.

## 5. АРТ-171 — ПАКЕТ_СИСТЕМАТИЧЕСКОЙ_МОДИФИКАЦИИ

Собирать самодостаточный пакет со ссылками на АРТ-170, АРТ-137 и родителя.

Обязательная структура:

- цель, версия задания и `execution_context/execution_mode`;
- родитель и неизменяемое ядро с происхождением;
- единицы решения и правило покрытия;
- сводка семи операторов по статусам;
- ветви первого и второго порядка;
- созданные/обновлённые идеи;
- дубли и отклонённые ветви с причинами;
- каскадные изменения, противоречия, ресурсы и неизвестности;
- распределение `technical_validity`;
- human gates и дальнейшие маршруты;
- `negative_result_reason`, если связных идей нет;
- ограничения вывода.

В `non_claims` обязательно хранить:

- `feasibility_not_proven`;
- `safety_not_proven`;
- `novelty_not_proven`;
- `economic_value_not_proven`;
- `priority_not_proven`;
- `optimality_not_proven`.

## 6. Human gates и маршруты

Human gate содержит:

- `gate_id`, `trigger`, `required`, `status`;
- `subject`, `decision`, `decided_by`, `decided_at`;
- ссылки на затронутые ветви/идеи.

Использовать триггеры: `core_conflict`, `boundary_change`, `normative_permission`, `technical_acceptance`.

Маршрут содержит:

- `route_id`, `target_atom`;
- `object_refs`, `reason`, `expected_result`;
- `triggered_by_branch_refs`;
- `status`: `proposed`, `accepted`, `completed`, `rejected`.

Не запускать маршрут автоматически без пользовательского запроса или отдельного разрешения на соответствующую работу.

## 7. Машиночитаемый пакет

Использовать структуру:

```json
{
  "atom_id": "054",
  "atom_version": "0.2",
  "execution_context": "ad_hoc",
  "execution_mode": "ai_led",
  "status": "complete_candidate",
  "input_contract": {
    "primary_refs": [],
    "conditional_refs": [],
    "source_description": "Описание пользователя"
  },
  "parent_solution": {
    "solution_id": "PARENT-1",
    "version": "1",
    "description": "...",
    "desired_improvement": "...",
    "useful_function": "...",
    "critical_interfaces": [],
    "mandatory_constraints": [],
    "prohibited_changes": [],
    "core_provenance": "user_statement"
  },
  "coverage_plan": {
    "units": [
      {
        "unit_id": "UNIT-1",
        "unit_type": "whole_solution",
        "description": "...",
        "criticality": "critical",
        "required_operators": [
          "substitute",
          "combine",
          "adapt",
          "modify_scale",
          "put_to_other_use",
          "eliminate_simplify",
          "rearrange_reverse"
        ],
        "coverage_rationale": "Критическая единица"
      }
    ]
  },
  "artifacts": {
    "ART-170": {
      "artifact_type": "КАРТА_СЕМИ_ОПЕРАТОРОВ_МОДИФИКАЦИИ",
      "schema_version": "0.2",
      "version": "1",
      "branches": []
    },
    "ART-137": {
      "artifact_type": "РЕЕСТР_ИДЕЙ_РЕШЕНИЯ",
      "updates": []
    },
    "ART-171": {
      "artifact_type": "ПАКЕТ_СИСТЕМАТИЧЕСКОЙ_МОДИФИКАЦИИ",
      "schema_version": "0.2",
      "version": "1",
      "summary": "...",
      "coverage_summary": {},
      "technical_validity_distribution": {},
      "negative_result_reason": null,
      "non_claims": [
        "feasibility_not_proven",
        "safety_not_proven",
        "novelty_not_proven",
        "economic_value_not_proven",
        "priority_not_proven",
        "optimality_not_proven"
      ],
      "playbook_context": null
    }
  },
  "human_gates": [],
  "routes": []
}
```

Разрешать пустой `ART-137.updates` для корректного отрицательного результата только при непустом `negative_result_reason`. Не маскировать отсутствие прохода пустыми списками при `complete_candidate`.
